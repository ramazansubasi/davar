"""Tests the thumbnail and the upload sheet of Publish. Needs neither ffmpeg nor a video."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import content  # noqa: E402
import publish  # noqa: E402


class ThumbnailTexts(unittest.TestCase):
    def test_the_answer_gives_the_thumbnail_texts_with_their_times(self):
        answer = content.parse_answer('{"thumbnail": [{"text": "BİR SORU", "time": "0:20"}, '
                                      '{"text": "İKİNCİ", "time": "9:00"}, "ÜÇÜNCÜ", {"text": ""}]}', 100.0)
        self.assertEqual(answer["thumbnail"], [{"text": "BİR SORU", "time": 20.0}, {"text": "İKİNCİ", "time": None},
                                               {"text": "ÜÇÜNCÜ", "time": None}])

    def test_an_answer_from_before_them_offers_the_on_screen_chapter_titles(self):
        self.assertEqual(publish.suggestions({"topics": [[60, "NE OLDU?"], [120, "SONRA"]]}), ["NE OLDU?", "SONRA"])
        self.assertEqual(publish.suggestions({"thumbnail": [{"text": "KAPAK"}], "topics": [[60, "X"]]}), ["KAPAK"])


class Frames(unittest.TestCase):
    def test_a_sharp_still_frame_beats_a_blurred_one_and_a_cut_scores_nothing(self):
        rng = np.random.default_rng(1)
        sharp = rng.integers(0, 255, (60, 80, 3)).astype(np.uint8)
        blurred = np.full((60, 80, 3), 128, np.uint8)
        other = 255 - sharp  # a different picture: a cut
        scores = publish.judge(np.stack([sharp, sharp, blurred, other]))
        self.assertGreater(scores[0], scores[2])
        self.assertEqual(scores[3], 0.0)

    def test_the_moments_follow_the_timeline_and_stay_apart(self):
        saved = {"on_timeline": False, "thumbnail": [{"text": "A", "time": 100.0}],
                 "clips": [{"start": 98.0}], "chapters": [[0, "start"], [300, "two"]]}
        info = {"duration": 600.0, "fps": 25}
        found = publish.moments(saved, Path("x.mp4"), info=info)
        self.assertEqual(found[:3], [100.0, 5.0, 305.0])  # the clip's moment is too close to the first
        self.assertTrue(all(abs(a - b) >= 5 for i, a in enumerate(found) for b in found[i + 1:]))


class Drawing(unittest.TestCase):
    def test_lines_are_split_where_the_longest_is_shortest(self):
        words = "YENİ PARTİ NASIL KURULDU?".split()
        self.assertEqual(publish.split_lines(words, 2, len), ["YENİ PARTİ", "NASIL KURULDU?"])
        self.assertEqual(publish.split_lines(words, 1, len), ["YENİ PARTİ NASIL KURULDU?"])

    def test_the_thumbnail_is_youtubes_size_and_small_enough(self):
        from PIL import Image
        rng = np.random.default_rng(2)
        frame = Image.fromarray(rng.integers(0, 255, (1080, 1920, 3)).astype(np.uint8))  # noise compresses worst
        image, side = publish.draw(frame, "bir başlık ile ilgili oldukça uzun bir kapak yazısı", (227, 6, 19))
        self.assertEqual(image.size, (1280, 720))
        self.assertIn(side, ("left", "right"))
        with tempfile.TemporaryDirectory() as folder:
            size = publish.save_jpeg(image, Path(folder) / "t.jpg")
            self.assertLessEqual(size, publish.MOST_BYTES)
            self.assertEqual((Path(folder) / "t.jpg").stat().st_size, size)

    def test_the_text_goes_to_the_calmer_side(self):
        from PIL import Image
        busy = np.random.default_rng(3).integers(0, 255, (180, 320, 3)).astype(np.uint8)
        busy[:, :160] = 90  # the left half is a plain wall
        self.assertEqual(publish.calm_side(Image.fromarray(busy)), "left")


class Faces(unittest.TestCase):
    FACE = {"box": (10.0, 10.0, 40.0, 40.0), "score": 0.9, "eyes": ((20.0, 25.0), (40.0, 25.0))}

    def test_an_open_eye_is_livelier_than_a_closed_one(self):
        rng = np.random.default_rng(4)
        face = np.full((60, 60), 150.0)
        face[10:50, 10:50] += rng.normal(0, 12, (40, 40))
        closed = face.copy()
        opened = face.copy()
        for ex in (20, 40):
            opened[22:29, ex - 3:ex + 4] = 20  # a dark iris
            closed[21:30, ex - 4:ex + 5] = 150  # smooth skin
        self.assertGreater(publish.eyes_open(opened, self.FACE), 0.9)
        self.assertLess(publish.eyes_open(closed, self.FACE), 0.5)

    def test_a_frame_missing_a_face_scores_less(self):
        rng = np.random.default_rng(5)
        still = rng.integers(0, 255, (60, 80, 3)).astype(np.uint8)
        frames = np.stack([still, still, still])
        both = [dict(self.FACE), dict(self.FACE, box=(45.0, 10.0, 30.0, 40.0))]
        scores = publish.judge(frames, [both, both[:1], both])
        self.assertLess(scores[1], scores[0])

    def test_the_text_goes_where_it_hides_no_face(self):
        from PIL import Image
        frame = Image.new("RGB", (1920, 1080), (90, 90, 90))
        low_right = [(0.7, 0.62, 0.15, 0.3)]  # a face low on the right, where the text would stand
        _image, side = publish.draw(frame, "BİR SORU MU?", (227, 6, 19), faces=low_right)
        self.assertEqual(side, "left")
        _image, side = publish.draw(frame, "BİR SORU MU?", (227, 6, 19), faces=[(0.1, 0.62, 0.15, 0.3)])
        self.assertEqual(side, "right")

    def test_faces_follow_the_crop_of_the_thumbnail(self):
        # a 2336x1080 frame loses (2336*720/1080 - 1280)/2 = 138.7 px on each side once fitted to 1280x720
        (x, y, w, h), = publish.covered_faces([(0.5, 0.5, 0.1, 0.1)], 2336, 1080)
        self.assertAlmostEqual(x, 0.5, places=6)
        self.assertAlmostEqual(w, 0.1 * 2336 * 720 / 1080 / 1280, places=6)
        self.assertAlmostEqual((y, h), (0.5, 0.1))


class Sheet(unittest.TestCase):
    def test_the_checks(self):
        self.assertEqual(publish.check("Title", "Text", ["a", "b c"], [(0, "x"), (60, "y"), (120, "z")],
                                       Path("x.srt"), 1000), [])
        warnings = publish.check("T" * 101, "a <b>", ["x" * 300, "y y" * 70], [(5, "x")], None, 3_000_000)
        self.assertEqual(len(warnings), 6)

    def test_the_sheet_holds_the_chapters_once(self):
        saved = {"description": "About.", "chapters": [[0, "Start"], [75, "Second"], [150, "Third"]]}
        description, chapters = publish.full_description(saved, "en")
        self.assertEqual(description, "About.\n\nChapters:\n0:00 Start\n1:15 Second\n2:30 Third")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sheet.txt"
            publish.write_sheet(path, "A title", description, chapters, ["a", "b"], None, Path("t.jpg"), [], "en")
            text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count("1:15 Second"), 1)
        self.assertIn("TAGS\na, b", text)
        self.assertIn("SUBTITLE FILE\n(none)", text)

    def test_the_subtitles_of_the_cut_come_first(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "talk.mp4"
            self.assertIsNone(publish.subtitle_file(video))
            (Path(folder) / "talk.srt").write_text("1", encoding="utf-8")
            self.assertEqual(publish.subtitle_file(video).name, "talk.srt")
            (Path(folder) / "talk_cut.srt").write_text("1", encoding="utf-8")
            self.assertEqual(publish.subtitle_file(video).name, "talk_cut.srt")
            self.assertEqual(publish.subtitle_file(video, on_timeline=False).name, "talk.srt")


if __name__ == "__main__":
    unittest.main()
