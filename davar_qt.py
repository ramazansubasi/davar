"""davar interface on Qt (PySide6) - pick a workflow on the left, a video at the top, and start.

The Qt interface is being built next to the Tk one (davar_gui.pyw), page by page; until every
page is here, the ones not yet moved say so and Davar.bat still opens the Tk interface.
Started with:  pythonw davar_qt.py [video]

To add a workflow: write a class derived from Page (build, missing, read_settings, run,
result_text) and add it to PAGES. Make each remembered setting with `self.setting(name, widget)`
(see qt_settings.py) and name it in `general` or `per_video`; it is then remembered between
sessions (see memory.py) just as in the Tk interface, in the same settings file.

Nothing here makes a QApplication on import, so the tests can load the module without a screen.
"""

import html
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal  # noqa: E402
from PySide6.QtGui import QDesktopServices, QFont  # noqa: E402
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout,  # noqa: E402
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
                               QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget,
                               QTextEdit, QVBoxLayout, QWidget)

import audio  # noqa: E402
import dictionary  # noqa: E402
import i18n  # noqa: E402
import memory  # noqa: E402
import picture  # noqa: E402
import transcript  # noqa: E402
from common import VERSION, DavarError  # noqa: E402
from i18n import N_, _  # noqa: E402
from qt_settings import Held, bind  # noqa: E402

BACKGROUND = "#0F131A"
PANEL = "#161B24"
CARD = "#1C2330"
BORDER = "#2A3342"
FIELD = "#0F131A"
TEXT = "#E8ECF2"
MUTED = "#8C97A8"
RED = "#E30613"
RED_DARK = "#B80510"
ACCENT = "#FF7880"
SPEECH_LANGUAGES = ["tr", "en", "de", "fr", "es", "it", "pt", "nl", "ru", "ar"]
WINDOW = (1180, 900)  # the size the window opens at when the screen has room for it
REMEMBER_AFTER = 600  # ms: settings are written once the changes stop for this long

STYLE = f"""
QMainWindow, QWidget#root {{ background: {BACKGROUND}; }}
QWidget {{ color: {TEXT}; font-family: "Segoe UI"; font-size: 10pt; }}
QFrame#panel {{ background: {PANEL}; border-radius: 4px; }}
QFrame#panel QLabel, QFrame#panel QCheckBox {{ background: transparent; }}
QFrame#card {{ background: {CARD}; border-radius: 4px; }}
QLabel#logo {{ color: white; font-size: 22pt; font-weight: bold; }}
QLabel#title {{ color: white; font-size: 20pt; font-weight: 600; }}
QLabel#tag {{ color: {ACCENT}; font-size: 9pt; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#cardTitle, QCheckBox#cardTitle {{ color: white; font-size: 11pt; font-weight: 600; }}
QLabel#cardMuted {{ color: {MUTED}; font-size: 9pt; }}
QCheckBox:disabled, QLabel:disabled {{ color: {MUTED}; }}
QCheckBox::indicator {{ width: 14px; height: 14px; background: {FIELD}; border: 1px solid {BORDER}; }}
QCheckBox::indicator:checked {{ background: {RED}; border-color: {RED}; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit, QListWidget#files {{
    background: {FIELD}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px;
    selection-background-color: #36415A; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {ACCENT}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ background: {CARD}; color: {MUTED}; }}
QComboBox QAbstractItemView {{ background: {FIELD}; color: {TEXT}; selection-background-color: {RED}; }}
QPushButton {{ background: #2A3342; color: {TEXT}; border: none; padding: 6px 14px; font-weight: 600; }}
QPushButton:hover {{ background: #36415A; }}
QPushButton:disabled {{ background: #1F2632; color: #566072; }}
QPushButton#main {{ background: {RED}; color: white; padding: 10px 30px; font-size: 12pt; }}
QPushButton#main:hover {{ background: {RED_DARK}; }}
QPushButton#main:disabled {{ background: #3A2327; color: #8A6D70; }}
QListWidget#menu {{ background: {BACKGROUND}; border: none; font-size: 11pt; font-weight: 600; outline: 0; }}
QListWidget#menu::item {{ padding: 10px 18px; margin-bottom: 2px; background: {PANEL}; }}
QListWidget#menu::item:selected {{ background: {RED}; color: white; }}
QProgressBar {{ background: {FIELD}; border: 1px solid {BORDER}; height: 10px; }}
QProgressBar::chunk {{ background: {RED}; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: {PANEL}; width: 12px; }}
QScrollBar::handle:vertical {{ background: #2A3342; min-height: 24px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
"""


def media_types():
    """The file types offered when choosing a video, as a Qt file dialog filter."""
    return (_("Video and audio files") + " (*.mp4 *.mov *.mkv *.avi *.mts *.m4v *.webm *.wav *.mp3);;"
            + _("All files") + " (*.*)")


def label(text, name=None, wrap=False):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    if wrap:
        widget.setWordWrap(True)
    return widget


def frame(name, vertical=True, margins=(0, 0, 0, 0), spacing=6):
    holder = QFrame()
    holder.setObjectName(name)
    layout = QVBoxLayout(holder) if vertical else QHBoxLayout(holder)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return holder, layout


