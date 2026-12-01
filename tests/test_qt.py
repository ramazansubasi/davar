"""Smoke tests of the Qt interface (davar_qt.py): the window is built, settings are read, filled
and remembered, and a job runs in the background and reports in the log. No window is shown:
Qt draws off screen. Skipped when PySide6 is not installed."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import i18n  # noqa: E402

try:
    from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QLineEdit,  # noqa: E402
                                   QPlainTextEdit, QSlider, QSpinBox)
except ImportError:  # PySide6 missing, or the libraries it needs (libEGL ...) are not there
    QApplication = None

if QApplication is not None:
    import davar_qt  # noqa: E402
    import qt_settings  # noqa: E402


def wait_for(condition, seconds=5.0):
    """Let Qt deliver signals until `condition()` holds."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QApplication.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return False


@unittest.skipIf(QApplication is None, "PySide6 is not installed")
class QtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        patcher = mock.patch.object(i18n, "settings_path", lambda: self.folder / "settings.json")
        patcher.start()
        self.addCleanup(patcher.stop)
        language = i18n.language()
        self.addCleanup(i18n.set_language, language)
        i18n.set_language("en")
        self.video = self.folder / "talk.mp4"
        self.video.write_bytes(b"")
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window._pending.stop()
            window.close()
            window.deleteLater()
        QApplication.processEvents()

    def window(self, argv=("davar",)):
        window = davar_qt.App(list(argv))
        self.windows.append(window)
        return window

    def page(self, window, key):
        return next(p for p in window.pages if p.key == key)


class Bindings(QtTest):
    def test_each_widget_reads_fills_and_tells(self):
        slider = QSlider()
        slider.setRange(0, 100)
        spin = QSpinBox()
        spin.setRange(0, 100)
        double = QDoubleSpinBox()
        combo = QComboBox()
        combo.addItems(["small", "medium"])
        editable = QComboBox()
        editable.setEditable(True)
        editable.addItems(["tr", "en"])
        for widget, value in ((QCheckBox(), True), (QLineEdit(), "13:06"), (combo, "medium"), (editable, "de"),
                              (spin, 35.0), (double, 0.25), (slider, 70.0), (QPlainTextEdit(), "a\nb")):
            with self.subTest(type(widget).__name__):
                bound = qt_settings.bind(widget)
                told = []
                bound.on_change(lambda: told.append(True))
                bound.set(value)
                self.assertEqual(bound.get(), value)
                self.assertIs(type(bound.get()), type(value), "the settings file keeps plain values")
                self.assertTrue(told)

    def test_a_fixed_list_keeps_its_choice_for_an_unknown_value(self):
        combo = QComboBox()
        combo.addItems(["small", "medium"])
        bound = qt_settings.bind(combo)
        bound.set("gone")
        self.assertEqual(bound.get(), "small")

    def test_held(self):
        kept, told = [], []
        held = qt_settings.Held(lambda: list(kept), lambda v: kept.__setitem__(slice(None), v))
        held.on_change(lambda: told.append(True))
        held.set(["a.wav"])
        self.assertEqual(held.get(), ["a.wav"])
        self.assertEqual(told, [True])

    def test_an_unknown_widget_is_refused(self):
        from PySide6.QtWidgets import QLabel
        with self.assertRaises(TypeError):
            qt_settings.bind(QLabel())


class Window(QtTest):
    def test_every_page_is_built_in_the_menu_order(self):
        window = self.window()
        self.assertEqual([p.key for p in window.pages], [c.key for c in davar_qt.PAGES])
        self.assertEqual(len({p.key for p in window.pages}), len(window.pages))
        self.assertEqual(window.menu.count(), len(davar_qt.PAGES))
        self.assertEqual(window.pages[window.shown].key, "audio", "a first start opens on Audio")
        self.assertIn("Davar is ready", window.log_text())

    def test_each_page_is_its_workflow_from_gui_logic(self):
        """The names, keys and work are shared with the Tk interface; the menu has the same order."""
        import gui_logic
        self.assertEqual(len(davar_qt.PAGES), len(gui_logic.WORKS))
        for page, work in zip(davar_qt.PAGES, gui_logic.WORKS):
            self.assertTrue(issubclass(page, work), page.__name__)

    def test_start_waits_for_a_video(self):
        window = self.window()
        picture = self.page(window, "picture")
        self.assertFalse(picture.start_button.isEnabled())
        self.assertEqual(picture.status.text(), "Choose a video at the top first")
        window.video.setText(str(self.video))
        self.assertTrue(picture.start_button.isEnabled())
        picture.reframe.set(False)
        picture.lock.set(False)
        self.assertFalse(picture.start_button.isEnabled())
        self.assertEqual(picture.status.text(), "Tick an operation")

    def test_a_card_greys_its_contents_while_unticked(self):
        window = self.window()
        picture = self.page(window, "picture")
        spin = picture.position.widget
        picture.reframe.set(False)
        self.assertFalse(spin.isEnabled())
        picture.reframe.set(True)
        self.assertTrue(spin.isEnabled())

    def test_back_to_defaults_leaves_the_videos_own_settings(self):
        window = self.window()
        window.video.setText(str(self.video))
        audio = self.page(window, "audio")
        clip = self.folder / "lavalier.wav"
        clip.write_bytes(b"")
        audio.add(clip)
        audio.normalize.set(False)
        audio.back_to_defaults()
        self.assertTrue(audio.normalize.get())
        self.assertEqual(audio.clips.get(), [str(clip)])

    def test_the_language_can_be_switched(self):
        window = self.window()
        self.page(window, "picture").position.set(80)
        window.language_box.setCurrentText(i18n.LANGUAGES["tr"])
        window._change_language()
        self.assertEqual(i18n.language(), "tr")
        self.assertIn("Davar hazır", window.log_text())
        self.assertEqual(self.page(window, "picture").position.get(), 80.0, "built anew with the same values")


