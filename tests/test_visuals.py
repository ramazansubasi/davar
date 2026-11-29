"""Tests the suggestions, the pictures and the timeline of Visual Assets. Needs neither ffmpeg nor a video."""

import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import roughcut  # noqa: E402
import visuals  # noqa: E402

SPOKEN = [["Sonra", 60.0, 60.4], ["belediye", 61.0, 61.5], ["binasının", 61.5, 62.0], ["önünde", 62.0, 62.4],
          ["toplandık.", 62.4, 63.0]]


class Suggestions(unittest.TestCase):
    ANSWER = """Here it is:
    {"visuals": [
      {"time": "1:00", "kind": "Place", "subject": "Town hall", "said": "belediye binasının önünde", "search": "photo"},
      {"time": "0:20", "kind": "person", "subject": "Ali Kılıç", "said": "Ali Kılıç", "search": ""},
      {"time": "9:00", "kind": "event", "subject": "Too late", "said": "", "search": ""},
      {"time": "0:30", "kind": "", "subject": "", "said": "", "search": ""},
      {"time": "soon", "kind": "event", "subject": "No time", "said": "", "search": ""}
    ]}"""

    def test_the_answer_is_read_in_order_and_numbered(self):
        found = visuals.parse_answer(self.ANSWER, 300.0, SPOKEN)
        self.assertEqual([(s["number"], s["subject"]) for s in found], [(1, "Ali Kılıç"), (2, "Town hall")])
        self.assertEqual(found[1]["kind"], "place")
        self.assertEqual(found[1]["time"], 61.0, "moved to the words said")
        self.assertEqual(found[0]["time"], 20.0, "kept when the words are not found")

    def test_an_answer_that_is_not_one_cannot_be_read(self):
        with self.assertRaises(visuals.DavarError):
            visuals.parse_answer("Sorry, I cannot help.", 300.0)

    def test_the_words_are_found_with_their_suffixes(self):
        self.assertEqual(visuals.snap(60.0, "Belediye binası", SPOKEN), 61.0)
        self.assertEqual(visuals.snap(60.0, "", SPOKEN), 60.0)
        self.assertEqual(visuals.snap(30.0, "belediye", SPOKEN), 30.0, "too far after the line")


