"""Tests what the window does without a window: the workflows, the settings that tell their
watchers, and the remembering of settings between sessions. No toolkit is needed."""

import ast
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import gui_logic  # noqa: E402
import i18n  # noqa: E402
from gui_logic import Held, Remembering, Setting, Work  # noqa: E402


class Settings(unittest.TestCase):
    def test_a_setting_tells_its_watchers_of_a_new_value_only(self):
        seen = []
        setting = Setting(0.5)
        setting.on_change(seen.append)
        setting.set(0.8)
        setting.set(0.8)
        setting.set(0.5)
        self.assertEqual(setting.get(), 0.5)
        self.assertEqual(seen, [0.8, 0.5], "the same value again is no change")

    def test_a_tick_is_not_the_same_as_a_number(self):
        seen = []
        setting = Setting(1)
        setting.on_change(seen.append)
        setting.set(True)
        self.assertEqual(seen, [True])

    def test_something_held_is_read_and_filled_through_its_own_functions(self):
        files = []
        held = Held(lambda: list(files), lambda value: files.__setitem__(slice(None), value))
        held.set(["a.wav"])
        self.assertEqual(held.get(), ["a.wav"])


class Example(Work):
    key = "example"
    general = ("min_silence", "silence")
    per_video = ("keep_from", "clips")

    def __init__(self):
        self.min_silence, self.silence = Setting(0.5), Setting(True)
        self.keep_from, self.clips = Setting(""), Setting([])
        self.refreshed = 0
        self.take_initial()

    def refresh_state(self):
        self.refreshed += 1


class Other(Work):
    key = "other"
    general = ("colour",)

    def __init__(self):
        self.colour = Setting("#E30613")
        self.take_initial()


class Unreadable:
    def get(self):
        raise ValueError("a number box half typed in")


class Pages(unittest.TestCase):
    def test_values_leave_out_what_cannot_be_read_now(self):
        page = Example()
        page.min_silence = Unreadable()
        self.assertEqual(page.values(("min_silence", "silence")), {"silence": True})

    def test_back_to_defaults_keeps_what_belongs_to_the_video(self):
        page = Example()
        page.set_values({"min_silence": 0.9, "keep_from": "0:05"})
        page.back_to_defaults()
        self.assertEqual(page.values(page.general + page.per_video),
                         {"min_silence": 0.5, "silence": True, "keep_from": "0:05", "clips": []})
        self.assertEqual(page.refreshed, 2, "the page is told to show whether Start can be pressed")

    def test_every_workflow_has_a_name_and_a_key_of_its_own(self):
        keys = [work.key for work in gui_logic.WORKS]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(all(work.name and work.description for work in gui_logic.WORKS))
        for work in gui_logic.WORKS:
            self.assertFalse(set(work.general) & set(work.per_video), work.key)
        self.assertEqual(set(gui_logic.FullProcessWork.ON) - set(keys), set())
        self.assertEqual([gui_logic.page_number(w) for w in gui_logic.WORKS][:3], [None, 1, 2],
                         "Full Process stands above the numbered workflows")

    def test_the_last_page_opened_is_opened_again(self):
        keys = [work.key for work in gui_logic.WORKS]
        self.assertEqual(keys[gui_logic.start_page({"last_page": "titles"}, keys)], "titles")
        self.assertEqual(keys[gui_logic.start_page({}, keys)], "audio")
        self.assertEqual(keys[gui_logic.start_page({"last_page": "gone"}, keys)], "audio")
        self.assertEqual(keys[gui_logic.start_page({"last_page": 0}, keys)], "audio",
                         "a number from before the Full Process page")

    def test_the_tk_window_has_a_page_for_every_workflow_in_the_same_order(self):
        """Read from the source, so that no Tk is needed."""
        tree = ast.parse((ROOT / "davar_gui.pyw").read_text(encoding="utf-8"))
        works = {}
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.bases and isinstance(node.bases[0], ast.Attribute):
                works[node.name] = node.bases[0].attr
        pages = next(node.value for node in tree.body if isinstance(node, ast.Assign)
                     and getattr(node.targets[0], "id", "") == "PAGES")
        self.assertEqual([works[name.id] for name in pages.elts], [w.__name__ for w in gui_logic.WORKS])