class Page(QFrame):
    """One workflow's page. The video, output folder, progress bar and log are shared
    (they sit at the top and bottom of the window); a page holds only its own settings."""

    name = ""  # shown in the menu
    description = ""
    ready = True  # False for a workflow that has not been moved to this interface yet
    needs_video = True  # False if it can also run without a selected video
    numbered = True  # False for a page shown without a number in the menu
    key = ""  # the page's name in the settings file
    general = ()  # settings remembered as last used, whatever the video
    per_video = ()  # settings remembered with the video they were entered for

    def __init__(self, app, number):
        super().__init__()
        self.setObjectName("panel")
        self.app = app
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.setSpacing(4)
        top = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(label(_("WORKFLOW") + (f"  /  {number:02d}" if number else ""), "tag"))
        left.addWidget(label(_(self.name), "title"))
        top.addLayout(left)
        top.addStretch(1)
        self.status = label("", "muted", wrap=True)
        self.status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        if self.ready:  # the button sits at the top so it stays visible however long the settings grow
            if self.general:
                defaults = QPushButton(_("Back to defaults"))
                defaults.clicked.connect(self._back_to_defaults)
                top.addWidget(defaults, 0, Qt.AlignTop)
            self.start_button = QPushButton(_("Start"))
            self.start_button.setObjectName("main")
            self.start_button.clicked.connect(self._start)
            top.addWidget(self.start_button, 0, Qt.AlignTop)
        outer.addLayout(top)
        outer.addWidget(self.status)  # why Start cannot be pressed; empty when it can
        description = label(_(self.description), "muted", wrap=True)
        outer.addWidget(description)
        outer.addSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(0, 0, 8, 0)
        self.body.setSpacing(10)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        self.build(self.body)
        self.body.addStretch(1)
        self.initial = self.values(self.general + self.per_video)  # what a fresh page shows
        for name in self.initial:
            getattr(self, name).on_change(self.app.remember_soon)

    # --- for subclasses to fill in ---------------------------------------------
    def build(self, body):
        """Place the workflow's own settings in the layout `body`, usually as cards."""

    def missing(self):
        """Return a description of what stops it from starting, or "" when it can start."""
        return ""

    def read_settings(self):
        """Return the settings as a dict; raise ValueError for an invalid value."""
        return {}

    def run(self, settings, progress):
        """Do the work (called in the background); return a dict that contains "output"."""

    def result_text(self, result):
        return ""

    def finish(self, result):
        """Called in the main window when the work is done; may ask the user something and
        change the result. Returning None means the work was cancelled."""
        return result

    # --- settings ----------------------------------------------------------------
    def setting(self, name, widget):
        """Keep `widget`'s value as the setting `name`; Start is checked again whenever it changes."""
        bound = bind(widget)
        bound.on_change(self.refresh_state)
        setattr(self, name, bound)
        return widget

    def values(self, names):
        return {name: getattr(self, name).get() for name in names}

    def set_values(self, values):
        for name, value in values.items():
            getattr(self, name).set(value)
        self.refresh_state()

    def _back_to_defaults(self):
        """The settings shared by every video go back to what Davar starts with. What belongs to
        the video (trim times and the like) stays."""
        self.set_values({name: self.initial[name] for name in self.general})

    # --- shared pieces ---------------------------------------------------------
    def card(self, body, title, description="", toggle=None):
        """A card with a title, added to `body`; returns the layout for its contents. With
        `toggle` (the name of a setting) the title is a tick box and the contents are greyed
        out while it is unticked."""
        card, layout = frame("card", margins=(16, 12, 16, 12))
        if toggle:
            heading = self.setting(toggle, QCheckBox(title))
            heading.setObjectName("cardTitle")
            layout.addWidget(heading)
        else:
            layout.addWidget(label(title, "cardTitle"))
        inside = QWidget()
        inside_layout = QVBoxLayout(inside)
        inside_layout.setContentsMargins(26 if toggle else 0, 0, 0, 0)
        inside_layout.setSpacing(6)
        if description:
            inside_layout.addWidget(label(description, "cardMuted", wrap=True))
        contents = QVBoxLayout()
        contents.setSpacing(8)
        inside_layout.addLayout(contents)
        layout.addWidget(inside)
        if toggle:
            box = getattr(self, toggle)
            box.on_change(lambda: self._grey(inside, box.get()))
            self._grey(inside, box.get())
        body.addWidget(card)
        return contents

    @staticmethod
    def _grey(inside, on):
        for child in inside.findChildren(QWidget):
            if not isinstance(child, QLabel) or child.objectName() != "cardMuted":
                child.setEnabled(on)

    def check_row(self, layout, name, text, hint, checked):
        """A tick box with a hint beside it, kept as the setting `name`."""
        row = QHBoxLayout()
        box = self.setting(name, QCheckBox(text))
        box.setChecked(checked)
        row.addWidget(box)
        row.addSpacing(14)
        row.addWidget(label(hint, "cardMuted", wrap=True), 1)
        layout.addLayout(row)
        return box

    def labelled(self, layout, text, widget, hint=""):
        """A row: a label, a widget and a hint."""
        row = QHBoxLayout()
        row.addWidget(label(text))
        row.addSpacing(12)
        row.addWidget(widget)
        if hint:
            row.addSpacing(12)
            row.addWidget(label(hint, "cardMuted", wrap=True), 1)
        else:
            row.addStretch(1)
        layout.addLayout(row)
        return widget

    def refresh_state(self):
        if not self.ready or not hasattr(self, "initial"):  # not while it is being built
            return
        if self.app.busy:
            self.start_button.setEnabled(False)
            return
        no_video = self.needs_video and not self.app.video.text().strip()
        reason = _("Choose a video at the top first") if no_video else self.missing()
        self.start_button.setEnabled(not reason)
        self.status.setText(reason)
        self.status.setVisible(bool(reason))

    def _start(self):
        try:
            settings = self.read_settings()
        except ValueError:
            self.app.log(_("One of the number boxes holds something that is not a number."), error=True)
            return
        except DavarError as e:
            self.app.log(_("Failed: {message}").format(message=e), error=True)
            return
        self.app.start_job(self, settings)