class Pictures(unittest.TestCase):
    def test_a_picture_is_found_by_its_number(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            for name in ("03 town hall.jpg", "13.png", "3.txt", "notes 3.jpg", "07 parliament.mp4"):
                (folder / name).write_bytes(b"x")
            self.assertEqual(visuals.picture_for(3, folder).name, "03 town hall.jpg")
            self.assertEqual(visuals.picture_for(13, folder).name, "13.png")
            self.assertIsNone(visuals.picture_for(4, folder))
            self.assertEqual(visuals.picture_for(7, folder).name, "07 parliament.mp4")
            self.assertIsNone(visuals.picture_for(1, folder / "missing"))

    def test_the_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "02.png").write_bytes(b"x")
            own = folder / "own.jpg"
            own.write_bytes(b"x")
            rows = ["1:40 | 03 | Waiting", "", f"0:30 | {own} | Own", "1:00 | 2 | Two"]
            found = visuals.parse_rows(rows, folder)
            self.assertEqual([(r["time"], r["subject"]) for r in found], [(30.0, "Own"), (60.0, "Two"), (100.0, "Waiting")])
            self.assertEqual([r["picture"] and r["picture"].name for r in found], ["own.jpg", "02.png", None])
            with self.assertRaises(visuals.DavarError):
                visuals.parse_rows(["1:00 | | nothing"], folder)
            self.assertEqual(visuals.suggestion_rows([{"time": 61.5, "number": 2, "subject": "Town hall"}]),
                             "1:01 | 02 | Town hall")

    def test_pictures_wait_for_each_other_and_stop_at_the_end(self):
        self.assertEqual(visuals.plan([10.0, 12.0, 30.0, 98.0], 5.0, 100.0), [10.0, 15.5, 30.0, None])

    def test_file_names(self):
        self.assertEqual(visuals.slug("İBB raporu (Tuzla emsal transferi)"), "ibb_raporu_tuzla_emsal_transferi")
        self.assertEqual(visuals.slug("Çevre, Şehircilik"), "cevre_sehircilik")
        self.assertEqual(visuals.slug("!!"), "picture")

    def test_a_picture_of_another_shape_is_shown_whole(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            wide, tall = Path(folder) / "wide.png", Path(folder) / "tall.png"
            Image.new("RGB", (1600, 900), (255, 0, 0)).save(wide)
            Image.new("RGB", (600, 900), (0, 0, 255)).save(tall)
            filled = visuals.framed(wide, 320, 180)
            self.assertEqual(filled.size, (320, 180))
            self.assertEqual(filled.getpixel((2, 2)), (255, 0, 0))
            whole = visuals.framed(tall, 320, 180)
            self.assertEqual(whole.getpixel((160, 90)), (0, 0, 255))
            self.assertNotEqual(whole.getpixel((5, 90)), (0, 0, 255), "the sides are the darkened copy")


class Boxes(unittest.TestCase):
    def test_the_box_stands_on_its_side_above_the_titles(self):
        left, top, w, h = visuals.box_layout(1920, 1080, "right")
        self.assertEqual((w, h), (844, 474))
        self.assertEqual(left + w, 1920 - round(1920 * 0.04))
        self.assertLess(top + h, 1080 * 0.6, "clear of the lower thirds")
        self.assertEqual(visuals.box_layout(1920, 1080, "left")[0], round(1920 * 0.04))

    def test_the_box_goes_to_the_listeners_side(self):
        from unittest import mock
        import clips
        import speakers
        turns = [(0.0, 10.0, 0), (10.0, 20.0, 1)]
        with mock.patch.object(speakers, "who_speaks", return_value=turns),                 mock.patch.object(clips, "find_places", return_value={0: 0.2, 1: 0.8}):
            sides = visuals.box_sides("talk.mp4", [5.0, 15.0, 30.0], [["word", 0, 1]], {"duration": 40.0})
        self.assertEqual(sides, ["right", "left", "right"])
        self.assertEqual(visuals.box_sides("talk.mp4", [5.0], None, {"duration": 40.0}), ["right"])


class Lanes(unittest.TestCase):
    def test_pictures_go_below_the_titles_and_the_logo(self):
        info = {"fps": Fraction(25), "frames": 2500, "width": 1920, "height": 1080, "duration": 100.0,
                "audio_channels": 2, "audio_rate": 48000, "timecode": 0}
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            video, output = folder / "talk.mp4", folder / "talk_cut.fcpxml"
            title = {"path": folder / "topic_01.mov", "at": 100, "frames": 50}
            picture = {"path": folder / "visual_01_town.mp4", "at": 300, "frames": 50}

            def lanes(overlays):
                roughcut.write_fcpxml(output, video, info, [(0, 2500)], overlays=overlays, still=folder / "logo.png")
                text = output.read_text(encoding="utf-8")
                return {name: text.split(f'name="{name}" lane="')[1][0]
                        for name in ("topic_01", "visual_01_town", "logo") if f'name="{name}"' in text}

            self.assertEqual(lanes([title]), {"topic_01": "1", "logo": "2"}, "as before, without pictures")
            self.assertEqual(lanes([title, picture]), {"topic_01": "2", "visual_01_town": "1", "logo": "3"})
            known = roughcut.read_timeline(output, video, info)
            self.assertEqual(sorted(o["path"].name for o in known["overlays"]), ["topic_01.mov", "visual_01_town.mp4"])

    def test_footage_sits_with_the_pictures_and_comes_back_as_footage(self):
        info = {"fps": Fraction(25), "frames": 2500, "width": 1920, "height": 1080, "duration": 100.0,
                "audio_channels": 2, "audio_rate": 48000, "timecode": 0}
        footage = {"width": 1280, "height": 720, "fps": Fraction(30), "timecode": 0, "frames": 900}
        camera = dict(footage, fps=Fraction(50), frames=5000)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            video, output = folder / "talk.mp4", folder / "talk_cut.fcpxml"
            overlays = [{"path": folder / "05 parliament.mp4", "at": 250, "frames": 125, "source": 0.0,
                         "camera": footage, "visual": True},
                        {"path": folder / "close.mp4", "at": 0, "frames": 200, "source": 1.0, "camera": camera},
                        {"path": folder / "topic_01.mov", "at": 100, "frames": 50}]
            roughcut.write_fcpxml(output, video, info, [(0, 2500)], overlays=overlays)
            text = output.read_text(encoding="utf-8")
            self.assertIn('name="05 parliament" lane="2"', text)
            self.assertIn('name="close" lane="1"', text)
            self.assertIn('name="topic_01" lane="3"', text)
            known = roughcut.read_timeline(output, video, info)
            back = {o["path"].name: o for o in known["overlays"]}
            self.assertTrue(back["05 parliament.mp4"]["visual"])
            self.assertTrue(roughcut.is_camera(back["close.mp4"]))
            self.assertFalse(roughcut.is_camera(back["05 parliament.mp4"]))


if __name__ == "__main__":
    unittest.main()