class Remembered(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.place = Path(self.folder.name)
        self.original, i18n.settings_path = i18n.settings_path, lambda: self.place / "davar" / "settings.json"
        self.talk, self.other = self.place / "talk.mp4", self.place / "other.mp4"
        self.derived = self.place / "talk_picture.mp4"
        for video in (self.talk, self.other, self.derived):
            video.write_bytes(b"")

    def tearDown(self):
        i18n.settings_path = self.original
        self.folder.cleanup()

    def window(self):
        """A window without a window: two pages and an output folder field."""
        output = Setting("")
        keeper = Remembering(output, lambda: "example")
        keeper.pages = [Example(), Other()]
        keeper.recall()
        return keeper, keeper.pages[0], output

    def test_each_video_keeps_its_own_settings(self):
        keeper, page, output = self.window()
        self.assertFalse(keeper.video_changed(self.talk), "the first video keeps what may have been typed")
        page.keep_from.set("0:05")
        page.min_silence.set(0.9)
        output.set(str(self.place))
        self.assertFalse(keeper.video_changed(self.other))
        self.assertEqual((page.keep_from.get(), page.min_silence.get(), output.get()), ("", 0.9, ""),
                         "another video starts empty; what holds for every video stays")
        self.assertTrue(keeper.video_changed(self.talk), "said in the log")
        self.assertEqual((page.keep_from.get(), output.get()), ("0:05", str(self.place)))

    def test_a_video_made_from_the_one_on_screen_keeps_its_settings(self):
        keeper, page, _output = self.window()
        keeper.video_changed(self.talk)
        page.keep_from.set("0:05")
        keeper.inherit = True
        keeper.video_changed(self.derived)
        self.assertEqual(page.keep_from.get(), "0:05")
        self.assertFalse(keeper.inherit, "only for that one video")

    def test_the_same_video_again_changes_nothing(self):
        keeper, page, _output = self.window()
        keeper.video_changed(self.talk)
        page.keep_from.set("0:05")
        self.assertFalse(keeper.video_changed(self.talk))
        self.assertEqual(page.keep_from.get(), "0:05")

    def test_nothing_is_written_while_settings_are_put_back(self):
        keeper, _page, _output = self.window()
        keeper.restoring = True
        self.assertFalse(keeper.video_changed(self.talk))
        self.assertIsNone(keeper.owner)
        self.assertFalse(i18n.settings_path().exists())

    def test_a_new_session_starts_where_the_last_one_ended(self):
        keeper, page, _output = self.window()
        keeper.video_changed(self.talk)
        page.keep_from.set("0:05")
        page.silence.set(False)
        keeper.pages[1].colour.set("#000000")
        keeper.remember()
        settings = i18n.load_settings()
        self.assertEqual(settings["last_page"], "example")
        self.assertEqual(settings["last_video"], str(self.talk))
        self.assertEqual(settings["defaults"], {"example.min_silence": 0.5, "example.silence": False,
                                                "other.colour": "#000000"})
        again, page, _output = self.window()
        self.assertEqual((page.silence.get(), again.pages[1].colour.get(), page.keep_from.get()),
                         (False, "#000000", ""), "the video's own settings come with the video")
        again.video_changed(self.talk)
        self.assertEqual(page.keep_from.get(), "0:05")

    def test_a_value_of_another_kind_in_the_file_is_not_taken(self):
        i18n.save_settings({"defaults": {"example.min_silence": "a lot", "example.silence": False}})
        _keeper, page, _output = self.window()
        self.assertEqual((page.min_silence.get(), page.silence.get()), (0.5, False))


if __name__ == "__main__":
    unittest.main()