class AudioPage(Page):
    name = N_("Audio")
    description = N_("Puts separately recorded audio in its place in the video and sets the loudness. "
                     "The picture is not re-encoded; the result is written as a new video and the next "
                     "steps continue with it.")
    key = "audio"
    general = ("normalize", "balance", "denoise")
    per_video = ("clips",)

    def build(self, body):
        self.files = []
        self.clips = Held(lambda: [str(path) for path in self.files], self._set_files)
        self.clips.on_change(self.refresh_state)

        g = self.card(body, _("Separately recorded audio"),
                      _("A lavalier microphone, an audio recorder or parts recorded afterwards. Davar finds "
                        "by itself where each one belongs in the video, matches its level to the video's "
                        "audio and replaces the video's audio there. Audio that does not occur in the "
                        "video is not placed."))
        row = QHBoxLayout()
        self.listbox = QListWidget()
        self.listbox.setObjectName("files")
        self.listbox.setSelectionMode(QListWidget.ExtendedSelection)
        self.listbox.setFixedHeight(96)
        row.addWidget(self.listbox, 1)
        buttons = QVBoxLayout()
        add = QPushButton(_("Add…"))
        add.clicked.connect(self._browse)
        remove = QPushButton(_("Remove"))
        remove.clicked.connect(self._remove)
        buttons.addWidget(add)
        buttons.addWidget(remove)
        buttons.addStretch(1)
        row.addLayout(buttons)
        g.addLayout(row)

        g = self.card(body, _("Loudness"))
        self.check_row(g, "normalize", _("Bring to YouTube loudness"),
                       _("Sets the audio to -14 LUFS; fixes audio that is too quiet or too loud"), True)
        self.check_row(g, "balance", _("Balance the speakers' levels"), _("Raises the quiet speaker; check by ear"),
                       False)
        self.check_row(g, "denoise", _("Reduce background noise"), _("Lowers hum and hiss; check by ear"), False)

        self.card(body, _("Coming next"),
                  _("For recordings where each speaker has their own microphone: lowering the bleed "
                    "that reaches the microphone of the person who is not speaking."))

    def _browse(self):
        start = self.app.video_path().parent if self.app.video.text().strip() else None
        types = (_("Audio and video files") + " (*.wav *.mp3 *.m4a *.aac *.ogg *.flac *.mp4 *.mov *.mkv);;"
                 + _("All files") + " (*.*)")
        paths, _chosen = QFileDialog.getOpenFileNames(self, _("Choose the separate audio files"),
                                                      str(start) if start and start.is_dir() else "", types)
        for path in paths:
            self.add(path)

    def add(self, path):
        path = Path(os.path.normpath(path))
        if path not in self.files:
            self.files.append(path)
            self.listbox.addItem(path.name)
        self.clips.changed()

    def _remove(self):
        for i in sorted((self.listbox.row(item) for item in self.listbox.selectedItems()), reverse=True):
            self.listbox.takeItem(i)
            del self.files[i]
        self.clips.changed()

    def _set_files(self, paths):
        """Replace the list; a remembered file that is no longer there is dropped."""
        self.files.clear()
        self.listbox.clear()
        for path in paths:
            if Path(path).is_file():
                path = Path(os.path.normpath(path))
                if path not in self.files:
                    self.files.append(path)
                    self.listbox.addItem(path.name)

    def missing(self):
        if not (self.files or self.normalize.get() or self.balance.get() or self.denoise.get()):
            return _("Add an audio file or tick an operation")
        return ""

    def read_settings(self):
        return dict(video=self.app.video_path(), clips=list(self.files), folder=self.app.output_folder(),
                    normalize=self.normalize.get(), balance=self.balance.get(), denoise=self.denoise.get())

    def run(self, settings, progress):
        return audio.process(progress=progress, **settings)

    def finish(self, result):
        self.app.continue_with(result["output"])  # the next steps should work on the new video
        self.clips.set([])  # they are in the new video now
        return result

    def result_text(self, result):
        return (audio.report(result) + "\n"
                + _("The video field now points to this new file; the next steps work on it."))


