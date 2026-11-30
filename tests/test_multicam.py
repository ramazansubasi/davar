"""Tests the cut rules and the camera clips of Multicam Edit. Needs neither ffmpeg nor a video."""

import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import multicam  # noqa: E402
import roughcut  # noqa: E402

ROLES = {"a": 0, "b": 1}  # camera a shows whoever speaks first, camera b the other


class Shots(unittest.TestCase):
    @staticmethod
    def plan(turns, total, roles=ROLES, **rules):
        rules = {"opening": 0, "ending": 0, "lead": 0, **rules}
        return multicam.plan_shots(turns, roles, total, **rules)

    def test_it_cuts_to_whoever_speaks_a_little_before_they_begin(self):
        turns = [(0.0, 9.0, 0), (10.0, 18.0, 1), (18.0, 30.0, 0)]
        self.assertEqual(self.plan(turns, 30.0, lead=0.15), [(0.0, 9.85, "a"), (9.85, 18.0, "b"), (18.0, 30.0, "a")],
                         "never before the one before has finished")

    def test_it_opens_and_ends_on_everyone(self):
        shots = self.plan([(0.0, 20.0, 0), (20.0, 30.0, 1)], 30.0, opening=5, ending=3)
        self.assertEqual(shots, [(0.0, 5.0, None), (5.0, 20.0, "a"), (20.0, 27.0, "b"), (27.0, 30.0, None)])

    def test_a_short_reply_does_not_cut(self):
        turns = [(0.0, 10.0, 0), (10.0, 11.0, 1), (11.0, 20.0, 0)]
        self.assertEqual(self.plan(turns, 20.0), [(0.0, 20.0, "a")])

    def test_a_long_answer_looks_at_everyone_now_and_then(self):
        shots = self.plan([(0.0, 60.0, 0)], 60.0, longest=20, rest=4, reactions=False)
        self.assertEqual(shots, [(0.0, 20.0, "a"), (20.0, 24.0, None), (24.0, 44.0, "a"), (44.0, 48.0, None),
                                 (48.0, 60.0, "a")])

    def test_every_other_look_away_goes_to_the_listener(self):
        shots = self.plan([(0.0, 5.0, 1), (5.0, 80.0, 0)], 80.0, longest=20, rest=4)
        self.assertEqual(shots, [(0.0, 5.0, "b"), (5.0, 25.0, "a"), (25.0, 29.0, None), (29.0, 49.0, "a"),
                                 (49.0, 51.5, "b"), (51.5, 71.5, "a"), (71.5, 75.5, None), (75.5, 80.0, "a")])

    def test_a_quick_exchange_shows_everyone(self):
        turns = [(0.0, 10.0, 0), (10.0, 12.0, 1), (12.0, 14.0, 0), (14.0, 16.0, 1), (16.0, 30.0, 0)]
        self.assertEqual(self.plan(turns, 30.0), [(0.0, 10.0, "a"), (10.0, 16.0, None), (16.0, 30.0, "a")])

    def test_no_shot_is_too_short_to_see(self):
        turns = [(0.0, 10.0, 0), (10.0, 11.8, 1), (11.8, 20.0, 0), (20.0, 30.0, 1)]
        shots = self.plan(turns, 30.0)
        self.assertTrue(all(end - start >= 2.5 for start, end, _camera in shots))
        self.assertEqual(shots[-1], (20.0, 30.0, "b"))

    def test_a_speaker_without_a_camera_gets_the_wide(self):
        turns = [(0.0, 10.0, 0), (10.0, 20.0, 1)]
        self.assertEqual(self.plan(turns, 20.0, roles={"a": 0}), [(0.0, 10.0, "a"), (10.0, 20.0, None)])

    def test_a_camera_not_recording_leaves_the_main_video(self):
        turns = [(0.0, 10.0, 0), (10.0, 30.0, 1)]
        shots = self.plan(turns, 30.0, available={"a": [(4.0, 10.0)], "b": [(10.0, 11.0), (20.0, 30.0)]})
        self.assertEqual(shots, [(0.0, 4.0, None), (4.0, 10.0, "a"), (10.0, 20.0, None), (20.0, 30.0, "b")],
                         "a second of footage is too short to show")
        self.assertEqual(multicam.recording_on_timeline({"offset": 15.0, "speed": 1.0}, 20.0, [(0, 250), (500, 1000)],
                                                        25.0), [(10.0, 25.0)])

    def test_when_the_main_video_shows_a_speaker(self):
        turns = [(0.0, 10.0, 0), (10.0, 20.0, 1), (20.0, 60.0, 0)]
        with_wide = self.plan(turns, 60.0, roles={"b": 1, "w": multicam.WIDE}, main=0, longest=20, ending=3)
        self.assertEqual(with_wide, [(0.0, 10.0, None), (10.0, 20.0, "b"), (20.0, 40.0, None), (40.0, 44.0, "w"),
                                     (44.0, 57.0, None), (57.0, 60.0, "w")], "the main video is a close shot too")
        alone = self.plan(turns, 60.0, roles={"b": 1}, main=0, opening=5, longest=20)
        self.assertEqual(alone, [(0.0, 10.0, None), (10.0, 20.0, "b"), (20.0, 40.0, None), (40.0, 42.5, "b"),
                                 (42.5, 60.0, None)], "no wide: the looks away all go to the listener")
        nobody = self.plan(turns, 60.0, roles={"b": 1}, main=0, opening=5, longest=20, reactions=False)
        self.assertEqual(nobody, [(0.0, 10.0, None), (10.0, 20.0, "b"), (20.0, 60.0, None)], "nor wide nor listener")


