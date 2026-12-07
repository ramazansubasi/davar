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

    def test_the_graphics_card_line_follows_the_language(self):
        """Looked for once as Davar starts, but said again in the language chosen afterwards."""
        import transcript
        with mock.patch.dict(transcript._card, {"state": (None, ("no NVIDIA graphics card was found", {}))}):
            window = self.window()
            window.language_box.setCurrentText(i18n.LANGUAGES["tr"])
            window._change_language()
            page = self.page(window, "transcribe")
            page.missing()
            self.assertIn("NVIDIA ekran kartı bulunamadı", page.card_status.text())
            self.assertNotIn("was found", page.card_status.text())

    def test_numbers_have_a_point_whatever_the_system_language(self):
        """As in the Tk interface: 0.50, not 0,50 on a Turkish Windows."""
        from PySide6.QtCore import QLocale
        default = QLocale()
        self.addCleanup(QLocale.setDefault, default)
        QLocale.setDefault(QLocale(QLocale.Turkish, QLocale.Turkey))
        window = self.window()
        box = self.page(window, "rough_cut").findChild(davar_qt.QDoubleSpinBox)
        box.setValue(0.5)
        self.assertEqual(box.text(), "0.50")

    def test_the_speech_language_box_has_room_for_its_code(self):
        window = self.window()
        speech = self.page(window, "transcribe").speech.widget
        self.assertGreaterEqual(speech.minimumWidth(), 100)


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


def save_transcript(video, words, language="tr"):
    """A transcript of `video` as Transcribe would have saved it."""
    import json
    import transcript
    record = {"version": transcript.VERSION, "video": transcript._identity(video), "words": words,
              "model": "small", "language": language}
    transcript.transcript_path(video).write_text(json.dumps(record), encoding="utf-8")


WORDS = [["Merhaba", 1.0, 1.4], ["herkese.", 1.4, 2.0], ["Bugün", 8.0, 8.4], ["tuzda", 8.4, 8.9],
         ["konuşacağız.", 8.9, 9.6]]