class PicturePage(Page):
    name = N_("Picture")
    description = N_("Reframes the video to 16:9 and holds a tripod shot still. The picture is re-encoded and "
                     "written as a new video; the audio is not touched, so a transcript already made stays "
                     "valid. The next steps continue with the new video.")
    key = "picture"
    general = ("reframe", "position", "lock")

    def build(self, body):
        g = self.card(body, _("Reframe to 16:9"),
                      _("Cuts the sides of a picture wider than 16:9 (most phones), or the top and bottom of "
                        "a narrower one, so that it fills the YouTube frame with no black bars."), toggle="reframe")
        self.reframe.set(True)
        position = QSpinBox()
        position.setRange(0, 100)
        position.setSingleStep(5)
        position.setValue(50)
        self.labelled(g, _("Position of the frame"), self.setting("position", position),
                      _("0 = keep the left (or top) edge, 50 = middle, 100 = keep the right (or bottom) edge"))

        self.card(body, _("Lock the frame (tripod shots)"),
                  _("A phone on a tripod still makes the picture pump and hop while it hunts for focus, and "
                    "the frame creeps over a long recording. Every frame is lined up with one reference "
                    "frame, so the background stands perfectly still and cuts show less. The blur of the "
                    "moment the focus slips stays. Only for a camera that does not move. Needs OpenCV.\n"
                    "It takes one to two times the length of the video; the time left is shown at the bottom."),
                  toggle="lock")
        self.lock.set(True)

    def missing(self):
        if not (self.reframe.get() or self.lock.get()):
            return _("Tick an operation")
        return ""

    def read_settings(self):
        return dict(video=self.app.video_path(), folder=self.app.output_folder(),
                    aspect="16:9" if self.reframe.get() else None, position=float(self.position.get()),
                    lock=self.lock.get())

    def run(self, settings, progress):
        return picture.process(progress=progress, **settings)

    def finish(self, result):
        self.app.continue_with(result["output"])  # the next steps should work on the new video
        return result

    def result_text(self, result):
        return (picture.report(result) + "\n"
                + _("The video field now points to this new file; the next steps work on it."))


class TranscribePage(Page):
    name = N_("Transcribe")
    description = N_("Transcribes the speech once, word by word with timing, and saves it next to the "
                     "video. The later workflows use this; the same video is not transcribed again.")
    key = "transcribe"
    general = ("srt", "text", "model", "use_card")  # the speech language is kept apart: other pages read it too

    def build(self, body):
        g = self.card(body, _("Status"))
        self.saved_status = label("", wrap=True)
        g.addWidget(self.saved_status)
        row = QHBoxLayout()
        self.edit_button = QPushButton(_("Edit the text…"))
        self.edit_button.clicked.connect(self._edit_text)
        self.edit_button.setEnabled(False)  # the transcript window has not been moved to this interface yet
        self.edit_button.setToolTip(_("Not moved to this interface yet: open Davar.bat to use it."))
        dictionary_button = QPushButton(_("Open the dictionary"))
        dictionary_button.clicked.connect(self._open_dictionary)
        row.addWidget(self.edit_button)
        row.addWidget(dictionary_button)
        row.addSpacing(12)
        row.addWidget(label(_("Dictionary: teach a word that is always misspelt once, then it fixes itself"),
                            "cardMuted", wrap=True), 1)
        g.addLayout(row)

        g = self.card(body, _("Transcription"),
                      _("Runs on your computer; nothing is sent to the internet. With small it takes about a "
                        "third of the length of the video, with large-v3-turbo about as long as the video; "
                        "the model is downloaded on first use."))
        speech = QComboBox()
        speech.setEditable(True)
        speech.addItems(SPEECH_LANGUAGES)
        speech.setCurrentText(i18n.load_settings().get("speech_language", "tr"))
        self.speech = bind(speech)  # kept apart from the page's settings: other pages read it too
        self.labelled(g, _("Speech language"), speech, _("language code of the speech: tr, en, de …"))
        model = QComboBox()
        model.addItems(list(transcript.MODELS))
        model.setCurrentText("small")
        self.labelled(g, _("Accuracy"), self.setting("model", model),
                      _("small is quick · large-v3-turbo gets names and suffixes right far "
                        "more often, about 2.5 times slower (1.6 GB download)"))
        force = self.setting("force", QCheckBox(_("Transcribe again even if a transcript is saved")))
        g.addWidget(force)
        self.card_box = self.setting("use_card", QCheckBox(_("Use the NVIDIA graphics card")))
        self.card_box.setChecked(True)
        self.use_card.on_change(lambda: transcript.use_card(self.use_card.get()))
        g.addWidget(self.card_box)
        self.card_status = label("", "cardMuted", wrap=True)
        g.addWidget(self.card_status)

        g = self.card(body, _("Extra files"), _("Made from the transcript; nothing is transcribed again."))
        self.check_row(g, "srt", _("Subtitle file (.srt)"), _("Uploaded in YouTube Studio → Subtitles"), True)
        self.check_row(g, "text", _("Time-stamped text (.txt)"), _("Each line starts with [minute:second]"), True)

    def missing(self):
        saved = self.app.transcript()
        if saved:
            self.saved_status.setText(
                _("A transcript is saved for this video: {words} words, model {model}. "
                  "Start will only write the extra files.").format(words=len(saved["words"]), model=saved["model"]))
        else:
            self.saved_status.setText(_("This video has not been transcribed yet."))
        if not transcript.card_checked():  # Davar looks for it as it starts
            self.card_box.setEnabled(False)
            self.card_status.setText(_("Looking for a graphics card…"))
            return ""
        card, why = transcript.graphics_card()
        self.card_box.setEnabled(bool(card))
        self.card_status.setText(
            _("{name}: transcribing runs on it, usually several times quicker than on the processor. Untick to use "
              "the processor; if the card runs out of memory, the processor carries on.").format(name=card)
            if card else _("Not usable: {reason}. The processor is used.").format(reason=why))
        return ""

    def _edit_text(self):
        pass  # see missing(): the button stays greyed until the transcript window is moved here

    def _open_dictionary(self):
        path = dictionary.dictionary_path()
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# Davar personal dictionary. Each line: wrong = right\n"
                            "# Example:\n# tuzda = Tuzla\n# top sen = TÜPSAN\n", encoding="utf-8")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        self.app.log(_("Dictionary file: {path}").format(path=path) + "\n"
                     + _("Each line: wrong = right. Once saved it applies to every transcript, new and old."))

    def read_settings(self):
        language = self.speech.get().strip().lower() or "tr"
        i18n.save_setting("speech_language", language)
        return dict(video=self.app.video_path(), folder=self.app.output_folder(), srt=self.srt.get(),
                    text=self.text.get(), model=self.model.get(), language=language, force=self.force.get(),
                    use_card=self.use_card.get())  # the same choice holds for the subtitles of Social Clips

    def run(self, settings, progress):
        return transcript.transcribe(progress=progress, **settings)

    def result_text(self, result):
        return transcript.report(result)