class Remembering(QtTest):
    def test_settings_come_back_in_a_new_window(self):
        window = self.window()
        window.video.setText(str(self.video))
        window.show_page(2)
        picture = self.page(window, "picture")
        picture.position.set(30)
        audio = self.page(window, "audio")
        clip = self.folder / "lavalier.wav"
        clip.write_bytes(b"")
        audio.add(clip)
        window._remember()

        again = self.window()
        self.assertEqual(again.video.text(), str(self.video), "carries on with the last video")
        self.assertEqual(again.shown, 2)
        self.assertEqual(self.page(again, "picture").position.get(), 30.0)
        self.assertEqual(self.page(again, "audio").clips.get(), [str(clip)])

    def test_changes_are_written_once_they_stop(self):
        window = self.window()
        self.page(window, "picture").lock.set(False)
        self.assertTrue(window._pending.isActive())
        self.assertTrue(wait_for(lambda: not window._pending.isActive(), seconds=3))
        self.assertIs(i18n.load_settings()["defaults"]["picture.lock"], False)

    def test_the_settings_file_is_shared_with_the_tk_interface(self):
        """Values written by the Tk interface (same keys, same file) are taken as they are."""
        i18n.save_settings({"defaults": {"audio.balance": True, "transcribe.model": "large-v3-turbo",
                                         "picture.position": "not a number"}, "last_page": "transcribe"})
        window = self.window()
        self.assertTrue(self.page(window, "audio").balance.get())
        self.assertEqual(self.page(window, "transcribe").model.get(), "large-v3-turbo")
        self.assertEqual(self.page(window, "picture").position.get(), 50.0, "a value that does not fit is ignored")
        self.assertEqual(window.pages[window.shown].key, "transcribe")


class Jobs(QtTest):
    def run_job(self, window, page, run, finish=None):
        page.run = run
        if finish is not None:
            page.finish = finish
        window.start_job(page, {})
        self.assertTrue(window.busy)
        self.assertTrue(wait_for(lambda: not window.busy), "the job did not finish")

    def test_a_finished_job_reports_in_the_log(self):
        window = self.window()
        window.video.setText(str(self.video))
        page = self.page(window, "transcribe")
        page.result_text = lambda result: "fake report"

        def run(settings, progress):
            progress(50, "Halfway")
            return {"output": self.video}
        self.run_job(window, page, run)
        self.assertIn("Transcribe started.", window.log_text())
        self.assertIn("fake report", window.log_text())
        self.assertEqual(window.overall.text(), "Finished")
        self.assertEqual(window.last_output, self.video)
        self.assertTrue(window.folder_button.isEnabled())
        self.assertTrue(page.start_button.isEnabled(), "Start can be pressed again")

    def test_a_failed_job_says_why(self):
        window = self.window()
        window.video.setText(str(self.video))
        page = self.page(window, "transcribe")

        def run(settings, progress):
            raise davar_qt.DavarError("no sound")
        self.run_job(window, page, run)
        self.assertIn("Failed: no sound", window.log_text())
        self.assertEqual(window.overall.text(), "Ready")
        self.assertFalse(window.folder_button.isEnabled())

    def test_an_unexpected_error_is_shown_too(self):
        window = self.window()
        window.video.setText(str(self.video))
        page = self.page(window, "transcribe")

        def run(settings, progress):
            raise KeyError("words")
        self.run_job(window, page, run)
        self.assertIn("Unexpected error: KeyError", window.log_text())

    def test_a_new_video_is_carried_on_with(self):
        """Audio writes a new video: the window moves on to it, with the settings of the first."""
        window = self.window()
        window.video.setText(str(self.video))
        page = self.page(window, "audio")
        page.result_text = lambda result: "placed"
        made = self.folder / "talk_audio.mp4"
        made.write_bytes(b"")
        self.run_job(window, page, lambda settings, progress: {"output": made})
        self.assertEqual(window.video.text(), str(made))
        self.assertEqual(window.memory.owner, str(made))


if __name__ == "__main__":
    unittest.main()