class EveryPage(QtTest):
    def test_each_page_makes_the_settings_it_names(self):
        """What gui_logic says a page remembers is there on the Qt page, and reads back as it was set."""
        window = self.window()
        for page in window.pages:
            with self.subTest(page.key):
                self.assertEqual(set(page.initial), set(page.general + page.per_video))
                page.set_values(page.initial)
                self.assertEqual(page.values(page.general + page.per_video), page.initial)

    def test_every_page_can_be_shown_and_says_why_it_cannot_start(self):
        window = self.window()
        window.video.setText(str(self.video))
        for index, page in enumerate(window.pages):
            with self.subTest(page.key):
                window.show_page(index)
                page.refresh_state()
                self.assertEqual(page.start_button.isEnabled(), not page.status.text())

    def test_pages_read_what_the_others_hold(self):
        """The speakers are written once, on the Titles page; Content Analysis, Multicam and Rough Cut read them."""
        window = self.window()
        window.video.setText(str(self.video))
        self.page(window, "titles").speakers.set("Ayşe Yılmaz | Başkan | left\nAli Demir | Gazeteci | right")
        content_page = self.page(window, "content")
        content_page.refresh_state()
        self.assertIn("Ayşe Yılmaz, Ali Demir", content_page.prompt_status.text())
        multicam_page = self.page(window, "multicam")
        multicam_page.refresh_state()
        self.assertEqual([multicam_page.main_box.itemText(i) for i in range(multicam_page.main_box.count())],
                         ["Everyone (the wide shot)", "Ayşe Yılmaz", "Ali Demir"])
        rough = self.page(window, "rough_cut")
        rough.refresh_state()
        self.assertIn("Ayşe Yılmaz (left)", rough.seating.text())

    def test_a_speaker_without_a_name_is_counted_on_every_page(self):
        """A dash on the Titles page is the one asking the questions: no name on screen, but still a voice."""
        window = self.window()
        window.video.setText(str(self.video))
        self.page(window, "titles").speakers.set("-\nHalil Özen | Genel Yayın Yönetmeni")
        content_page = self.page(window, "content")
        content_page.refresh_state()
        self.assertIn("no name on screen, Halil Özen", content_page.prompt_status.text())
        self.assertEqual(content_page._people(), [("", ""), ("Halil Özen", "Genel Yayın Yönetmeni")])
        multicam_page = self.page(window, "multicam")
        multicam_page.refresh_state()
        self.assertEqual([multicam_page.main_box.itemText(i) for i in range(multicam_page.main_box.count())],
                         ["Everyone (the wide shot)", "Whoever speaks first", "Halil Özen"])
        rough = self.page(window, "rough_cut")
        rough.refresh_state()
        self.assertIn("no name on screen (middle), Halil Özen (middle)", rough.seating.text())
        self.assertEqual(rough.read_settings()["speakers"], 2)

    def test_a_choice_is_remembered_by_its_meaning(self):
        """The place of the names is kept as "right", whatever the language shows it as."""
        window = self.window()
        self.page(window, "titles").spot.set("right")
        window.language_box.setCurrentText(i18n.LANGUAGES["tr"])
        window._change_language()
        titles_page = self.page(window, "titles")
        self.assertEqual(titles_page.spot.get(), "right")
        self.assertEqual(titles_page.spot.widget.currentText(), "Sağ alt")

    def test_the_rough_cut_reads_its_settings(self):
        window = self.window()
        window.video.setText(str(self.video))
        save_transcript(self.video, WORDS)
        rough = self.page(window, "rough_cut")
        rough.keep_from.set("0:05")
        rough.remove.set("1:00-1:10")
        rough.fillers.set("yani, şey")
        settings = rough.read_settings()
        self.assertEqual(settings["analysis"]["keep_from"], 5.0)
        self.assertEqual(settings["analysis"]["remove"], [(60.0, 70.0)])
        self.assertEqual(settings["analysis"]["filler_words"], ["yani", "şey"])
        self.assertEqual(settings["output"], self.folder / "talk_cut.fcpxml")
        self.assertTrue(rough.start_button.isEnabled())

    def test_a_card_left_unticked_greys_what_was_added_after_it(self):
        window = self.window()
        titles_page = self.page(window, "titles")
        self.assertFalse(titles_page.topics_on.get())
        self.assertFalse(titles_page.topic_box.isEnabled())
        titles_page.topics_on.set(True)
        self.assertTrue(titles_page.topic_box.isEnabled())

    def test_the_multicam_cameras_are_kept_with_their_role_and_size(self):
        window = self.window()
        window.video.setText(str(self.video))
        camera = self.folder / "close.mp4"
        camera.write_bytes(b"")
        multicam_page = self.page(window, "multicam")
        multicam_page.add(camera)
        self.assertEqual(multicam_page.cameras.get(), [f"{camera}|0|fill"])
        window._remember()
        again = self.window()
        self.assertEqual(self.page(again, "multicam").cameras.get(), [f"{camera}|0|fill"])


class FullProcess(QtTest):
    def test_the_steps_run_one_after_the_other(self):
        window = self.window()
        window.video.setText(str(self.video))
        save_transcript(self.video, WORDS)
        full = self.page(window, "full")
        for key, _hint in full.STEPS:
            getattr(full, "do_" + key).set(key in ("transcribe", "content"))
        ran = []
        for key in ("transcribe", "content"):
            page = self.page(window, key)
            page.run = lambda settings, progress, key=key: ran.append(key) or {"output": self.video}
            page.result_text = lambda result: ""
            page.finish = lambda result: result
        full.start_button.click()
        self.assertTrue(wait_for(lambda: full.run_state is None, seconds=10), "the full process did not end")
        self.assertEqual(ran, ["transcribe", "content"])
        self.assertEqual(full.marks["transcribe"].text(), "done")
        self.assertEqual(full.marks["content"].text(), "done")
        self.assertIsNone(window.running)
        self.assertIn("Full process started", window.log_text())