class NotMoved(Page):
    """A workflow that works in the Tk interface but has not been moved here yet. Its settings
    are left alone in the settings file, so nothing entered there is lost."""

    ready = False

    def build(self, body):
        self.card(body, _("Not moved yet"), _("Not moved to this interface yet: open Davar.bat to use it."))


class FullProcessPage(NotMoved):
    name = N_("Full Process")
    description = N_("Runs the workflows you tick one after the other, unattended: choose the video, press Start "
                     "and come back to the timeline, the texts, the titles and the clips. Each step uses the "
                     "settings on its own page, so set them there once.")
    key = "full"
    numbered = False


class RoughCutPage(NotMoved):
    name = N_("Rough Cut")
    description = N_("Finds silences, “uh / um” hesitations and the filler words you choose, and prepares "
                     "a trimmed timeline for DaVinci Resolve. The original video is not touched. "
                     "In Resolve: File → Import → Timeline…")
    key = "rough_cut"


class MultiCamPage(NotMoved):
    name = N_("Multicam Edit")
    description = N_("For a programme filmed with several cameras: cuts to the camera of whoever is speaking, "
                     "and back to the wide shot now and then. The other cameras' files are matched to the video "
                     "by their sound and placed on the Rough Cut timeline, picture only, above the video.")
    key = "multicam"


class ContentAnalysisPage(NotMoved):
    name = N_("Content Analysis")
    description = N_("Has an AI write the YouTube texts: title suggestions, a description with chapters, tags, "
                     "a summary and social clip candidates. No key and no fee: Claude Code or Codex, when one is "
                     "installed, is asked straight away with your own Claude or ChatGPT subscription; otherwise "
                     "you paste Davar's prompt into an AI chat and its answer back here.")
    key = "content"


class TitlesPage(NotMoved):
    name = N_("Titles")
    description = N_("Makes lower thirds: a speaker's name and title, and the topic being talked about. "
                     "Ready videos with a transparent background and a soft entrance and exit; Davar puts "
                     "them on the timeline, or drag them onto the track above the video in Resolve.")
    key = "titles"


class VisualAssetsPage(NotMoved):
    name = N_("Visual Assets")
    description = N_("Cuts in pictures where the talk names something that can be shown: an AI lists the places, "
                     "people, documents and events named, you put a picture for each in a folder, and Davar places "
                     "them full screen with a slow zoom on the Rough Cut timeline, below the titles.")
    key = "visuals"


class SocialClipsPage(NotMoved):
    name = N_("Social Clips")
    description = N_("Cuts the range you choose from a landscape video into a vertical (9:16) Reels / Shorts "
                     "video. Puts the speaker's frame over a blurred background and adds a headline, "
                     "subtitles and an intro cover.")
    key = "social_clips"


class PublishPage(NotMoved):
    name = N_("Publish")
    description = N_("Draws the YouTube thumbnail on a good frame of the video and writes what is pasted into "
                     "YouTube Studio into one sheet: the title, the description with its chapters, the tags and "
                     "the subtitle file, checked against YouTube's limits. The texts are those of Content Analysis.")
    key = "publish"


