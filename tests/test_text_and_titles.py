"""Tests the dictionary, transcript editing, lower-third drawing and the translations.
Needs neither ffmpeg nor a video."""

import ast
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import dictionary  # noqa: E402
import i18n  # noqa: E402
import lang_tr  # noqa: E402
import titles  # noqa: E402
import transcript  # noqa: E402
from common import VERSION, DavarError  # noqa: E402

WORDS = [["Hâlâ", 5.0, 5.2], ["top", 5.2, 5.5], ["sen", 5.5, 5.7], ["de", 5.7, 5.8],
         ["Tuzda", 6.0, 6.4], ["siyasetinde", 6.4, 7.0], ["Bülent", 7.1, 7.4],
         ["Akbörse'nin,", 7.4, 8.0]]


class Version(unittest.TestCase):
    def test_changelog_starts_with_the_current_version(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        first = next(line for line in text.splitlines()
                     if line.startswith("## ") and "Unreleased" not in line)
        self.assertEqual(first.split()[1], VERSION, "add an entry to CHANGELOG.md when the version changes")


class Dictionary(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "sub" / "dictionary.txt"

    def tearDown(self):
        self.folder.cleanup()

    def test_adding_and_reading(self):
        dictionary.add([("tuzda", "Tuzla"), ("top sen", "TÜPSAN")], self.path)
        dictionary.add([("Tuzda", "Tuzla'da")], self.path)  # the same key is updated
        self.assertEqual(dictionary.load(self.path), [(("top", "sen"), "TÜPSAN"), (("tuzda",), "Tuzla'da")])

    def test_missing_file_is_an_empty_dictionary(self):
        self.assertEqual(dictionary.load(self.path), [])
        self.assertEqual(dictionary.apply(WORDS, []), (WORDS, 0))

    def test_suffix_and_punctuation_are_kept_and_phrases_merge(self):
        entries = [(("top", "sen"), "TÜPSAN"), (("tuzda",), "Tuzla"), (("akbörse",), "Akköse")]
        new, count = dictionary.apply(WORDS, entries)
        self.assertEqual(count, 3)
        self.assertEqual([w[0] for w in new],
                         ["Hâlâ", "TÜPSAN", "de", "Tuzla", "siyasetinde", "Bülent", "Akköse'nin,"])
        self.assertEqual(new[1][1:], [5.2, 5.7])  # the two words' times were merged
        self.assertEqual(WORDS[1][0], "top", "the original list must not change")


class TranscriptEditing(unittest.TestCase):
    def test_same_word_count_keeps_the_times(self):
        group = transcript.line_groups(WORDS)[0]
        text = " ".join(WORDS[i][0] for i in group).replace("Tuzda", "Tuzla")
        new, corrections = transcript.edit_line(WORDS, group, text)
        self.assertEqual(corrections, [("Tuzda", "Tuzla")])
        self.assertEqual(new[4], ["Tuzla", 6.0, 6.4])
        self.assertEqual(WORDS[4][0], "Tuzda", "the original list must not change")

    def test_changed_word_count_shares_the_time_span(self):
        group = transcript.line_groups(WORDS)[0]
        new, corrections = transcript.edit_line(WORDS, group, "Hâlâ orada")
        self.assertEqual(corrections, [])
        self.assertEqual([w[0] for w in new], ["Hâlâ", "orada"])
        self.assertEqual((new[0][1], new[-1][2]), (5.0, 8.0))
        self.assertAlmostEqual(new[0][2], new[1][1])

    def test_hesitations_stay_out_of_lines_but_in_the_list(self):
        words = [["Evet.", 0.0, 0.4], ["ııı", 0.5, 1.0], ["Tamam", 1.1, 1.5]]
        groups = transcript.line_groups(words)
        self.assertEqual(groups, [[0], [2]])
        new, _corrections = transcript.edit_line(words, groups[1], "Tamam mı")
        self.assertEqual([w[0] for w in new], ["Evet.", "ııı", "Tamam", "mı"])

    def test_files_from_the_first_format_version_still_load(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "clip.mp4"
            video.write_bytes(b"not really a video")
            stat = video.stat()
            old = {"surum": 1, "dil": "tr", "model": "small", "sure": 3.3, "kelimeler": WORDS,
                   "video": {"ad": video.name, "boyut": stat.st_size, "degisim": int(stat.st_mtime)}}
            transcript.transcript_path(video).write_text(json.dumps(old), encoding="utf-8")
            record = transcript.load(video)
            self.assertIsNotNone(record)
            self.assertEqual((record["language"], record["duration"], len(record["words"])), ("tr", 3.3, 8))
            video.write_bytes(b"a different file altogether")  # a transcript of another video is ignored
            self.assertIsNone(transcript.load(video))


class ModelOnDisk(unittest.TestCase):
    def test_a_folder_holding_a_model_needs_no_download(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertTrue(transcript.model_on_disk(folder))

    @unittest.skipUnless(importlib.util.find_spec("faster_whisper"), "needs faster-whisper")
    def test_the_download_is_mentioned_only_for_a_model_not_downloaded_yet(self):
        with mock.patch("faster_whisper.download_model", return_value="cache/small") as found:
            self.assertTrue(transcript.model_on_disk("small"))
        found.assert_called_once_with("small", local_files_only=True)  # never goes online to find out
        with mock.patch("faster_whisper.download_model", side_effect=FileNotFoundError("not downloaded")):
            self.assertFalse(transcript.model_on_disk("large-v3"))
        with mock.patch("faster_whisper.download_model", side_effect=ValueError("Invalid model size")):
            self.assertFalse(transcript.model_on_disk("huge"))


class GraphicsCard(unittest.TestCase):
    def test_the_processor_carries_on_when_the_card_fails(self):
        loaded = []

        def load(model, use_card=True):
            loaded.append("card" if use_card else "processor")
            return ("on " + loaded[-1]), ("Quadro" if use_card else None)

        def work(whisper):
            if whisper == "on card":
                raise RuntimeError("CUDA failed with error out of memory")
            return ["words"]

        with mock.patch.object(transcript, "load_model", side_effect=load):
            self.assertEqual(transcript.on_card_or_processor("small", True, work), (["words"], None))
        self.assertEqual(loaded, ["card", "processor"])

    def test_the_processor_when_the_user_says_so(self):
        import sys
        import types
        made = []
        fake = types.ModuleType("faster_whisper")
        fake.WhisperModel = lambda model, device, compute_type: made.append(device) or device
        with mock.patch.dict(sys.modules, {"faster_whisper": fake}),                 mock.patch.object(transcript, "graphics_card", return_value=("Quadro", None)):
            try:
                transcript.use_card(False)
                self.assertEqual(transcript.load_model("small"), ("cpu", None))
                transcript.use_card(True)
                self.assertEqual(transcript.load_model("small"), ("cuda", "Quadro"))
                self.assertEqual(transcript.load_model("small", use_card=False), ("cpu", None))
            finally:
                transcript.use_card(True)
        self.assertEqual(made, ["cpu", "cuda", "cpu"])

    def test_a_card_that_works_is_named(self):
        with mock.patch.object(transcript, "load_model", return_value=("whisper", "Quadro P620")):
            self.assertEqual(transcript.on_card_or_processor("small", True, lambda w: [w]), (["whisper"], "Quadro P620"))


class Loops(unittest.TestCase):
    @staticmethod
    def words(text, start=0.0):
        return [[w, start + i * 0.3, start + i * 0.3 + 0.25] for i, w in enumerate(text.split())]

    def test_a_long_loop_keeps_only_its_first_time(self):
        words = self.words("iptal ettirdik. Ama " + "ben " * 300 + "dedim")
        kept, loops = transcript.find_loops(words)
        self.assertEqual([w[0] for w in kept], ["iptal", "ettirdik.", "Ama", "ben", "dedim"])
        self.assertEqual(len(loops), 1)
        self.assertEqual(loops[0][2:], ("ben", 300, True))

    def test_a_repeated_phrase_with_punctuation_is_one_loop(self):
        words = self.words("Biliyorum. " * 7 + "Dayımın oğlu. " + "bir şey " * 9)
        kept, loops = transcript.find_loops(words)
        self.assertEqual([(x[2], x[3], x[4]) for x in loops], [("Biliyorum.", 7, False), ("bir şey", 9, True)])
        self.assertEqual(sum(1 for w in kept if w[0] == "Biliyorum."), 7)  # listed, not cut
        self.assertEqual(" ".join(w[0] for w in kept[-2:]), "bir şey")

    def test_speech_and_hesitations_are_left_alone(self):
        words = self.words("ben ben ben gidiyorum ııı ııı ııı ııı ııı ııı ııı ııı tamam")
        kept, loops = transcript.find_loops(words)
        self.assertEqual((kept, loops), (words, []))

    def test_the_report_lists_the_loops(self):
        record = {"duration": 300, "words": [["merhaba", 0, 1]], "model": "large-v3-turbo",
                  "loops": [[296.3, 300.0, "ben", 300, True]], "path": "x.davar.json"}
        text = transcript.report({"record": record, "reused": False, "files": []})
        self.assertIn("4:56.30", text)
        self.assertIn("«ben» × 300", text)


class LowerThird(unittest.TestCase):
    def test_colour_parsing(self):
        self.assertEqual(titles.parse_colour("#E30613"), (227, 6, 19))
        self.assertEqual(titles.parse_colour("0a0B0c"), (10, 11, 12))
        with self.assertRaises(DavarError):
            titles.parse_colour("red")

    def test_drawing_fits_the_screen_and_scales(self):
        for position in titles.POSITIONS:
            image, x, y, _stripe = titles.draw_lower_third(
                "A Very Long Speaker Name And Surname Example Right Here", "Title", 1920, 1080, position=position)
            self.assertGreaterEqual(x, 0)
            self.assertLessEqual(x + image.width, 1920)
            self.assertLess(y + image.height, 1080)
        large = titles.draw_lower_third("Jane Doe", "Title", 3840, 2160)[0]
        small = titles.draw_lower_third("Jane Doe", "Title", 1920, 1080)[0]
        self.assertAlmostEqual(large.height / small.height, 2.0, delta=0.1)

    def test_without_a_title_it_is_lower(self):
        full = titles.draw_lower_third("Jane Doe", "Title", 1920, 1080)[0]
        name_only = titles.draw_lower_third("Jane Doe", "", 1920, 1080)[0]
        self.assertLess(name_only.height, full.height)

    def test_soft_entrance_and_exit(self):
        full, _x, _y, stripe = titles.draw_lower_third("Jane Doe", "Title", 1920, 1080)
        solid = sum(full.getchannel("A").histogram()[1:])  # the area it covers when fully open

        def visible(time):  # share of that area visible at the given moment
            alpha = titles.lower_third_frame(full, stripe, time, 6.0).getchannel("A")
            return sum(alpha.histogram()[1:]) / solid

        def opacity(time):
            return titles.lower_third_frame(full, stripe, time, 6.0).getchannel("A").getextrema()[1]

        self.assertEqual(visible(0.0), 0.0)
        self.assertLess(visible(0.2), visible(0.4))
        self.assertAlmostEqual(visible(3.0), 1.0, delta=0.01)
        self.assertEqual(opacity(3.0), 255)
        self.assertLess(opacity(5.8), 255 * 0.6)
        self.assertEqual(opacity(6.0), 0)


class OneColour(unittest.TestCase):
    def test_the_topic_titles_and_the_clip_covers_take_the_channels_colour(self):
        import clips
        import topics
        parts, (x0, y, _x1, _y1) = topics.layers("TAG", "HEADLINE", "LINE", 960, 540, colour=(0, 128, 255))
        edge = parts["edge"] if isinstance(parts, dict) else parts[2]
        self.assertEqual(edge.getpixel((x0 + 2, y + 10))[:3], (0, 128, 255))
        ground, light = clips.cover_colours((200, 20, 40))
        self.assertEqual(ground, (80, 8, 16))
        self.assertEqual(light, (228, 138, 148))


class NamesOnAWholeVideoTimeline(unittest.TestCase):
    def test_placing_the_names_again_keeps_the_topic_titles_and_the_logo(self):
        import roughcut
        from fractions import Fraction
        info = {"fps": Fraction(25), "frames": 2500, "width": 1920, "height": 1080, "duration": 100.0,
                "audio_channels": 2, "audio_rate": 48000, "timecode": 0}
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            video = folder / "talk.mp4"
            for name in ("talk.mp4", "topic_01.mov", "lowerthird_old.mov", "lowerthird_new.mov", "talk_logo.png"):
                (folder / name).write_bytes(b"x")
            roughcut.write_fcpxml(folder / "talk_titles.fcpxml", video, info, [(0, 2500)], label="titles",
                                  overlays=[{"path": folder / "topic_01.mov", "at": 1000, "frames": 150},
                                            {"path": folder / "lowerthird_old.mov", "at": 50, "frames": 150}],
                                  still=folder / "talk_logo.png", markers=[(500, "listen")])
            people = [{"name": "Jane Doe", "title": "", "position": None, "time": 4.0}]
            items = [{"output": folder / "lowerthird_new.mov", "duration": 6.0, "fps": 25.0}]
            with mock.patch("titles.video_info", return_value=info):
                result = titles.place_on_timeline(video, people, items)
            self.assertFalse(result["in_cut"])
            known = roughcut.read_timeline(folder / "talk_titles.fcpxml", video, info)
            self.assertEqual(sorted(o["path"].name for o in known["overlays"]), ["lowerthird_new.mov", "topic_01.mov"])
            self.assertEqual(known["still"].name, "talk_logo.png")
            self.assertEqual(known["markers"], [(500, "listen")])


class NoNameForTheOneAsking(unittest.TestCase):
    def test_no_lower_third_is_made_for_a_dash_and_the_name_waits_for_its_voice(self):
        made, placed = [], {}

        def make(name, title, progress=None, **settings):
            made.append(name)
            return {"output": Path(f"lowerthird_{len(made)}.mov"), "name": name, "duration": 6.0, "fps": 25.0,
                    "size": (1920, 1080)}

        def place(video, people, items, folder, words, language, progress):
            placed.update(people=people, items=items)
            return {"timeline": Path("cut.fcpxml"), "in_cut": True, "placed": [], "missed": []}

        with mock.patch("titles.make_lower_third", side_effect=make), \
                mock.patch("titles.place_on_timeline", side_effect=place):
            result = titles.make_lower_thirds(["-", "Halil Özen | Genel Yayın Yönetmeni"], timeline=True,
                                              video="talk.mp4", words=[("Merhaba", 0.0, 0.5)])
        self.assertEqual(made, ["Halil Özen"])
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(len(placed["people"]), 2, "the one asking is still listened for, as the first voice")
        self.assertIsNone(placed["items"][0])

    def test_the_two_voices_are_told_apart_and_only_the_guest_is_placed(self):
        import roughcut
        from fractions import Fraction
        info = {"fps": Fraction(25), "frames": 2500, "width": 1920, "height": 1080, "duration": 100.0,
                "audio_channels": 2, "audio_rate": 48000, "timecode": 0}
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            video = folder / "talk.mp4"
            for name in ("talk.mp4", "lowerthird_guest.mov"):
                (folder / name).write_bytes(b"x")
            people = titles.parse_people(["-", "Halil Özen"])
            items = [None, {"output": folder / "lowerthird_guest.mov", "duration": 6.0, "fps": 25.0}]
            turns = [(0.5, 20.0, 0), (20.0, 90.0, 1)]  # the question first, then the answer
            with mock.patch("titles.video_info", return_value=info), \
                    mock.patch("titles.speakers.who_speaks", return_value=turns) as who:
                result = titles.place_on_timeline(video, people, items, words=[("Soru", 0.5, 1.0)])
            self.assertEqual(who.call_args[0][2], 2, "two voices are listened for")
            self.assertEqual([p["name"] for p in result["placed"]], ["Halil Özen"])
            self.assertEqual(result["placed"][0]["video"], 20.0 + titles.PLACE_AFTER)
            self.assertEqual(result["missed"], [])
            known = roughcut.read_timeline(folder / "talk_titles.fcpxml", video, info)
            self.assertEqual([o["path"].name for o in known["overlays"]], ["lowerthird_guest.mov"])


class Translations(unittest.TestCase):
    SOURCES = ["common.py", "roughcut.py", "transcript.py", "dictionary.py", "audio.py", "picture.py",
               "clips.py", "titles.py", "speakers.py", "content.py", "sounds.py", "topics.py", "logo.py", "retakes.py", "rhythm.py", "ai.py",
               "chain.py", "publish.py", "visuals.py", "multicam.py", "gui_logic.py", "davar_gui.pyw",
               "davar_qt.py", "qt_windows.py"]

    def source_strings(self):
        found = {}
        for name in self.SOURCES:
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id in ("_", "N_") and node.args
                        and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                    found.setdefault(node.args[0].value, name)
        return found

    def test_every_string_in_the_code_has_a_turkish_translation(self):
        missing = {s: f for s, f in self.source_strings().items() if s not in lang_tr.TRANSLATIONS}
        self.assertEqual(missing, {})

    def test_no_translation_is_left_over_from_removed_code(self):
        unused = set(lang_tr.TRANSLATIONS) - set(self.source_strings())
        self.assertEqual(unused, set())

    def test_no_string_is_translated_twice(self):
        import collections
        tree = ast.parse((ROOT / "lang_tr.py").read_text(encoding="utf-8"))
        table = next(node for node in ast.walk(tree) if isinstance(node, ast.Dict))
        twice = [key for key, count in collections.Counter(k.value for k in table.keys).items() if count > 1]
        self.assertEqual(twice, [], "a later entry silently replaces an earlier one")

    def test_translations_keep_the_same_placeholders(self):
        import re
        for english, turkish in lang_tr.TRANSLATIONS.items():
            fields = sorted(re.findall(r"\{(\w+)", english))
            self.assertEqual(fields, sorted(re.findall(r"\{(\w+)", turkish)), english)

    def test_switching_language(self):
        before = i18n.language()
        try:
            i18n.set_language("tr")
            self.assertEqual(i18n._("Finished"), "Bitti")
            i18n.set_language("en")
            self.assertEqual(i18n._("Finished"), "Finished")
            i18n.set_language("xx")  # an unknown language falls back to English
            self.assertEqual(i18n.language(), "en")
        finally:
            i18n.set_language(before)


if __name__ == "__main__":
    unittest.main()