class ReviewList(QtTest):
    CANDIDATES = [
        {"kind": "alone", "confidence": "high", "selected": True, "start": 1.0, "end": 1.5,
         "parts": [["eee", True], ["bugün", False]]},
        {"kind": "before_word", "confidence": "medium", "selected": False, "start": 3.0, "end": 3.4,
         "parts": [["ıı", True]]},
        {"kind": "noise", "confidence": "low", "selected": False, "start": 5.0, "end": 5.2, "parts": []},
    ]

    def make(self):
        import copy
        import roughcut
        from qt_windows import ReviewWindow
        patcher = mock.patch.object(roughcut, "cut_plan", lambda state: ([], []))
        patcher.start()
        self.addCleanup(patcher.stop)
        state = {"candidates": copy.deepcopy(self.CANDIDATES), "has_transcript": True, "fps": 25.0}
        return ReviewWindow(None, state), state

    def test_ticks_change_and_cancel_puts_them_back(self):
        window, state = self.make()
        self.assertEqual(window.table.rowCount(), 3)
        self.assertEqual(window.table.item(0, 0).text(), "☑")
        window._click(1, 0)  # the tick column
        self.assertTrue(state["candidates"][1]["selected"])
        self.assertEqual(window.table.item(1, 0).text(), "☑")
        self.assertIn("2 of 3 candidates", window.summary.text())
        window.reject()
        self.assertFalse(window.approved)
        self.assertEqual([c["selected"] for c in state["candidates"]], [True, False, False])

    def test_apply_keeps_the_ticks(self):
        window, state = self.make()
        window._set_all(True)
        window._apply()
        self.assertTrue(window.approved)
        self.assertEqual([c["selected"] for c in state["candidates"]], [True, True, True])

    def test_views_and_the_medium_ones(self):
        window, state = self.make()
        window.view.setCurrentText("Non-speech sounds")
        self.assertEqual(window.rows, [2])
        window.view.setCurrentText("All")
        window._tick_medium()
        self.assertTrue(state["candidates"][1]["selected"])
        self.assertIn("ee", window.table.cellWidget(0, 5).text())

    def test_the_rough_cut_asks_before_cutting(self):
        window = self.window()
        rough = self.page(window, "rough_cut")
        import roughcut
        state = {"candidates": [dict(self.CANDIDATES[0])]}
        settings = {"ask": True}
        with mock.patch.object(rough, "review", return_value=False):
            self.assertIsNone(rough.finish({"state": state, "settings": settings}), "cancelled: nothing written")
        with mock.patch.object(rough, "review", return_value=True), \
                mock.patch.object(roughcut, "apply", return_value={"output": "cut"}) as apply:
            settings.update(output="o", review=False, close_up=None, places=[], speakers=2, every=30,
                            mark_joins=True)
            self.assertEqual(rough.finish({"state": state, "settings": settings}), {"output": "cut"})
            apply.assert_called_once()


class TranscriptEditor(QtTest):
    def test_a_corrected_line_is_saved_and_offered_to_the_dictionary(self):
        import dictionary
        import transcript
        from qt_windows import TranscriptWindow
        patcher = mock.patch.object(dictionary, "dictionary_path", lambda: self.folder / "dictionary.txt")
        patcher.start()
        self.addCleanup(patcher.stop)
        save_transcript(self.video, WORDS)
        record = transcript.load(self.video)
        window = TranscriptWindow(None, record, self.video)
        self.assertEqual(window.table.rowCount(), len(window.groups))
        last = len(window.groups) - 1
        window._select(last)
        window.entry.setText(window.entry.text().replace("tuzda", "Tuzla'da"))
        with mock.patch.object(window, "ask", return_value=True):
            window._save()
        self.assertIn("Text corrected: 1 lines saved.", window.summary)
        self.assertIn("Tuzla'da", [w[0] for w in transcript.load(self.video)["words"]])
        self.assertEqual(dictionary.load(self.folder / "dictionary.txt"), [(("tuzda",), "Tuzla")],
                         "the suffix stays out of the dictionary")

    def test_the_transcribe_page_opens_it_only_with_a_transcript(self):
        window = self.window()
        window.video.setText(str(self.video))
        page = self.page(window, "transcribe")
        page.refresh_state()
        self.assertFalse(page.edit_button.isEnabled())
        save_transcript(self.video, WORDS)
        page.refresh_state()
        self.assertTrue(page.edit_button.isEnabled())


if __name__ == "__main__":
    unittest.main()