PAGES = [FullProcessPage, AudioPage, PicturePage, TranscribePage, RoughCutPage, MultiCamPage, ContentAnalysisPage,
         TitlesPage, VisualAssetsPage, SocialClipsPage, PublishPage]


def page_number(page_class):
    """The number of a workflow in the menu, or None for a page shown without one."""
    numbered = [p for p in PAGES if p.numbered]
    return numbered.index(page_class) + 1 if page_class.numbered else None


class Job(QObject):
    """Carries a background job's news to the window: Qt delivers signals sent from another
    thread in the window's own thread, so the widgets are only touched there."""

    progress = Signal(float, str)
    done = Signal(object, object)  # the page, its result
    failed = Signal(str)


class App(QMainWindow):
    card_found = Signal(str, str)  # the graphics card looked for in the background: its name, or why not

    def __init__(self, argv=()):
        super().__init__()
        self.setWindowTitle(f"Davar {VERSION}")
        self.setStyleSheet(STYLE)
        self.resize(*WINDOW)
        self.setMinimumSize(960, 520)
        self.busy = False
        self.job_page = None
        self.last_output = None
        self.owner = None  # the video whose own settings (trim times ...) are on screen
        self.restoring = True  # while settings are being put back nothing is written
        self._inherit = False
        self.pages = []
        self._pending = QTimer(self)
        self._pending.setSingleShot(True)
        self._pending.timeout.connect(self._remember)
        self.job = Job()
        self.job.progress.connect(self._progress)
        self.job.done.connect(self._done)
        self.job.failed.connect(self._failed)
        self.card_found.connect(self._tell_card)
        last = i18n.load_settings()
        keys = [p.key for p in PAGES]
        page = last.get("last_page")  # the key of the page; a number from before the Full Process page
        if type(page) is int and 0 <= page < len(PAGES) - 1:
            page = keys[page + 1]
        self.shown = keys.index(page) if page in keys else keys.index("audio")
        self._build()
        start = last.get("last_video")
        if len(argv) > 1 and Path(argv[1]).is_file():  # a file dropped onto the launcher
            start = argv[1]
        if isinstance(start, str) and Path(start).is_file():  # else carry on with the last video
            self.video.setText(start)
        threading.Thread(target=self._look_for_card, daemon=True).start()

    # --- layout -----------------------------------------------------------------
    def _build(self):
        """Create every widget. Called again when the interface language changes."""
        self.restoring = True  # until _recall has filled the new pages
        old = self.centralWidget()
        root = QWidget()
        root.setObjectName("root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        layout.addWidget(self._header())
        middle = QHBoxLayout()
        middle.setSpacing(12)
        self.menu = QListWidget()
        self.menu.setObjectName("menu")
        self.menu.setFixedWidth(250)
        self.stack = QStackedWidget()
        self.pages = []
        for page_class in PAGES:
            number = page_number(page_class)
            page = page_class(self, number)
            self.pages.append(page)
            self.stack.addWidget(page)
            item = QListWidgetItem((f"{number:02d}    " if number else "") + _(page_class.name))
            if not page_class.ready:
                item.setForeground(Qt.gray)
            self.menu.addItem(item)
        self.menu.currentRowChanged.connect(self.show_page)
        middle.addWidget(self.menu)
        middle.addWidget(self.stack, 1)
        layout.addLayout(middle, 1)
        layout.addWidget(self._footer())
        self.setCentralWidget(root)
        if old is not None:
            old.deleteLater()
        self.menu.setCurrentRow(self.shown)
        self._recall()
        self.log(_("Davar is ready. Choose a video, then a workflow on the left."))

    def _header(self):
        top, layout = frame("panel", vertical=False, margins=(22, 16, 22, 16))
        left = QVBoxLayout()
        left.addWidget(label("DAVAR", "logo"))
        left.addWidget(label(_("Pre-edit helper for DaVinci Resolve") + f"  ·  v{VERSION}", "muted"))
        row = QHBoxLayout()
        row.addWidget(label(_("Interface"), "muted"))
        self.language_box = QComboBox()
        self.language_box.addItems(list(i18n.LANGUAGES.values()))
        self.language_box.setCurrentText(i18n.LANGUAGES[i18n.language()])
        self.language_box.activated.connect(lambda _index: self._change_language())
        row.addWidget(self.language_box)
        row.addStretch(1)
        left.addLayout(row)
        layout.addLayout(left)
        layout.addStretch(1)

        right = QGridLayout()
        right.setHorizontalSpacing(10)
        video, folder = getattr(self, "video", None), getattr(self, "folder", None)
        self.video, self.folder = QLineEdit(), QLineEdit()
        if video is not None:  # built again for another language: what was typed stays
            self.video.setText(video.text())
            self.folder.setText(folder.text())
        for row_number, (text, field, choose) in enumerate(((_("Video / audio file"), self.video, self._choose_video),
                                                            (_("Output folder"), self.folder, self._choose_folder))):
            field.setMinimumWidth(420)
            right.addWidget(label(text), row_number, 0, Qt.AlignRight)
            right.addWidget(field, row_number, 1)
            button = QPushButton(_("Choose"))
            button.clicked.connect(choose)
            right.addWidget(button, row_number, 2)
        hint = label(_("Leave empty to write the outputs next to the video"), "muted")
        hint.setStyleSheet("font-size: 8pt;")
        right.addWidget(hint, 2, 1)
        layout.addLayout(right)
        self.video.textChanged.connect(lambda _text: self._video_changed())
        self.folder.textChanged.connect(lambda _text: (self._refresh_pages(), self.remember_soon()))
        return top

    def _footer(self):
        bottom, layout = frame("panel", margins=(18, 12, 18, 12))
        row = QHBoxLayout()
        row.addWidget(label(_("PROCESS"), "tag"))
        row.addStretch(1)
        self.overall = label(_("Ready"))
        row.addWidget(self.overall)
        row.addSpacing(14)
        self.folder_button = QPushButton(_("Show the output in its folder"))
        self.folder_button.setEnabled(False)
        self.folder_button.clicked.connect(self._open_folder)
        row.addWidget(self.folder_button)
        layout.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(10)
        layout.addWidget(self.bar)
        layout.addWidget(label(_("LOG"), "tag"))
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setFont(QFont("Consolas", 10))
        self.log_box.setFixedHeight(120)
        self.log_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout.addWidget(self.log_box)
        return bottom

    def _look_for_card(self):
        """Look for a graphics card for transcribing (in the background: it takes a moment)."""
        card, why = transcript.graphics_card()
        self.card_found.emit(card or "", why or "")

    def _tell_card(self, card, why):
        page = next(p for p in self.pages if isinstance(p, TranscribePage))
        transcript.use_card(page.use_card.get())
        self.log(_("Graphics card: {name}, used for transcribing (it can be switched off on the Transcribe "
                   "page).").format(name=card) if card else
                 _("Transcribing runs on the processor: {reason}.").format(reason=why))
        self._refresh_pages()

    # --- shared behaviour ---------------------------------------------------------
    def _change_language(self):
        code = next(c for c, name in i18n.LANGUAGES.items() if name == self.language_box.currentText())
        if code == i18n.language():
            return
        if self.busy:  # the running job reports in the old language; switch once it is done
            self.language_box.setCurrentText(i18n.LANGUAGES[i18n.language()])
            self.log(_("The language can be changed once the running job has finished."), error=True)
            return
        self._remember()  # the pages are built anew and filled from what is remembered
        i18n.set_language(code, remember=True)
        self._build()

    # --- remembered settings (see memory.py) ----------------------------------------
    def _recall(self):
        """Fill the freshly built pages with the settings last used."""
        self.restoring = True
        settings = i18n.load_settings()
        defaults = settings.get("defaults") if isinstance(settings.get("defaults"), dict) else {}
        for page in self.pages:
            page.set_values(memory.chosen(defaults, page.key + ".", {n: page.initial[n] for n in page.general}))
        if self.owner is not None:
            self._show_own(memory.video_values(settings, self.owner) or {})
        self.restoring = False
        self._refresh_pages()

    def _own_start(self):
        """What a video's own settings are before anything is entered for it."""
        start = {"folder": ""}
        for page in self.pages:
            start.update({f"{page.key}.{name}": page.initial[name] for name in page.per_video})
        return start

    def _own_values(self):
        """The video's own settings as they stand on screen."""
        values = {"folder": self.folder.text().strip()}
        for page in self.pages:
            values.update({f"{page.key}.{name}": value for name, value in page.values(page.per_video).items()})
        return values

    def _show_own(self, stored):
        """Put a video's own settings on screen; what was never entered for it starts empty."""
        was, self.restoring = self.restoring, True
        self.folder.setText(memory.chosen(stored, "", {"folder": ""})["folder"])
        for page in self.pages:
            if page.per_video:
                page.set_values(memory.chosen(stored, page.key + ".", {n: page.initial[n] for n in page.per_video}))
        self.restoring = was

    def _video_changed(self):
        """Another video was chosen: keep the settings of the one left, bring back those of the new one."""
        self._refresh_pages()
        text, path = self.video.text().strip(), self.video_path()
        if self.restoring or not text or not path.is_file():
            return
        if self.owner is not None and memory.key(path) == memory.key(self.owner):
            return
        self._remember()  # what is on screen still belongs to the video being left
        stored = memory.video_values(i18n.load_settings(), path)
        inherit, self._inherit = self._inherit, False
        previous, self.owner = self.owner, str(path)
        # A video made from the one on screen keeps what is on screen. So does the first video
        # chosen in a session when nothing is remembered for it: something may have been typed already.
        if not inherit and (stored is not None or previous is not None):
            self._show_own(stored or {})
            start = self._own_start()
            if stored and any(memory.fits(stored.get(name), value) and stored[name] != value
                              for name, value in start.items()):
                self.log(_("The settings last used for this video were brought back."))
        self._remember(touch=True)

    def continue_with(self, video):
        """Carry on with a video made from the selected one; it keeps that one's settings."""
        self._inherit = True
        self.video.setText(str(video))
        self._inherit = False

    def remember_soon(self):
        """Something changed: write the settings shortly, once, however fast the changes come."""
        if not self.restoring:
            self._pending.start(REMEMBER_AFTER)

    def _remember(self, touch=False):
        self._pending.stop()
        settings = i18n.load_settings()
        before = json.dumps(settings, sort_keys=True)
        defaults = settings.get("defaults") if isinstance(settings.get("defaults"), dict) else {}
        for page in self.pages:
            defaults.update({f"{page.key}.{name}": value for name, value in page.values(page.general).items()})
        settings["defaults"] = defaults
        settings["last_page"] = self.pages[self.shown].key
        if self.owner is not None:
            memory.store_video(settings, self.owner, self._own_values(), touch=touch)
            settings["last_video"] = self.owner
        if json.dumps(settings, sort_keys=True) != before:
            try:
                i18n.save_settings(settings)
            except OSError:
                pass  # remembering is a convenience; the work itself must not stop for it

    def closeEvent(self, event):
        self._remember()
        super().closeEvent(event)

    def show_page(self, index):
        if index < 0:
            return
        self.shown = index
        self.stack.setCurrentIndex(index)
        if self.menu.currentRow() != index:
            self.menu.setCurrentRow(index)
        self.remember_soon()

    def video_path(self):
        return Path(self.video.text().strip().strip('"'))

    def transcript(self):
        """The saved transcript of the selected video, or None."""
        video = self.video_path()
        if not self.video.text().strip() or not video.is_file():
            return None
        folder = self.folder.text().strip().strip('"')
        return transcript.load(video, folder if folder and Path(folder).is_dir() else None)

    def output_folder(self):
        """The folder of the video is used when no output folder is given."""
        given = self.folder.text().strip().strip('"')
        folder = Path(given) if given else self.video_path().parent
        if not folder.is_dir():
            raise DavarError(_("output folder not found: {path}").format(path=folder))
        return folder

    def _choose_video(self):
        start = self.video_path().parent if self.video.text().strip() else None
        path, _chosen = QFileDialog.getOpenFileName(self, _("Choose a video"),
                                                    str(start) if start and start.is_dir() else "", media_types())
        if path:
            self.video.setText(os.path.normpath(path))

    def _choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, _("Choose the output folder"))
        if path:
            self.folder.setText(os.path.normpath(path))

    def _refresh_pages(self):
        for page in self.pages:
            page.refresh_state()

    def log(self, text, error=False):
        """Add a time-stamped entry to the log."""
        clock = f'<span style="color:{MUTED}">{time.strftime("%H:%M:%S")}</span>&nbsp;&nbsp;'
        body = html.escape(text.strip()).replace("\n", "<br>" + "&nbsp;" * 10)
        if error:
            body = f'<span style="color:{ACCENT}">{body}</span>'
        self.log_box.append(clock + body)
        self.log_box.verticalScrollBar().setValue(self.log_box.verticalScrollBar().maximum())

    def log_text(self):
        return self.log_box.toPlainText()

    # --- background work -----------------------------------------------------------
    def start_job(self, page, settings):
        """Run a page's work in the background; its news comes back through self.job's signals."""
        self.busy = True
        self.job_page = page
        self.last_output = None
        self.folder_button.setEnabled(False)
        self.bar.setValue(0)
        self._refresh_pages()
        self.log(_("{workflow} started.").format(workflow=_(page.name)))

        def work():
            try:
                result = page.run(settings, lambda pct, msg: self.job.progress.emit(float(pct), str(msg)))
                self.job.done.emit(page, result)
            except DavarError as e:
                self.job.failed.emit(str(e))
            except Exception as e:  # show unexpected errors in the log as well
                self.job.failed.emit(_("Unexpected error: {kind}: {message}").format(
                    kind=type(e).__name__, message=e))
        threading.Thread(target=work, daemon=True).start()

    def _progress(self, pct, message):
        self.bar.setValue(round(pct))
        self.overall.setText(message + "…")

    def _done(self, page, result):
        self.busy = False
        try:
            result = page.finish(result)
        except DavarError as e:
            result = None
            self.log(_("Failed: {message}").format(message=e), error=True)
        if result is None:
            self.bar.setValue(0)
            self.log(_("{workflow}: nothing was written.").format(workflow=_(page.name)))
            self.overall.setText(_("Ready"))
        else:
            self.last_output = result["output"]
            self.log(page.result_text(result))
            self.overall.setText(_("Finished"))
            self.folder_button.setEnabled(True)
        self._refresh_pages()

    def _failed(self, message):
        self.busy = False
        self.bar.setValue(0)
        self.log(_("Failed: {message}").format(message=message), error=True)
        self.overall.setText(_("Ready"))
        self._refresh_pages()

    def _open_folder(self):
        if not self.last_output:
            return
        output = os.path.normpath(str(self.last_output))
        if sys.platform == "win32":  # show the output file selected in Explorer
            subprocess.Popen(["explorer", "/select,", output])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(output).parent)))


def main():
    application = QApplication(sys.argv)
    window = App(sys.argv)
    window.show()
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