class OnTheTimeline(unittest.TestCase):
    def test_turns_follow_the_cuts(self):
        parts = [(0, 250), (500, 1000)]  # at 25 fps: 0-10 s kept, 10-20 s cut, 20-40 s kept
        turns = [(5.0, 15.0, 0), (15.0, 25.0, 0), (25.0, 40.0, 1)]
        self.assertEqual(multicam.timeline_turns(turns, parts, 25.0), [(5.0, 15.0, 0), (15.0, 30.0, 1)])

    def test_the_camera_clips_are_cut_at_the_joins_and_to_the_recording(self):
        parts = [(0, 250), (500, 1000)]
        info = {"width": 1280, "height": 720, "fps": Fraction(50), "frames": 50 * 60, "timecode": 0}
        cameras = {"a": {"path": "close.mp4", "info": info, "position": {"offset": 2.0, "speed": 1.0}}}
        clips = multicam.camera_clips([(0.0, 20.0, "a"), (20.0, 30.0, None)], parts, 25.0, cameras)
        self.assertEqual([(c["at"], c["frames"]) for c in clips], [(50, 200), (500, 250)])
        self.assertEqual([c["source"] for c in clips], [0.0, 18.0])

    def test_the_timeline_keeps_the_cameras(self):
        info = {"fps": Fraction(25), "frames": 2500, "width": 1920, "height": 1080, "duration": 100.0,
                "audio_channels": 2, "audio_rate": 48000, "timecode": 0}
        camera = {"width": 1280, "height": 720, "fps": Fraction(50), "timecode": 10764, "frames": 3000}
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            video, output = folder / "talk.mp4", folder / "talk_cut.fcpxml"
            clip = {"path": folder / "close.mp4", "at": 300, "frames": 400, "source": 3.5, "camera": camera}
            title = {"path": folder / "topic_01.mov", "at": 100, "frames": 50}
            roughcut.write_fcpxml(output, video, info, [(0, 500), (600, 2500)], overlays=[title, clip],
                                  still=folder / "logo.png")
            text = output.read_text(encoding="utf-8")
            self.assertIn('name="close" lane="1"', text)
            self.assertIn('name="topic_01" lane="2"', text)
            self.assertIn('name="logo" lane="3"', text)
            self.assertIn('start="10939/50s"', text, "the camera's own timecode and frame rate")
            known = roughcut.read_timeline(output, video, info)
            back = next(o for o in known["overlays"] if "camera" in o)
            self.assertEqual((back["at"], back["frames"], back["source"]), (300, 200, 3.5), "cut where its part ends")
            self.assertEqual(back["camera"], camera)

    def test_a_camera_showing_everyone_is_marked_so(self):
        info = {"fps": Fraction(25), "frames": 2500, "width": 1920, "height": 1080, "duration": 100.0,
                "audio_channels": 2, "audio_rate": 48000, "timecode": 0}
        camera_info = {"width": 1280, "height": 720, "fps": Fraction(50), "frames": 5000, "timecode": 0}
        cameras = {"w": {"path": "wide.mp4", "info": camera_info, "position": {"offset": 0.0, "speed": 1.0},
                         "role": multicam.WIDE},
                   "a": {"path": "close.mp4", "info": camera_info, "position": {"offset": 0.0, "speed": 1.0}, "role": 0}}
        clips = multicam.camera_clips([(0.0, 10.0, "w"), (10.0, 20.0, "a")], [(0, 2500)], 25.0, cameras)
        self.assertEqual([c.get("wide", False) for c in clips], [True, False])
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            video, output = folder / "talk.mp4", folder / "talk_cut.fcpxml"
            roughcut.write_fcpxml(output, video, info, [(0, 2500)], overlays=clips)
            back = {o["path"].name: o for o in roughcut.read_timeline(output, video, info)["overlays"]}
        self.assertTrue(back["wide.mp4"].get("wide"))
        self.assertFalse(back["close.mp4"].get("wide", False))
        self.assertTrue(all(roughcut.is_camera(o) for o in back.values()))

    def test_a_camera_of_another_shape_fills_the_frame(self):
        info = {"fps": Fraction(25), "frames": 2500, "width": 1920, "height": 1080, "duration": 100.0,
                "audio_channels": 2, "audio_rate": 48000, "timecode": 0}
        phone = {"width": 2336, "height": 1080, "fps": Fraction(30), "timecode": 0, "frames": 3000}
        same = {"width": 1280, "height": 720, "fps": Fraction(50), "timecode": 0, "frames": 5000}
        upright = {"width": 1080, "height": 1920, "fps": Fraction(30), "timecode": 0, "frames": 3000}
        self.assertEqual(roughcut.fill_zoom(phone, info), 1.2167, "wider: enlarged until the height fills")
        self.assertEqual(roughcut.fill_zoom({**phone, "width": 1440, "height": 1080}, info), 1.3334, "narrower")
        self.assertEqual(roughcut.fill_zoom(same, info), 1)
        self.assertEqual(roughcut.fill_zoom(upright, info), 3.1605)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            video, output = folder / "talk.mp4", folder / "talk_cut.fcpxml"
            clips = [{"path": folder / "phone.mp4", "at": 0, "frames": 100, "source": 0.0, "camera": phone,
                      "zoom": 1.2167},
                     {"path": folder / "close.mp4", "at": 200, "frames": 100, "source": 0.0, "camera": same}]
            roughcut.write_fcpxml(output, video, info, [(0, 2500)], overlays=clips)
            text = output.read_text(encoding="utf-8")
            self.assertEqual(text.count('<adjust-transform scale="1.2167 1.2167"/>'), 1)
            self.assertEqual(text.count('<adjust-conform type="fit"/>'), 1)
            back = roughcut.read_timeline(output, video, info)
        self.assertEqual([(o["path"].name, o.get("zoom")) for o in back["overlays"]],
                         [("phone.mp4", 1.2167), ("close.mp4", None)], "kept when the timeline is written again")
        self.assertEqual(back["framings"], [roughcut.WIDE], "the main video is left as it is")

    def test_each_camera_has_the_size_chosen_for_it(self):
        info = {"width": 1280, "height": 720, "fps": Fraction(50), "frames": 50 * 60, "timecode": 0}
        place = {"offset": 0.0, "speed": 1.0}
        cameras = {"a": {"path": "phone.mp4", "info": info, "position": place, "zoom": 1.2167},
                   "b": {"path": "close.mp4", "info": info, "position": place, "zoom": 1}}
        clips = multicam.camera_clips([(0.0, 10.0, "a"), (10.0, 20.0, "b")], [(0, 2500)], 25.0, cameras)
        self.assertEqual([c.get("zoom") for c in clips], [1.2167, None], "as it is: nothing written")



if __name__ == "__main__":
    unittest.main()
