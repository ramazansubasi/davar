"""davar interface on Qt (PySide6) - pick a workflow on the left, a video at the top, and start.

Every page and window of the Tk interface (davar_gui.pyw) is here too; Davar.bat still opens the
Tk one until the Qt one has been used for a while. Started with:  pythonw davar_qt.py [video]

What needs no window is shared with the Tk interface in gui_logic.py: each page derives from
its workflow there (AudioWork ...), which holds the name, the settings remembered, the work
and its report, and the remembering of settings is gui_logic.Remembering. A page here adds its
widgets (build), what stops it from starting (missing), the settings it hands to the work
(read_settings) and what happens once it is done (finish). Make each remembered setting with
`self.setting(name, widget)` (see qt_settings.py); settings are remembered in the same file and
under the same keys as in the Tk interface.

Nothing here makes a QApplication on import, so the tests can load the module without a screen.
"""

import html
import io
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from PySide6.QtCore import QLocale, QObject, QSize, Qt, QTimer, QUrl, Signal  # noqa: E402
from PySide6.QtGui import QDesktopServices, QFont, QPixmap  # noqa: E402
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFrame,  # noqa: E402
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
                               QSlider, QSpinBox, QStackedWidget, QTextEdit, QVBoxLayout, QWidget)

import ai  # noqa: E402
import chain  # noqa: E402
import clips  # noqa: E402
import content  # noqa: E402
import dictionary  # noqa: E402
import gui_logic  # noqa: E402
import i18n  # noqa: E402
import logo as corner_logo  # noqa: E402
import multicam  # noqa: E402
import publish  # noqa: E402
import rhythm  # noqa: E402
import roughcut  # noqa: E402
import titles  # noqa: E402
import topics  # noqa: E402
import transcript  # noqa: E402
import visuals  # noqa: E402
from common import VERSION, DavarError, format_time, parse_ranges, parse_time, video_info  # noqa: E402
from gui_logic import SPEECH_LANGUAGES, WINDOW  # noqa: E402
from i18n import _  # noqa: E402
from qt_settings import Held, bind, bind_choice  # noqa: E402
from qt_theme import ACCENT, AMBER, CUT, GREEN, MONO, MUTED, TEXT, MenuDelegate  # noqa: E402
import qt_theme  # noqa: E402
from qt_windows import Player, ReviewWindow, TranscriptWindow  # noqa: E402

REMEMBER_AFTER = 600  # ms: settings are written once the changes stop for this long
LOG_HEIGHT = 104  # px: the log at the bottom, unless a long entry makes it taller


def media_types():
    """The file types offered when choosing a video: [(name, "*.mp4 ..."), ...]."""
    return gui_logic.media_types()


def file_filter(types):
    """[(name, "*.mp4 ..."), ...] as a Qt file dialog filter."""
    return ";;".join(f"{name} ({patterns})" for name, patterns in types)


def clear(layout):
    """Take everything out of a layout, rows within it too."""
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            item.widget().deleteLater()
        elif item.layout() is not None:
            clear(item.layout())


def label(text, name=None, wrap=False):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    if wrap:
        widget.setWordWrap(True)
    return widget


def explain(text, wrap=True):
    """An explanation: shown under its setting, or kept out of sight (in a tooltip) while the
    explanations are switched off; see App.show_hints."""
    widget = label(text, "cardMuted", wrap=wrap)
    widget.setProperty("hint", True)
    return widget


def info(text):
    """The small (i) that stands in for a hidden explanation; pointing at it shows the text."""
    widget = QLabel()
    widget.setPixmap(qt_theme.icon_pixmap("information-circle", qt_theme.SUBTLE, 16))
    widget.setToolTip(text)
    widget.setProperty("info", True)
    widget.setCursor(Qt.WhatsThisCursor)
    return widget


def tell(widget, text):
    """Point at `widget` to read the explanation `text`, for when the explanations are hidden."""
    widget.setToolTip(text)
    return widget


def frame(name, vertical=True, margins=(0, 0, 0, 0), spacing=6):
    holder = QFrame()
    holder.setObjectName(name)
    layout = QVBoxLayout(holder) if vertical else QHBoxLayout(holder)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return holder, layout


class Page(gui_logic.Work, QFrame):
    """One workflow's page. The video, output folder, progress bar and log are shared
    (they sit at the top and bottom of the window); a page holds only its own settings.
    A page class names its workflow first: class AudioPage(gui_logic.AudioWork, Page)."""

    def __init__(self, app, number):
        super().__init__()
        self.setObjectName("page")
        self.app = app
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 6, 0, 0)
        outer.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(10)
        left = QVBoxLayout()
        left.setSpacing(2)
        left.addWidget(label(_("WORKFLOW") + (f"  ·  {number:02d}" if number else ""), "tag"))
        title = QHBoxLayout()
        title.setSpacing(8)
        title.addWidget(label(_(self.name), "title"))
        title.addWidget(info(_(self.description)), 0, Qt.AlignVCenter)
        title.addStretch(1)
        left.addLayout(title)
        top.addLayout(left)
        top.addStretch(1)
        self.status = label("", "status", wrap=True)
        self.status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        if self.ready:  # the button sits at the top so it stays visible however long the settings grow
            if self.general:
                defaults = QPushButton(" " + _("Back to defaults"))  # a space after the icon
                defaults.setObjectName("ghost")
                defaults.setIcon(qt_theme.icon("arrow-reload-horizontal", MUTED, 16))
                defaults.setCursor(Qt.PointingHandCursor)
                defaults.clicked.connect(self.back_to_defaults)
                top.addWidget(defaults, 0, Qt.AlignVCenter)
            self.start_button = QPushButton(" " + _("Start"))
            self.start_button.setObjectName("main")
            self.start_button.setIcon(qt_theme.icon("play", "#FFFFFF", 16))
            self.start_button.setCursor(Qt.PointingHandCursor)
            self.start_button.clicked.connect(self._start)
            top.addWidget(self.start_button, 0, Qt.AlignVCenter)
        outer.addLayout(top)
        outer.addWidget(self.status)  # why Start cannot be pressed; empty when it can
        description = label(_(self.description), "muted", wrap=True)
        description.setProperty("hint", True)
        outer.addWidget(description)
        outer.addSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(0, 0, 10, 4)
        self.body.setSpacing(12)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        self._toggles = []  # (contents, tick) of each card that greys out
        self.build(self.body)
        self.body.addStretch(1)
        for inside, box in self._toggles:  # what was added to a card after it was made greys out too
            self._grey(inside, box.get())
        self._lend_hints()
        self.take_initial()  # what a fresh page shows
        self.built = True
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

    def finish(self, result):
        """Called in the main window when the work is done; may ask the user something and
        change the result. Returning None means the work was cancelled."""
        return result

    def all_built(self):
        """Called once every page is built and filled, for what a page reads from the others."""

    # --- settings ----------------------------------------------------------------
    def setting(self, name, widget):
        """Keep `widget`'s value as the setting `name`; Start is checked again whenever it changes."""
        bound = bind(widget)
        bound.on_change(self.refresh_state)
        setattr(self, name, bound)
        return widget

    # --- shared pieces ---------------------------------------------------------
    def card(self, body, title, description="", toggle=None):
        """A card with a title, added to `body`; returns the layout for its contents. With
        `toggle` (the name of a setting) the title is a tick box and the contents are greyed
        out while it is unticked."""
        card, layout = frame("card", margins=(20, 16, 20, 18), spacing=8)
        top = QHBoxLayout()
        top.setSpacing(8)
        if toggle:
            heading = self.setting(toggle, QCheckBox(title))
            heading.setObjectName("cardTitle")
        else:
            heading = label(title, "cardTitle")
        top.addWidget(heading)
        if description:
            top.addWidget(info(description))
        top.addStretch(1)
        layout.addLayout(top)
        inside = QWidget()
        inside_layout = QVBoxLayout(inside)
        inside_layout.setContentsMargins(25 if toggle else 0, 0, 0, 0)
        inside_layout.setSpacing(10)
        if description:
            inside_layout.addWidget(explain(description))
        contents = QVBoxLayout()
        contents.setSpacing(10)
        inside_layout.addLayout(contents)
        layout.addWidget(inside)
        if toggle:
            box = getattr(self, toggle)
            box.on_change(lambda: (self._grey(inside, box.get()), self.refresh_state()))
            self._toggles.append((inside, box))
        body.addWidget(card)
        return contents

    def _lend_hints(self):
        """Give each explanation that stands in a row to the other things in that row as their
        tooltip, so it can still be read while the explanations are hidden."""
        for row in self.findChildren(QHBoxLayout):
            items = [row.itemAt(i).widget() for i in range(row.count())]
            hints = [w for w in items if w is not None and w.property("hint")]
            if not hints:
                continue
            if row.itemAt(row.count() - 1).spacerItem() is None:
                row.addStretch(0)  # takes the room of a hidden explanation, so the row does not spread
            text = "\n".join(w.text() for w in hints)
            for widget in items:
                if widget is not None and not widget.property("hint") and not widget.toolTip():
                    widget.setToolTip(text)

    def show_hints(self, shown):
        """Show the explanations under the settings, or leave only their (i) and tooltips."""
        for widget in self.findChildren(QWidget):
            if widget.property("hint"):
                widget.setVisible(shown)
            elif widget.property("info"):
                widget.setVisible(not shown)

    @staticmethod
    def _grey(inside, on):
        for child in inside.findChildren(QWidget):
            if not isinstance(child, QLabel) or child.objectName() != "cardMuted" or child.property("info"):
                child.setEnabled(on)

    def check_row(self, layout, name, text, hint, checked):
        """A tick box with a hint beside it, kept as the setting `name`."""
        row = QHBoxLayout()
        box = self.setting(name, QCheckBox(text))
        box.setChecked(checked)
        row.addWidget(tell(box, hint))
        row.addSpacing(14)
        row.addWidget(explain(hint), 1)
        row.addStretch(0)
        layout.addLayout(row)
        return box

    def labelled(self, layout, text, widget, hint="", stretch=False):
        """A row: a label, a widget and a hint. With `stretch` the widget takes the width left."""
        row = QHBoxLayout()
        name = label(text)
        name.setMinimumWidth(110)
        row.addWidget(tell(name, hint) if hint else name)
        row.addSpacing(12)
        row.addWidget(widget, 1 if stretch else 0)
        if hint:
            row.addSpacing(12)
            row.addWidget(explain(hint), 0 if stretch else 1)
        if not stretch:
            row.addStretch(0 if hint else 1)
        layout.addLayout(row)
        return widget

    def seconds_row(self, layout, text, name, low, high, hint, value, step=0.05, decimals=2):
        """A row for a number of seconds, kept as the setting `name`."""
        row = QHBoxLayout()
        name_label = label(text)
        name_label.setMinimumWidth(170)
        row.addWidget(tell(name_label, hint))
        row.addWidget(self.number(name, low, high, step, decimals, value))
        row.addWidget(label(_("s")))
        row.addSpacing(14)
        row.addWidget(explain(hint), 1)
        row.addStretch(0)
        layout.addLayout(row)

    def line(self, name, width=None, value=""):
        """A one-line text box, kept as the setting `name`."""
        box = QLineEdit(value)
        if width:
            box.setFixedWidth(width)
        return self.setting(name, box)

    def number(self, name, low, high, step, decimals, value):
        """A number box, kept as the setting `name`."""
        box = QDoubleSpinBox()
        box.setRange(low, high)
        box.setSingleStep(step)
        box.setDecimals(decimals)
        box.setValue(value)
        box.setMinimumWidth(80)
        return self.setting(name, box)

    def text_area(self, name, lines, mono=False):
        """A text box of several lines, kept as the setting `name` when one is given."""
        box = QPlainTextEdit()
        box.setFont(QFont("Consolas", 9) if mono else QFont("Segoe UI", 11))
        box.setLineWrapMode(QPlainTextEdit.WidgetWidth if mono else QPlainTextEdit.NoWrap)
        box.setFixedHeight(int(box.fontMetrics().lineSpacing() * lines + 18))
        return self.setting(name, box) if name else box

    def choice(self, name, choices, value):
        """A fixed list shown by its labels, kept as the setting `name` by meaning: [(meaning, label), ...]."""
        box = QComboBox()
        box.setMinimumWidth(160)
        bound = bind_choice(box, choices, value)
        bound.on_change(self.refresh_state)
        setattr(self, name, bound)
        return box

    @staticmethod
    def button(text, command):
        button = QPushButton(text)
        button.clicked.connect(lambda _checked=False: command())
        return button

    @staticmethod
    def left(layout, widget):
        """Put a widget on the left of a row of its own."""
        row = QHBoxLayout()
        row.addWidget(widget)
        row.addStretch(1)
        layout.addLayout(row)
        return widget

    def refresh_state(self):
        if not self.ready or not getattr(self, "built", False):  # not while it is being built
            return
        if self.app.busy or self.app.running is not None:  # a job, or a full process between its steps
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


class AudioPage(gui_logic.AudioWork, Page):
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
        types = [(_("Audio and video files"), "*.wav *.mp3 *.m4a *.aac *.ogg *.flac *.mp4 *.mov *.mkv"),
                 (_("All files"), "*.*")]
        for path in self.app.ask_files(_("Choose the separate audio files"), types):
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


    def finish(self, result):
        self.app.continue_with(result["output"])  # the next steps should work on the new video
        self.clips.set([])  # they are in the new video now
        return result



class PicturePage(gui_logic.PictureWork, Page):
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


    def finish(self, result):
        self.app.continue_with(result["output"])  # the next steps should work on the new video
        return result



class TranscribePage(gui_logic.TranscribeWork, Page):
    def build(self, body):
        g = self.card(body, _("Status"))
        self.saved_status = label("", wrap=True)
        g.addWidget(self.saved_status)
        row = QHBoxLayout()
        self.edit_button = QPushButton(_("Edit the text…"))
        self.edit_button.clicked.connect(self._edit_text)
        dictionary_button = QPushButton(_("Open the dictionary"))
        dictionary_button.clicked.connect(self._open_dictionary)
        row.addWidget(self.edit_button)
        row.addWidget(dictionary_button)
        row.addSpacing(12)
        row.addWidget(explain(_("Dictionary: teach a word that is always misspelt once, then it fixes itself")), 1)
        g.addLayout(row)

        g = self.card(body, _("Transcription"),
                      _("Runs on your computer; nothing is sent to the internet. On the processor small takes "
                        "about a third of the length of the video and large-v3-turbo about as long as the video; "
                        "on an NVIDIA graphics card several times less. The model is downloaded on first use."))
        speech = QComboBox()
        speech.setEditable(True)
        speech.setMinimumWidth(110)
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
        self.edit_button.setEnabled(bool(saved) and not self.app.busy)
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
        saved = self.app.transcript()
        if saved:
            window = TranscriptWindow(self.app, saved, self.app.video_path(), self.app.player)
            window.exec()
            if window.summary:
                self.app.log(window.summary)
            self.refresh_state()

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




class RoughCutPage(gui_logic.RoughCutWork, Page):
    def build(self, body):
        g = self.card(body, _("Trim the start, the end and takes in between"),
                      _("Drops what was recorded before the programme starts and after it ends, and any "
                        "range in the middle such as a repeated take. Leave a box empty to trim nothing there."))
        row = QHBoxLayout()
        row.addWidget(label(_("Programme starts at")))
        row.addWidget(self.line("keep_from", width=90))
        row.addSpacing(20)
        row.addWidget(label(_("Programme ends at")))
        row.addWidget(self.line("keep_to", width=90))
        row.addSpacing(14)
        row.addWidget(explain(_("minute:second, e.g. 13:06")))
        row.addStretch(1)
        g.addLayout(row)
        self.labelled(g, _("Also remove"), self.line("remove"), stretch=True)
        row = QHBoxLayout()
        self.excerpt_button = self.button(_("Show the start and end of the transcript"), self._show_excerpt)
        row.addWidget(self.excerpt_button)
        row.addSpacing(12)
        row.addWidget(explain(_("ranges as start-end, separated by commas: 50:46-51:03, 12:00-12:30")), 1)
        g.addLayout(row)

        g = self.card(body, _("Cut silences"), _("Removes the gaps where nobody speaks."), toggle="silence")
        self.silence.set(True)
        self.seconds_row(g, _("Shortest silence"), "min_silence", 0.2, 2.0, _("Shorter gaps are left alone"), 0.5)
        self.seconds_row(g, _("Padding before a word"), "pad_before", 0.0, 0.5,
                         _("Raise it if word starts are clipped"), 0.10)
        self.seconds_row(g, _("Padding after a word"), "pad_after", 0.0, 0.5,
                         _("Raise it if word ends are clipped"), 0.15)
        row = QHBoxLayout()
        self.rhythm_button = self.button(_("Take the rhythm of finished episodes…"), self._measure_rhythm)
        row.addWidget(self.rhythm_button)
        row.addSpacing(12)
        row.addWidget(explain(_("measures their pauses and sets the three boxes above")), 1)
        g.addLayout(row)

        g = self.card(body, _("Find “uh / um” hesitations"), _("Finds drawn-out thinking sounds from the audio itself."),
                      toggle="hesitations")
        self.hesitations.set(True)
        self.seconds_row(g, _("Shortest hesitation"), "min_hesitation", 0.2, 1.0,
                         _("Lower it to catch more; wrong candidates increase"), 0.30)

        self.card(body, _("Find coughs and other non-speech sounds"),
                  _("Coughs, throat clearing, loud breaths and clicks standing between silences. With a "
                    "transcript, a sound no word was written for is taken as non-speech; without one only "
                    "the noisy ones can be told apart."), toggle="noises")
        self.noises.set(True)
        self.card(body, _("Find throat clearing with the sound model"),
                  _("Also the throat clearing that runs into speech, which the rule above misses. A sound "
                    "model picks about 25 likely places an hour; they arrive unticked as “throat clearing? "
                    "(listen)”, and Show → Non-speech sounds lists them. The model (16 MB) is downloaded "
                    "once, on first use. It was trained on one programme; it may miss some or pick others."),
                  toggle="throat")
        self.card(body, _("Find repeated words and talk about the recording"),
                  _("From the transcript: a word or a few said twice in a row, a sentence begun again after "
                    "a pause, and what is said to the crew (“baştan alıyorum”, “bunu keseriz”). They arrive "
                    "unticked as “repeated words? (listen)” and “talk about the recording? (listen)”, and "
                    "Show → Repeats and retakes lists them. Speech also repeats on purpose; only you can tell."),
                  toggle="retakes")
        self.retakes.set(True)

        g = self.card(body, _("Filler words"),
                      _("The speaker's verbal habits. Separate with commas: you know, like, I mean"))
        g.addWidget(self.line("fillers"))
        self.transcript_status = label("", "cardMuted", wrap=True)
        g.addWidget(self.transcript_status)

        g = self.card(body, _("Move closer to the speaker (hides jump cuts)"),
                      _("As with a second camera: during a long answer the picture moves closer to the speaker, "
                        "in quick exchanges it stays on everyone. Inside a long answer the framing changes now "
                        "and then, at the cut that jumps most; other cuts keep their framing. Who speaks is "
                        "found from the transcript; who sits where is taken from the Titles page."), toggle="punch")
        self.labelled(g, _("Closer framing"), self.number("closeup", 105, 140, 1, 0, round(roughcut.CLOSE_UP * 100)),
                      _("percent of the picture; above 130 the picture grows soft"))
        self.labelled(g, _("Change inside a long answer every"),
                      self.number("every", 15, 120, 5, 0, roughcut.CHANGE_EVERY), _("seconds"))
        self.seating = label("", "cardMuted", wrap=True)
        g.addWidget(self.seating)
        self.punch.set(False)

        g = self.card(body, _("Applying"))
        for name, text, hint, on in (
                ("ask", _("Show me the candidates before cutting"),
                 _("Hesitations and filler words arrive in a list; you can listen and change "
                   "their ticks. When off, only the confident ones are cut."), True),
                ("review_file", _("Also write a review timeline"),
                 _("A second timeline showing the cut candidates with one second before and "
                   "after each, for checking inside Resolve."), False),
                ("mark_joins", _("Mark the joins to listen to"),
                 _("A marker on the timeline wherever a cut goes through a word of the transcript "
                   "with sound at the join, where a word may be clipped. The log lists them too."), True)):
            g.addWidget(self.setting(name, QCheckBox(text)))
            getattr(self, name).set(on)
            hint_label = explain(hint)
            hint_label.setContentsMargins(26, 0, 0, 0)
            g.addWidget(hint_label)

    def _measure_rhythm(self):
        """Measure the pauses of finished episodes chosen by the user and set the silence boxes."""
        paths = self.app.ask_files(_("Choose finished episodes"), media_types())
        if not paths:
            return
        self.rhythm_button.setEnabled(False)
        self.app.log(_("Measuring the rhythm of {n} episodes…").format(n=len(paths)))

        def done(outcome):
            self.rhythm_button.setEnabled(True)
            if "error" in outcome:
                self.app.log(_("Failed: {message}").format(message=outcome["error"]), error=True)
                return
            r = outcome["result"]
            self.silence.set(True)
            self.min_silence.set(r["min_silence"])
            self.pad_before.set(r["pad_before"])
            self.pad_after.set(r["pad_after"])
            self.app.log(rhythm.report(r), tall=True)
        self.app.in_background(lambda: rhythm.measure(paths), done)

    def _trimming(self):
        return any(getattr(self, name).get().strip() for name in ("keep_from", "keep_to", "remove"))

    def _show_excerpt(self):
        """Write the first and last lines of the transcript to the log, to help choose trim times."""
        saved = self.app.transcript()
        if not saved:
            return
        rows = transcript.lines(saved["words"], language=saved.get("language", "tr"))
        head, tail = rows[:10], rows[-22:] if len(rows) > 32 else rows[10:]

        def show(part):
            return "\n".join(f"{format_time(b):>9}  {text}" for b, _e, text in part)
        self.app.log(_("Start of the transcript:") + "\n" + show(head) + "\n\n"
                     + _("End of the transcript:") + "\n" + show(tail), tall=True)

    def _filler_list(self):
        return [f.strip() for f in self.fillers.get().split(",") if f.strip()]

    def missing(self):
        saved = self.app.transcript()
        self.transcript_status.setText(
            _("Transcript found: hesitations will be checked against it and filler words can be searched.")
            if saved else _("No transcript for this video: hesitations are found from the audio only and "
                            "filler words cannot be searched."))
        self.excerpt_button.setEnabled(bool(saved))
        self.seating.setText(self._seating_text())
        if self._filler_list() and not saved:
            return _("Run Transcribe first to use filler words")
        if self.punch.get() and not saved:
            return _("Run Transcribe first to move closer to the speaker")
        if not (self.silence.get() or self.hesitations.get() or self.noises.get()
                or self._filler_list() or self._trimming()):
            return _("Tick at least one thing to cut")
        return ""

    def _seated(self):
        """The speakers written on the Titles page, in the order they first speak: (name, place)."""
        try:
            people = titles.parse_people(self.app.page(TitlesPage)._rows())
        except DavarError:
            people = []
        return [(person["name"], person["position"]) for person in people]

    def _seating_text(self):
        seated = self._seated()
        if not seated:
            return _("No speakers are written on the Titles page: two are assumed, and the closer framing "
                     "stays in the middle. Write them there as Name | Title | left to move toward the speaker.")
        names = {"left": _("left"), "right": _("right")}
        return _("Speakers from the Titles page: {list}").format(list=", ".join(
            f"{name or _('no name on screen')} ({names.get(place, _('middle'))})" for name, place in seated))

    def read_settings(self):
        video = self.app.video_path()
        saved = self.app.transcript()
        seated = self._seated()
        return dict(
            output=self.app.output_folder() / (video.stem + "_cut.fcpxml"),
            review=self.review_file.get(), ask=self.ask.get(), mark_joins=self.mark_joins.get(),
            close_up=float(self.closeup.get()) / 100 if self.punch.get() else None,
            places=[place for _name, place in seated], speakers=len(seated) or 2,
            every=float(self.every.get()),
            analysis=dict(
                video=video, silence=self.silence.get(), hesitations=self.hesitations.get(),
                noises=self.noises.get(), throat=self.throat.get(), retakes=self.retakes.get() and bool(saved),
                min_silence=float(self.min_silence.get()), pad_before=float(self.pad_before.get()),
                pad_after=float(self.pad_after.get()), min_hesitation=float(self.min_hesitation.get()),
                words=saved["words"] if saved else None, filler_words=self._filler_list(),
                language=saved.get("language", "tr") if saved else "tr",
                keep_from=parse_time(self.keep_from.get()) if self.keep_from.get().strip() else None,
                keep_to=parse_time(self.keep_to.get()) if self.keep_to.get().strip() else None,
                remove=parse_ranges(self.remove.get())),
        )

    def review(self, state):
        """Show the list of candidates; True when Apply was pressed. The tests answer it themselves."""
        window = ReviewWindow(self.app, state, self.app.player)
        window.exec()
        return window.approved

    def finish(self, result):
        state, settings = result["state"], result["settings"]
        if settings["ask"] and state["candidates"]:
            if not self.review(state):
                return None
        return roughcut.apply(state, output=settings["output"], review=settings["review"],
                              close_up=settings["close_up"], places=settings["places"],
                              speakers=settings["speakers"], every=settings["every"],
                              mark_joins=settings["mark_joins"])


class TitlesPage(gui_logic.TitlesWork, Page):
    def build(self, body):
        g = self.card(body, _("Speakers"),
                      _("One person per line: Name | Title. The title is optional. "
                        "A separate file is written for each person. To put one name elsewhere than "
                        "the others, add its place on the screen, as the viewer sees it (left, centre, "
                        "right): Name | Title | right"), toggle="names_on")
        self.names_on.set(True)
        self.people = self.text_area("speakers", 4)
        g.addWidget(self.people)

        g = self.card(body, _("Place them on the timeline"),
                      _("Write the speakers in the order they first speak. Davar listens for who speaks when "
                        "and puts each name on the track above the video, a few seconds after that person "
                        "first speaks. It needs the transcript. To choose the moment yourself, add the time "
                        "in the video to the line: Name | Title | 0:41. Someone whose name should not appear, "
                        "such as the one asking the questions, is a line with only a dash (-), in their place "
                        "in the order"), toggle="timeline")
        self.timeline.set(True)
        self.timeline_note = label("", wrap=True)
        g.addWidget(self.timeline_note)

        g = self.card(body, _("Look"))
        row = QHBoxLayout()
        row.addWidget(label(_("Time on screen")))
        row.addWidget(self.number("duration", 2, 30, 0.5, 1, 6.0))
        row.addWidget(label(_("s")))
        row.addSpacing(14)
        row.addWidget(explain(_("Opens in half a second, fades out at the end")), 1)
        row.addStretch(0)
        g.addLayout(row)
        self.labelled(g, _("Place"), self.choice("spot", (("left", _("Bottom left")), ("centre", _("Bottom centre")),
                                                          ("right", _("Bottom right"))), "left"),
                      _("For the names whose line gives no place of its own"))
        self.size_note = label("", "cardMuted")
        g.addWidget(self.size_note)

        g = self.card(body, _("Topic titles"),
                      _("A title for the question or the subject, at the bottom of the picture with the logo "
                        "on the right. One per line: time | headline. The time is on the Rough Cut timeline; "
                        "each title opens a few seconds later, and waits if a name is on screen. A line of "
                        "its own under the headline can be added: time | headline | line."), toggle="topics_on")
        self.topic_box = self.text_area("topic_rows", 6)
        g.addWidget(self.topic_box)
        self.chapters_button = self.button(_("Take the chapters of Content Analysis"), self._take_chapters)
        self.left(g, self.chapters_button)
        self.labelled(g, _("Tab"), self.line("tag"),
                      _("the name of the programme; empty: the one written on Content Analysis"), stretch=True)
        self.labelled(g, _("Line under it"), self.line("topic_line"),
                      _("e.g. GUEST: NAME · TITLE; the same on every title"), stretch=True)
        self.labelled(g, _("Time on screen"), self.number("topic_duration", 3, 30, 0.5, 1, topics.DURATION))
        self.topic_note = label("", "cardMuted", wrap=True)
        g.addWidget(self.topic_note)
        self.topics_on.set(False)

        g = self.card(body, _("Logo and colour"),
                      _("The channel's logo and colour. The logo is shown on the topic titles and the thumbnail, and "
                        "if you like in a corner of the picture from the start to the end."))
        row = QHBoxLayout()
        row.addWidget(label(_("Logo file")))
        row.addSpacing(12)
        row.addWidget(self.line("logo"), 1)
        row.addWidget(self.button(_("Choose"), self._choose_logo))
        g.addLayout(row)
        g.addWidget(self.setting("logo_on", QCheckBox(_("Put it in a corner of the picture, from the start to the end"))))
        self.labelled(g, _("Corner"), self.choice("corner", (("top right", _("Top right")), ("top left", _("Top left")),
                                                             ("bottom right", _("Bottom right")),
                                                             ("bottom left", _("Bottom left"))), "top right"))
        self.labelled(g, _("Width"), self.number("logo_size", 3, 40, 1, 0, corner_logo.SIZE),
                      _("percent of the picture's width"))
        self.labelled(g, _("Colour"), self.line("colour", width=100, value="#E30613"),
                      _("of the name and topic titles, the clips' kicker and cover, and the thumbnail's "
                        "band; example #E30613"))

    def _topic_lines(self):
        return [x for x in self.topic_box.toPlainText().splitlines() if x.strip()]

    def _content_file(self, video):
        try:
            return self.app.output_folder() / (video.stem + "_content.json")
        except DavarError:
            return None

    def _take_chapters(self):
        """Fill the box with the on-screen titles Content Analysis wrote for the chapters."""
        video = self._video()
        path = self._content_file(video) if video else None
        try:
            saved = json.loads(path.read_text(encoding="utf-8")) if path and path.is_file() else {}
        except ValueError:
            saved = {}
        found = saved.get("topics") or [chapter for chapter in saved.get("chapters", [])[1:]]
        if not found:
            self.app.log(_("No chapters yet: write the texts on the Content Analysis page first."), error=True)
            return
        self.topic_rows.set("\n".join(f"{content.clock(at)} | {topics.upper(title)}" for at, title in found))
        self.topics_on.set(True)
        self.refresh_state()

    def _choose_logo(self):
        path = self.app.ask_file(_("Choose the logo"), [(_("Pictures"), "*.png *.jpg *.jpeg *.webp"),
                                                        (_("All files"), "*.*")])
        if path:
            self.logo.set(os.path.normpath(path))

    def _programme(self):
        return self.app.page(ContentAnalysisPage).programme.get().strip()

    def _rows(self):
        return [x for x in self.people.toPlainText().splitlines() if x.strip()]

    def _video(self):
        video = self.app.video_path()
        return video if self.app.video.text().strip() and video.is_file() else None

    def missing(self):
        video = self._video()
        self.size_note.setText(_("The size and frame rate are taken from the selected video.") if video
                               else _("No video selected: made at 1920x1080, 30 frames per second."))
        self.timeline_note.setText(self._timeline_note(video))
        path = self._content_file(video) if video else None
        self.chapters_button.setEnabled(bool(path and path.is_file()) and self.topics_on.get())
        logo = self.logo.get().strip()
        self.topic_note.setText(
            _("The logo file was not found.") if logo and not Path(logo).is_file()
            else "" if gui_logic.font_ok() else _("Montserrat is not in {folder}; a common bold font will be used.").format(
                folder=topics.BRAND / "fonts"))
        names, topic_rows = self.names_on.get() and self._rows(), self.topics_on.get() and self._topic_lines()
        if not names and not topic_rows and not self.logo_on.get():
            return _("Write at least one name or one topic")
        if (topic_rows or self.logo_on.get()) and not video:
            return _("Choose a video at the top first")
        if self.logo_on.get() and not (logo and Path(logo).is_file()):
            return _("Choose the logo file")
        if not names:
            return ""
        if not video and not self.app.folder.text().strip():
            return _("Choose an output folder to make one without a video")
        try:
            untimed = any(person["time"] is None for person in titles.parse_people(self._rows()))
        except DavarError:
            untimed = False  # a line that cannot be read is explained in the log when Start is pressed
        if self.timeline.get() and video and untimed and not self.app.transcript():
            return _("Run Transcribe first, or give each name a time")
        return ""

    def _timeline_note(self, video):
        """Say where the names will go, so that nothing is written unexpectedly."""
        if not video:
            return _("No video selected: the names are made but not placed.")
        try:
            cut = self.app.output_folder() / (video.stem + "_cut.fcpxml")
        except DavarError:
            return ""
        if cut.is_file():
            return _("They will be added to the Rough Cut timeline of this video: {name}").format(name=cut.name)
        return _("This video has no Rough Cut timeline yet, so a timeline of the whole video will be "
                 "written. Run Rough Cut first to get the names on the cut.")

    def read_settings(self):
        video = self._video()
        saved = self.app.transcript() if video else None
        names = self.names_on.get() and self._rows()
        topic_rows = self.topics_on.get() and self._topic_lines()
        if names:
            titles.parse_people(self._rows())  # a line that cannot be read stops here, with its reason
        if topic_rows:
            topics.parse_topics(topic_rows)
        logo = self.logo.get().strip()
        return dict(
            names=dict(rows=self._rows(), video=video, folder=self.app.output_folder(),
                       duration=float(self.duration.get()), colour=self.colour.get(), position=self.spot.get(),
                       timeline=self.timeline.get() and video is not None,
                       words=saved["words"] if saved else None,
                       language=saved.get("language", "tr") if saved else "tr") if names else None,
            topics=dict(rows=topic_rows, tag=self.tag.get().strip() or self._programme(),
                        line=self.topic_line.get(), video=video, folder=self.app.output_folder(),
                        duration=float(self.topic_duration.get()), colour=titles.parse_colour(self.colour.get()),
                        logo=logo if logo and Path(logo).is_file() else None) if topic_rows else None,
            corner=dict(video=video, logo=logo, corner=self.corner.get(), size=float(self.logo_size.get()),
                        folder=self.app.output_folder()) if self.logo_on.get() else None)


class SocialClipsPage(gui_logic.SocialClipsWork, Page):
    def build(self, body):
        self.candidates, self.ticks = [], []  # Content Analysis's clips, with their ticks

        g = self.card(body, _("Candidates of Content Analysis"),
                      _("The clips Content Analysis suggests, with their ranges fitted to whole sentences. "
                        "Tick the ones to make: Start then makes them one after the other, with the texts the AI "
                        "wrote and the extras below, as “Clip 1 - …”. Fill in puts one in the boxes below, "
                        "to change it and make it alone."))
        row = QHBoxLayout()
        row.addWidget(self.button(_("Take the candidates"), self._take_candidates))
        row.addSpacing(12)
        self.ticked_status = label("", "cardMuted")
        row.addWidget(self.ticked_status, 1)
        g.addLayout(row)
        holder = QWidget()
        self.candidate_rows = QVBoxLayout(holder)
        self.candidate_rows.setContentsMargins(0, 0, 0, 0)
        g.addWidget(holder)

        g = self.card(body, _("Range and framing"))
        row = QHBoxLayout()
        row.addWidget(label(_("From")))
        row.addWidget(self.line("start", width=90))
        row.addSpacing(20)
        row.addWidget(label(_("To")))
        row.addWidget(self.line("end", width=90))
        row.addSpacing(14)
        row.addWidget(explain(_("minute:second, e.g. 13:06")))
        row.addStretch(1)
        g.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(label(_("Framing")))
        row.addSpacing(12)
        row.addWidget(label(_("left"), "cardMuted"))
        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, 100)
        slider.setValue(50)
        slider.setFixedWidth(220)
        row.addWidget(self.setting("horizontal", slider))
        row.addWidget(label(_("right"), "cardMuted"))
        row.addSpacing(14)
        row.addWidget(explain(_("move it if the speaker is not in the centre")))
        row.addStretch(1)
        g.addLayout(row)
        g.addWidget(self.setting("follow", QCheckBox(_("Follow whoever speaks"))))
        hint = explain(_("For two people filmed together in one wide shot: the frame cuts to whoever is speaking. "
                       "Who speaks when is taken from the transcript, where they sit from the picture; the "
                       "slider above is used when the picture does not tell."))
        hint.setContentsMargins(24, 0, 0, 0)
        g.addWidget(hint)

        g = self.card(body, _("Texts"), _("A line left empty is not written."))
        for text, name in ((_("Kicker"), "kicker"), (_("Headline line 1"), "headline1"),
                           (_("Headline line 2"), "headline2")):
            self.labelled(g, text, self.line(name), stretch=True)

        g = self.card(body, _("Extras"))
        self.check_row(g, "subtitles", _("Add subtitles"),
                       _("Burns the speech into the video (uses the transcript when there is one). "
                         "They cannot be corrected afterwards; read them first."), True)
        self.check_row(g, "cover", _("Add an intro cover"),
                       _("Puts a 2.5 second cover showing the kicker and headline at the start."), False)
        self.check_row(g, "use_cut", _("Apply the Rough Cut's cuts"),
                       _("Leaves out the silences and hesitations it cut; the times above stay those of the video."),
                       True)

    def _ticked(self):
        return [dict(clip, n=n) for n, (clip, tick) in enumerate(zip(self.candidates, self.ticks), 1) if tick.get()]

    def _take_candidates(self):
        if not self.app.video.text().strip() or not self.app.video_path().is_file():
            self.app.log(_("Choose a video at the top first"), error=True)
            return
        video = self.app.video_path()
        try:
            found = content.clip_candidates(video, self.app.output_folder())
        except DavarError as e:
            self.app.log(_("Failed: {message}").format(message=e), error=True)
            return
        if not found:
            self.app.log(_("This video has no social clip candidates yet: run Content Analysis first."), error=True)
            return
        words = (self.app.transcript() or {}).get("words")
        for clip in found:
            clip["start"], clip["end"] = clips.fit_to_sentences(words, clip["start"], clip["end"])
        clear(self.candidate_rows)
        self.candidates, self.ticks = found, []
        for n, clip in enumerate(found, 1):
            box = QCheckBox(f"{n}. {format_time(clip['start'])} - {format_time(clip['end'])}  "
                            f"({clip['end'] - clip['start']:.0f} {_('s')})  {' '.join(clip['lines'])}")
            box.setChecked(True)
            tick = bind(box)
            tick.on_change(self.refresh_state)
            self.ticks.append(tick)
            line = QHBoxLayout()
            line.addWidget(box, 1)
            line.addWidget(self.button(_("Fill in"), lambda _checked=False, clip=clip: self._fill_in(clip)))
            self.candidate_rows.addLayout(line)
            if clip["why"]:
                why = label(clip["why"], "cardMuted", wrap=True)
                why.setContentsMargins(24, 0, 0, 0)
                self.candidate_rows.addWidget(why)
        self.app.log(_("{n} social clip candidates taken from Content Analysis; their ranges are fitted to "
                       "whole sentences.").format(n=len(found)))
        self.refresh_state()

    def _fill_in(self, clip):
        self.start.set(format_time(clip["start"]))
        self.end.set(format_time(clip["end"]))
        lines = list(clip["lines"]) + ["", ""]
        self.headline1.set(lines[0])
        self.headline2.set(lines[1])
        for tick in self.ticks:  # the boxes are made now, not the ticked candidates
            tick.set(False)

    def missing(self):
        ticked = self._ticked()
        self.ticked_status.setText(_("{n} ticked: Start makes them").format(n=len(ticked)) if ticked else "")
        if (self.follow.get() and self.app.video.text().strip() and self.app.video_path().is_file()
                and not self.app.transcript()):
            return _("Run Transcribe first")
        if ticked:
            return ""
        if not self.start.get().strip() or not self.end.get().strip():
            return _("Write the start and end time")
        if self.cover.get() and not (self.kicker.get().strip() or self.headline1.get().strip()
                                     or self.headline2.get().strip()):
            return _("Write a headline or a kicker for the intro cover")
        return ""

    def _colour(self):
        """The colour set on the Titles page, for the kicker and the cover."""
        return titles.parse_colour(self.app.page(TitlesPage).colour.get())

    def read_settings(self):
        video = self.app.video_path()
        saved = self.app.transcript() or {}
        common = dict(kicker=self.kicker.get(), colour=self._colour(), horizontal=float(self.horizontal.get()) / 100,
                      subtitles=self.subtitles.get(), cover=self.cover.get(), words=saved.get("words"),
                      follow=self.follow.get(),
                      language=saved.get("language", i18n.load_settings().get("speech_language", "tr")),
                      parts=self._cut_parts(video) if self.use_cut.get() else None,
                      cameras=self._cut_cameras(video) if self.use_cut.get() else None)
        if self._ticked():
            return dict(video=video, folder=self.app.output_folder(), candidates=self._ticked(), **common)
        return dict(video=video, output=self.app.output_folder() / (video.stem + "_vertical.mp4"),
                    start=self.start.get(), end=self.end.get(),
                    headline=[self.headline1.get(), self.headline2.get()], **common)

    def _timeline(self, video):
        return roughcut.read_timeline(self.app.output_folder() / (video.stem + "_cut.fcpxml"), video,
                                      video_info(video))

    def _cut_parts(self, video):
        """The parts of the video's Rough Cut timeline, or None when it has none."""
        known = self._timeline(video)
        return known["parts"] if known else None

    def _cut_cameras(self, video):
        """The other cameras Multicam Edit placed on the video's Rough Cut timeline that show a speaker: a
        camera showing everyone, cut down to the vertical frame, would show a small face."""
        known = self._timeline(video)
        return [o for o in known["overlays"] if roughcut.is_camera(o) and not o.get("wide")] if known else None


class MultiCamPage(gui_logic.MultiCamWork, Page):
    def build(self, body):
        self.main_role = gui_logic.Setting(multicam.WIDE)
        self.main_role.on_change(lambda _value: self._show_roles())
        # [path, role, size]: role is multicam.WIDE or the number of a speaker, as text; size is multicam.FILL
        # or how much the picture is enlarged, in percent (100: the whole picture, fitted into the frame)
        self.files = []
        self.cameras = Held(lambda: [f"{path}|{role}|{size}" for path, role, size in self.files], self._set_cameras)
        self._shapes = {}  # file -> (width, height), read once

        g = self.card(body, _("The video at the top"),
                      _("The main camera: its sound is the programme's sound, and its picture is shown whenever no "
                        "other camera is. Usually the wide shot."))
        self.main_box = QComboBox()
        self.main_box.setMinimumWidth(240)
        self.main_box.activated.connect(lambda _i: self._main_chosen())
        self.labelled(g, _("It shows"), self.main_box)

        g = self.card(body, _("The other cameras"),
                      _("Their files, filmed at the same time; a camera split into several files can be added as "
                        "several. Davar finds where each belongs by its sound, so its microphone must have been "
                        "on. Say what each shows: one speaker, or everyone. The speakers are named on the Titles "
                        "page, in the order they first speak."))
        row = QHBoxLayout()
        self.listbox = QListWidget()
        self.listbox.setObjectName("files")
        self.listbox.setFixedHeight(110)
        self.listbox.itemSelectionChanged.connect(self._selected)
        row.addWidget(self.listbox, 1)
        buttons = QVBoxLayout()
        buttons.addWidget(self.button(_("Add…"), self._browse))
        buttons.addWidget(self.button(_("Remove"), self._remove))
        buttons.addStretch(1)
        row.addLayout(buttons)
        g.addLayout(row)
        self.role_box = QComboBox()
        self.role_box.setMinimumWidth(240)
        self.role_box.activated.connect(lambda _i: self._role_chosen())
        self.labelled(g, _("The chosen camera shows"), self.role_box)
        row = QHBoxLayout()
        self.fill_box = QCheckBox(_("Fill the frame"))
        self.fill_box.setChecked(True)
        self.fill_box.clicked.connect(lambda _checked: self._fill_chosen())
        row.addWidget(self.fill_box)
        row.addSpacing(18)
        row.addWidget(label(_("Size")))
        self.size_box = QDoubleSpinBox()
        self.size_box.setRange(50, 400)
        self.size_box.setDecimals(1)
        self.size_box.setValue(100.0)
        self.size_box.editingFinished.connect(self._size_chosen)
        row.addWidget(self.size_box)
        row.addWidget(label("%"))
        row.addStretch(1)
        g.addLayout(row)
        g.addWidget(explain(_("For the chosen camera. A picture of another shape than the video at the top (a phone's, "
                            "say) leaves bands where that video shows through. Fill the frame enlarges it until none "
                            "show, cutting off its edges. Untick it to set the size yourself: 100% shows the whole "
                            "picture. The video at the top is never changed.")))
        self.cameras_note = label("", "cardMuted", wrap=True)
        g.addWidget(self.cameras_note)

        g = self.card(body, _("Shots"),
                      _("A reply shorter than a second and a half does not cut. The first five seconds and the last "
                        "three show everyone, and so does an exchange too quick for its shots."))
        self.seconds_row(g, _("Shortest shot"), "shortest", 1.5, 6, _("a shorter one joins the one before it"),
                         multicam.SHORTEST, step=0.5, decimals=1)
        self.seconds_row(g, _("Longest on one speaker"), "longest", 8, 60, _("then everyone is shown for a moment"),
                         multicam.LONGEST, step=0.5, decimals=1)
        self.seconds_row(g, _("Everyone shown for"), "rest", 2, 8, _("when a speaker has been shown that long"),
                         multicam.BREAK, step=0.5, decimals=1)
        g.addWidget(self.setting("reactions", QCheckBox(_("Every other time, show the listener instead"))))
        self.reactions.set(True)
        hint = explain(_("for two and a half seconds, on the camera of whoever listens; with no wide shot, "
                       "every time"))
        g.addWidget(hint)

    def all_built(self):
        self._show_roles()

    # --- what a camera shows ---------------------------------------------------
    def _people(self):
        return self.app.page(ContentAnalysisPage)._people()

    def _names(self):
        """The speakers' names, in the order they first speak, when they can be told that way: names are
        matched to voices by that order, so with fewer than two names (an interviewer off camera, say,
        not written on the Titles page) the first name may be given to the wrong voice. Written there as
        a line with only a dash, that speaker counts, and has "" for a name."""
        names = [name for name, _title in self._people()]
        return names if len(names) >= 2 else []

    def _roles(self):
        """(role, label) choices: everyone, then each speaker by name."""
        names = self._names()
        choices = [(multicam.WIDE, _("Everyone (the wide shot)"))]
        for n in range(max(len(names), 2)):
            choices.append((str(n), names[n] if n < len(names) and names[n] else
                            (_("Whoever speaks first") if n == 0 else _("Whoever speaks second") if n == 1
                             else _("Speaker {n}").format(n=n + 1))))
        return choices

    def _label(self, role):
        return dict(self._roles()).get(role, role)

    def _chosen_rows(self):
        return sorted(self.listbox.row(item) for item in self.listbox.selectedItems())

    def _show_roles(self):
        chosen = self._chosen_rows()
        labels = [text for _role, text in self._roles()]
        for box in (self.main_box, self.role_box):
            box.blockSignals(True)
            box.clear()
            box.addItems(labels)
            box.blockSignals(False)
        self.main_box.setCurrentText(self._label(self.main_role.get()))
        self.listbox.blockSignals(True)
        self.listbox.clear()
        for path, role, size in self.files:
            self.listbox.addItem(f"{Path(path).name}   —   {self._label(role)}   —   {self._size_text(path, size)}")
        for i in chosen:
            if i < self.listbox.count():
                self.listbox.item(i).setSelected(True)
        self.listbox.blockSignals(False)
        self._selected()

    def _main_chosen(self):
        chosen = dict((text, role) for role, text in self._roles()).get(self.main_box.currentText(), multicam.WIDE)
        self.main_role.set(chosen)
        self.refresh_state()
        self.app.remember_soon()

    def _selected(self):
        chosen = self._chosen_rows()
        if chosen:
            self.role_box.setCurrentText(self._label(self.files[chosen[0]][1]))
        self._show_size()

    # --- how large a camera's picture is shown ---------------------------------
    def _fill_percent(self, path):
        """How large `path`'s picture must be shown to fill the frame of the video at the top, in percent;
        None when either cannot be read."""
        try:
            shapes = []
            for file in (str(self.app.video_path()), str(path)):
                if file not in self._shapes:
                    info = video_info(file)
                    self._shapes[file] = (info["width"], info["height"])
                width, height = self._shapes[file]
                shapes.append({"width": width, "height": height})
            return 100 * roughcut.fill_zoom(shapes[1], shapes[0])
        except (DavarError, OSError, KeyError, TypeError, ValueError, ZeroDivisionError):
            return None

    def _size_text(self, path, size):
        if size == multicam.FILL:
            percent = self._fill_percent(path) if self.app.video.text().strip() else None
            return (_("fills the frame ({size:.1f}%)").format(size=percent) if percent is not None
                    else _("fills the frame"))
        return _("size {size:.1f}%").format(size=float(size))

    def _show_size(self):
        """Show the size of the first chosen camera; with none chosen there is nothing to set."""
        chosen = self._chosen_rows()
        if not chosen:
            self.fill_box.setEnabled(False)
            self.size_box.setEnabled(False)
            return
        path, _role, size = self.files[chosen[0]]
        self.fill_box.setEnabled(True)
        self.fill_box.setChecked(size == multicam.FILL)
        percent = self._fill_percent(path) if size == multicam.FILL else float(size)
        self.size_box.setValue(round(percent, 1) if percent is not None else 100.0)
        self.size_box.setEnabled(size != multicam.FILL)

    def _change_sizes(self, size):
        for i in self._chosen_rows():
            self.files[i][2] = size
        self._show_roles()
        self.cameras.changed()

    def _fill_chosen(self):
        """Ticked: filled. Unticked: the size it had while filling, from where the user changes it."""
        self._change_sizes(multicam.FILL if self.fill_box.isChecked() else self._read_size())

    def _size_chosen(self):
        if not self.fill_box.isChecked() and self._chosen_rows():
            self._change_sizes(self._read_size())

    def _read_size(self):
        return round(min(max(float(self.size_box.value()), 10.0), 1000.0), 1)

    def _role_chosen(self):
        role = dict((text, role) for role, text in self._roles()).get(self.role_box.currentText())
        chosen = self._chosen_rows()
        if role is None or not chosen:
            return
        for i in chosen:
            self.files[i][1] = role
        self._show_roles()
        self.cameras.changed()

    # --- the files -------------------------------------------------------------
    def _browse(self):
        for path in self.app.ask_files(_("Choose the other cameras' files"), media_types()):
            self.add(path)

    def add(self, path, role=None):
        path = str(Path(os.path.normpath(path)))
        if any(path == known for known, _role, _size in self.files):
            return
        if role is None:  # the next speaker without a camera, else everyone
            taken = {r for _p, r, _s in self.files} | {self.main_role.get()}
            role = next((r for r, _text in self._roles()[1:] if r not in taken), multicam.WIDE)
        self.files.append([path, role, multicam.FILL])
        self._show_roles()
        self.cameras.changed()

    def _remove(self):
        for i in reversed(self._chosen_rows()):
            del self.files[i]
        self.listbox.clearSelection()
        self._show_roles()
        self.cameras.changed()

    def _set_cameras(self, lines):
        self.files = []
        for line in lines:  # "file|role|size"; earlier, "file|role"
            path, role, size = (str(line).split("|") + ["", ""])[:3]
            try:
                size = multicam.FILL if size in ("", multicam.FILL) else float(size)
            except ValueError:
                size = multicam.FILL
            if path and Path(path).is_file():
                self.files.append([path, role or multicam.WIDE, size])
        self._show_roles()

    def missing(self):
        self._show_roles()
        names = [text for role, text in self._roles()[1:]
                 if role != self.main_role.get() and role not in {r for _p, r, _s in self.files}]
        self.cameras_note.setText(_("No camera shows {names}: while they speak the picture stays on the "
                                    "video at the top.").format(names=", ".join(names))
                                  if self.files and names else "")
        if not self.app.transcript():
            return _("Run Transcribe first")
        if not self.files:
            return _("Add at least one camera file")
        for path, _role, _size in self.files:
            if not Path(path).is_file():
                return _("{file} is not found").format(file=Path(path).name)
        if all(role == self.main_role.get() for _path, role, _size in self.files):
            return _("Every camera shows the same as the video at the top")
        return ""

    def read_settings(self):
        saved = self.app.transcript()
        main = self.main_role.get()
        return dict(video=self.app.video_path(), folder=self.app.output_folder(),
                    cameras=[(Path(path), multicam.WIDE if role == multicam.WIDE else int(role),
                              multicam.FILL if size == multicam.FILL else float(size) / 100)
                             for path, role, size in self.files],
                    words=saved["words"] if saved else None, language=saved.get("language", "tr") if saved else "tr",
                    main=multicam.WIDE if main == multicam.WIDE else int(main),
                    speakers_count=max(len(self._people()), 2), shortest=float(self.shortest.get()),
                    longest=float(self.longest.get()), rest=float(self.rest.get()), reactions=self.reactions.get(),
                    names=self._names())


class ContentAnalysisPage(gui_logic.ContentAnalysisWork, Page):
    def build(self, body):
        self.program = gui_logic.Setting("claude")  # the AI program asked, a key of ai.PROGRAMS
        self.program.on_change(lambda _value: self.refresh_state())

        g = self.card(body, _("1. Prepare the prompt"),
                      _("Start writes the transcript with its times on the Rough Cut timeline and who says "
                        "what, and copies it. The speakers and their titles are taken from the Titles page. "
                        "The text goes to the AI service you paste it into."))
        for text, name, hint in ((_("Programme"), "programme", _("e.g. the name of the series")),
                                 (_("Channel"), "channel", ""),
                                 (_("Notes"), "notes", _("anything the AI should know: the date, the subject, a spelling"))):
            self.labelled(g, text, self.line(name), hint, stretch=True)
        self.prompt_status = label("", "cardMuted", wrap=True)
        g.addWidget(self.prompt_status)
        row = QHBoxLayout()
        self.direct_box = self.setting("direct", QCheckBox(_("Ask straight away:")))
        self.direct.set(True)
        row.addWidget(self.direct_box)
        self.program_box = QComboBox()
        self.program_box.setMinimumWidth(140)
        self.program_box.activated.connect(lambda _i: self.program.set(
            next((k for k, v in ai.PROGRAMS.items() if v == self.program_box.currentText()), "claude")))
        row.addWidget(self.program_box)
        row.addStretch(1)
        g.addLayout(row)
        self.direct_status = label("", "cardMuted", wrap=True)
        g.addWidget(self.direct_status)
        self.copy_button = self.button(_("Copy the prompt again"), self._copy_again)
        self.left(g, self.copy_button)

        g = self.card(body, _("2. Paste the answer"),
                      _("Copy the AI chat's whole answer, paste it here and press Write the texts. The texts are "
                        "written next to the video, ready for YouTube Studio."))
        self.answer = self.text_area(None, 7, mono=True)
        g.addWidget(self.answer)
        row = QHBoxLayout()
        row.addWidget(self.button(_("Write the texts"), self._write_texts))
        row.addWidget(self.button(_("Clear"), self.answer.clear))
        row.addStretch(1)
        g.addLayout(row)

    def _prompt_path(self):
        try:
            return self.app.output_folder() / (self.app.video_path().stem + "_prompt.txt")
        except DavarError:
            return None

    def _people(self):
        try:
            people = titles.parse_people(self.app.page(TitlesPage)._rows())
        except DavarError:
            people = []
        return [(person["name"], person["title"]) for person in people]

    def missing(self):
        video = self.app.video.text().strip() and self.app.video_path().is_file()
        prompt = self._prompt_path() if video else None
        people = self._people()
        self.prompt_status.setText(_("Speakers from the Titles page: {list}").format(
            list=", ".join(name or _("no name on screen") for name, _title in people)) if people
            else _("No speakers are written on the Titles page; the lines will not say who speaks."))
        self.copy_button.setEnabled(prompt is not None and prompt.is_file())
        found = ai.installed()
        program = self.chosen_program()
        self.direct_box.setEnabled(bool(found))
        self.program_box.blockSignals(True)
        self.program_box.clear()
        self.program_box.addItems([ai.name(key) for key in found])
        self.program_box.setCurrentText(ai.name(program) if program else "")
        self.program_box.setEnabled(len(found) > 1)
        self.program_box.blockSignals(False)
        self.direct_status.setText(
            _("Claude Code writes the texts with your Claude subscription, in a few minutes. It is sent what "
              "you would paste into a chat: the transcript and the notes. The first time, sign in to it: "
              "type claude in a terminal and then /login.") if program == "claude" else
            _("Codex writes the texts with your ChatGPT subscription, in a few minutes. It is sent what you "
              "would paste into a chat: the transcript and the notes. The first time, sign in to it: type "
              "codex login in a terminal.") if program == "codex" else
            _("Neither Claude Code nor Codex is installed on this computer, so the prompt is copied for an AI "
              "chat. They are the command-line programs of Anthropic (claude.com/product/claude-code) and "
              "OpenAI (Codex CLI)."))
        if video and not self.app.transcript():
            return _("Run Transcribe first")
        return ""

    def read_settings(self):
        saved = self.app.transcript()
        return dict(video=self.app.video_path(), folder=self.app.output_folder(),
                    words=saved["words"] if saved else None, language=saved.get("language", "tr") if saved else "tr",
                    programme=self.programme.get(), channel=self.channel.get(), notes=self.notes.get(),
                    people=self._people(), direct=self.direct.get() and self.chosen_program() is not None,
                    program=self.chosen_program())

    def chosen_program(self):
        """The AI program to ask (a key of ai.PROGRAMS), or None when none is installed. Visual Assets asks
        the same one."""
        return ai.chosen(self.program.get())

    def finish(self, result):
        if result.get("answer_text"):  # shown in box 2, where it can be changed and written again
            self.answer.setPlainText(result["answer_text"])
        if result.get("texts"):
            result["output"] = result["texts"]["output"]
        else:
            self.app.copy(result["prompt"])
        return result

    def _copy_again(self):
        path = self._prompt_path()
        if path is not None and path.is_file():
            self.app.copy(path.read_text(encoding="utf-8"))
            self.app.log(_("The prompt is copied again: {path}").format(path=path))

    def _write_texts(self):
        if not self.app.video.text().strip() or not self.app.video_path().is_file():
            self.app.log(_("Choose a video at the top first"), error=True)
            return
        saved = self.app.transcript()
        try:
            result = content.finish(self.app.video_path(), self.answer.toPlainText() + "\n", self.app.output_folder(),
                                    saved.get("language", "tr") if saved else "tr")
        except DavarError as e:
            self.app.log(_("Failed: {message}").format(message=e), error=True)
            return
        self.app.last_output = result["output"]
        self.app.folder_button.setEnabled(True)
        self.app.log(content.report_texts(result))


class VisualAssetsPage(gui_logic.VisualAssetsWork, Page):
    def build(self, body):
        g = self.card(body, _("1. Suggestions"),
                      _("The first Start asks which places, people, documents, institutions and events named in "
                        "the talk a picture could show, and when. They are listed next to the video "
                        "(<video>_visuals.txt) and a folder is made for the pictures (<video>_visuals). The "
                        "speakers, who are left out, come from the Titles page."))
        self.direct_box = self.setting("direct", QCheckBox(_("Ask straight away, as chosen on the Content Analysis page")))
        self.direct.set(True)
        g.addWidget(self.direct_box)
        self.direct_status = label("", "cardMuted", wrap=True)
        g.addWidget(self.direct_status)
        g.addWidget(self.setting("ask_again", QCheckBox(_("Ask again, though suggestions are already written"))))
        self.suggest_status = label("", "cardMuted", wrap=True)
        g.addWidget(self.suggest_status)
        row = QHBoxLayout()
        self.list_button = self.button(_("Open the list"), lambda: self._open("list"))
        self.folder_button = self.button(_("Open the pictures' folder"), lambda: self._open("pictures"))
        row.addWidget(self.list_button)
        row.addWidget(self.folder_button)
        row.addStretch(1)
        g.addLayout(row)
        g.addWidget(explain(_("Without Claude Code or Codex the prompt is copied: paste it into an AI chat, and its "
                            "whole answer here.")))
        self.answer = self.text_area(None, 4, mono=True)
        g.addWidget(self.answer)
        self.left(g, self.button(_("Read the answer"), self._read_answer))

        g = self.card(body, _("2. Pictures"),
                      _("Put a picture or a piece of footage for a suggestion in the folder, named by its number: "
                        "03.jpg, 03 town hall.png or 03.mp4. One line per picture: time | picture | subject. The "
                        "time is on the Rough Cut timeline; the picture is the number of a suggestion or the path "
                        "of a file. Start places those whose picture is there, and leaves the rest waiting. "
                        "Footage is placed as it is, from its start, without its sound."))
        self.rows_box = self.text_area("visual_rows", 8)
        g.addWidget(self.rows_box)
        self.left(g, self.button(_("Take the suggestions"), self._take_suggestions))
        self.pictures_status = label("", "cardMuted", wrap=True)
        g.addWidget(self.pictures_status)

        g = self.card(body, _("Look"),
                      _("Full screen, cut in and out; or in a white-edged box beside the speaker, fading in and "
                        "out, so that they are still seen. The picture zooms in slowly; one of another shape, such "
                        "as a document, is shown whole over a blurred copy of itself. The clips are written next to "
                        "the timeline (visual_01_….mp4, or .mov for a box)."))
        row = QHBoxLayout()
        row.addWidget(label(_("Place")))
        row.addWidget(self.choice("placement", (("full", _("Full screen")),
                                                ("beside", _("In a box, on the listener's side")),
                                                ("right", _("In a box on the right")),
                                                ("left", _("In a box on the left"))), "full"))
        row.addSpacing(24)
        row.addWidget(label(_("Time on screen")))
        row.addWidget(self.number("seconds", 3, 12, 0.5, 1, visuals.SECONDS))
        row.addWidget(label(_("s")))
        row.addStretch(1)
        g.addLayout(row)

    def _rows(self):
        return [x for x in self.rows_box.toPlainText().splitlines() if x.strip()]

    def _paths(self):
        try:
            return visuals.paths(self.app.video_path(), self.app.output_folder())
        except DavarError:
            return None

    def _open(self, what):
        where = self._paths()
        if where is not None and where[what].exists():
            self.app.open_path(where[what])

    def _take_suggestions(self):
        try:
            found = visuals.load(self.app.video_path(), self.app.output_folder())
        except DavarError as e:
            self.app.log(_("Failed: {message}").format(message=e), error=True)
            return
        if not found:
            self.app.log(_("No suggestions yet: press Start to ask for them."), error=True)
            return
        self.visual_rows.set(visuals.suggestion_rows(found))

    def missing(self):
        where = self._paths() if self.app.video_path().is_file() else None
        program = self._program()
        self.direct_box.setEnabled(bool(program))
        self.direct_status.setText(
            _("{program} lists them with your own subscription, in a few minutes. It is sent the transcript.").format(
                program=ai.name(program)) if program else
            _("Neither Claude Code nor Codex is installed on this computer, so the prompt is copied for an AI chat."))
        if where is None:
            return ""
        try:
            found = visuals.load(self.app.video_path(), self.app.output_folder())
        except DavarError:
            found = []
        self.suggest_status.setText(_("{n} suggestions are written.").format(n=len(found)) if found
                                    else _("No suggestions yet."))
        for button, path in ((self.list_button, where["list"]), (self.folder_button, where["pictures"])):
            button.setEnabled(path.exists())
        try:
            rows = visuals.parse_rows(self._rows(), where["pictures"])
        except DavarError as e:
            self.pictures_status.setText(str(e))
            return _("A line of the pictures cannot be read")
        self.pictures_status.setText(_("Pictures found: {found} of {lines}").format(
            found=sum(1 for row in rows if row["picture"] is not None), lines=len(rows)) if rows else "")
        if not found and not rows and not self.app.transcript():
            return _("Run Transcribe first")
        return ""

    def _people(self):
        return self.app.page(ContentAnalysisPage)._people()

    def _program(self):
        """The AI program chosen on the Content Analysis page, or None when none is installed."""
        return self.app.page(ContentAnalysisPage).chosen_program()

    def asks(self):
        """Whether Start asks for suggestions (else it only places the pictures)."""
        where = self._paths()
        return self.ask_again.get() or where is None or not where["json"].is_file()

    def read_settings(self):
        saved = self.app.transcript()
        return dict(video=self.app.video_path(), folder=self.app.output_folder(),
                    words=saved["words"] if saved else None, language=saved.get("language", "tr") if saved else "tr",
                    people=self._people(), ask=self.asks(), direct=self.direct.get() and self._program() is not None,
                    program=self._program(),
                    rows=self._rows(), seconds=float(self.seconds.get()), placement=self.placement.get())

    def finish(self, result):
        if "rows" in result:
            self.visual_rows.set(result["rows"])
            self.ask_again.set(False)
        if "written" in result and "suggested" not in result:
            self.app.copy(result["written"]["prompt"])
        return result

    def _read_answer(self):
        if not self.app.video.text().strip() or not self.app.video_path().is_file():
            self.app.log(_("Choose a video at the top first"), error=True)
            return
        saved = self.app.transcript()
        try:
            result = visuals.finish(self.app.video_path(), self.answer.toPlainText() + "\n",
                                    saved["words"] if saved else None, self.app.output_folder(),
                                    saved.get("language", "tr") if saved else "tr")
        except DavarError as e:
            self.app.log(_("Failed: {message}").format(message=e), error=True)
            return
        self.visual_rows.set(visuals.suggestion_rows(result["suggestions"]))
        self.app.log(visuals.report_suggestions(result))


def pixmap(picture, width=None):
    """A Pillow image as a Qt picture, `width` pixels wide when given."""
    buffer = io.BytesIO()
    if width:
        picture = picture.resize((width, round(width * picture.height / picture.width)))
    picture.convert("RGB").save(buffer, "PNG")
    shown = QPixmap()
    shown.loadFromData(buffer.getvalue())
    return shown


class PublishPage(gui_logic.PublishWork, Page):
    def build(self, body):
        self.found = None  # (video, frames) of the last look for frames
        self.known = None  # (content file, its time, what it holds)

        g = self.card(body, _("Title and thumbnail text"),
                      _("The suggestions of Content Analysis: choose one or write your own."))
        self.title_box = self.editable("title")
        self.text_box = self.editable("thumb_text")
        self.labelled(g, _("Title"), self.title_box, _("at most 100 characters"), stretch=True)
        self.labelled(g, _("Thumbnail text"), self.text_box, _("a few words"), stretch=True)

        g = self.card(body, _("Frame"),
                      _("Start looks for sharp, still frames around the moments Content Analysis chose for the "
                        "thumbnail and the starts of its chapters and clips, and draws the thumbnail on the best. "
                        "Click another frame and press Start again."))
        holder = QWidget()
        self.frames_box = QGridLayout(holder)
        self.frames_box.setContentsMargins(0, 0, 0, 0)
        self.left(g, holder)
        row = QHBoxLayout()
        row.addWidget(label(_("Time in the video")))
        row.addWidget(self.line("thumb_time", width=110))
        row.addSpacing(12)
        row.addWidget(explain(_("empty: the best frame")))
        row.addWidget(self.button(_("Look again"), self._look_again))
        row.addStretch(1)
        g.addLayout(row)

        g = self.card(body, _("Thumbnail"),
                      _("1280x720 and under 2 MB, as YouTube asks. The text stands low in the picture, below the "
                        "faces, on its calmer side; the last line is on a band of the colour of the Titles page."))
        self.check_row(g, "logo_on", _("Logo in the corner"), _("the logo chosen on the Titles page"), True)
        self.preview = QLabel()
        self.left(g, self.preview)

    def editable(self, name):
        box = QComboBox()
        box.setEditable(True)
        box.setMinimumWidth(320)
        return self.setting(name, box)

    def _saved(self):
        """What Content Analysis wrote for the selected video, or None."""
        try:
            path = publish.content_file(self.app.video_path(), self.app.output_folder())
            if not path.is_file():
                return None
            stamp = path.stat().st_mtime
            if self.known is None or self.known[:2] != (path, stamp):
                self.known = (path, stamp, publish.load(self.app.video_path(), self.app.output_folder()))
            return self.known[2]
        except (DavarError, OSError):
            return None

    def missing(self):
        video = self.app.video_path()
        if not video.is_file():
            return ""
        if self.found and self.found[0] != video:
            self._show_frames(None)
        saved = self._saved()
        if saved is None:
            return _("Run Content Analysis first")
        titles_found, texts_found = list(saved.get("titles") or []), publish.suggestions(saved)
        for box, values in ((self.title_box, titles_found), (self.text_box, texts_found)):
            if [box.itemText(i) for i in range(box.count())] != values:
                text = box.currentText()
                box.blockSignals(True)
                box.clear()
                box.addItems(values)
                box.setEditText(text)
                box.blockSignals(False)
        if not self.title.get().strip() and titles_found:
            self.title.set(titles_found[0])
        if not self.thumb_text.get().strip() and texts_found:
            self.thumb_text.set(texts_found[0])
        return ""

    def forget(self):
        """Leave the texts and the frame to be taken anew from what Content Analysis has just written."""
        for name in ("title", "thumb_text", "thumb_time"):
            getattr(self, name).set("")
        self._show_frames(None)

    def _look_again(self):
        self.thumb_time.set("")
        self._show_frames(None)
        self.app.log(_("Press Start to look for frames again."))

    def read_settings(self):
        video = self.app.video_path()
        moment = self.thumb_time.get().strip()
        page = self.app.page(TitlesPage)
        logo = page.logo.get().strip() if self.logo_on.get() else ""
        saved = self.app.transcript()
        return dict(video=video, folder=self.app.output_folder(), text=self.thumb_text.get(), title=self.title.get(),
                    moment=parse_time(moment) if moment else None,
                    frames=self.found[1] if self.found and self.found[0] == video else None,
                    colour=page.colour.get(), logo=logo if logo and Path(logo).is_file() else None,
                    language=saved.get("language", "tr") if saved else "tr")

    def finish(self, result):
        self.found = (self.app.video_path(), result["frames"])
        self.thumb_time.set(format_time(result["moment"]))
        self.title.set(result["title"])
        self.thumb_text.set(result["text"])
        self._show_frames(result["frames"])
        self.preview.setPixmap(QPixmap(str(result["thumbnail"])).scaled(
            480, 270, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
        return result

    def _show_frames(self, frames):
        """Show the frames to choose from (None: none), the chosen one framed in red."""
        clear(self.frames_box)
        if frames is None:
            self.found = None
            self.preview.clear()
            return
        chosen = self.thumb_time.get().strip()
        try:
            at = parse_time(chosen) if chosen else None
        except DavarError:
            at = None
        for n, frame in enumerate(frames):
            near = at is not None and abs(frame["time"] - at) < 0.3
            cell = QVBoxLayout()
            shown = QPushButton()
            shown.setObjectName("chosenFrame" if near else "frame")
            shown.setIcon(pixmap(frame["picture"], self.SHOWN_WIDTH))
            shown.setIconSize(QSize(self.SHOWN_WIDTH, round(self.SHOWN_WIDTH * frame["picture"].height
                                                            / frame["picture"].width)))
            shown.setCursor(Qt.PointingHandCursor)
            shown.clicked.connect(lambda _checked=False, frame=frame: self._choose(frame))
            cell.addWidget(shown)
            cell.addWidget(label(format_time(frame["time"]), "cardMuted"))
            self.frames_box.addLayout(cell, n // 3, n % 3)

    def _choose(self, frame):
        self.thumb_time.set(format_time(frame["time"]))
        if self.found:
            found = self.found
            self._show_frames(found[1])
            self.found = found


class FullProcessPage(gui_logic.FullProcessWork, Page):
    def build(self, body):
        self.marks = {}
        self.run_state = None
        self.fresh_content = False  # whether Content Analysis ran in this run
        g = self.card(body, _("Steps"),
                      _("Untick a step to leave it out. A step that cannot run (no transcript, nothing set on "
                        "its page) is skipped and the rest go on; when the audio, the picture or the "
                        "transcript fails, the rest stop, as they work on what it makes."))
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        for row, (key, hint) in enumerate(self.STEPS):
            page = next(p for p in PAGES if p.key == key)
            box = self.setting("do_" + key, QCheckBox(f"{gui_logic.page_number(page, PAGES):02d}  " + _(page.name)))
            box.setChecked(key in self.ON)
            grid.addWidget(tell(box, _(hint)), row, 0)
            grid.addWidget(explain(_(hint)), row, 1)
            self.marks[key] = label("")
            grid.addWidget(self.marks[key], row, 2, Qt.AlignRight)
        g.addLayout(grid)

        g = self.card(body, _("While it runs"),
                      _("Nothing is asked: the Rough Cut cuts only what it is sure of (the candidates it is unsure "
                        "of stay in; open the Rough Cut page later to go through them), the Titles take the "
                        "chapters Content Analysis has just written, and Social Clips makes all of its candidates. "
                        "The log keeps what each step did, and a summary comes at the end."))
        self.stop_button = self.button(_("Stop after this step"), self._stop)
        self.stop_button.setEnabled(False)
        self.left(g, self.stop_button)

    def _chosen(self):
        return [key for key, _hint in self.STEPS if getattr(self, "do_" + key).get()]

    def missing(self):
        if not self._chosen():
            return _("Tick at least one step")
        return ""

    def refresh_state(self):
        super().refresh_state()
        if hasattr(self, "stop_button"):
            self.stop_button.setEnabled(self.run_state is not None and not self.run_state.stopping)

    def _pages(self):
        return {page.key: page for page in self.app.pages}

    def _start(self):
        self.run_state = chain.Run(self._chosen())
        self.fresh_content = False
        for key in self.marks:
            self._mark(key, _("waiting") if key in self.run_state.steps else "", MUTED)
        self.app.running = self.run_state
        self.app.on_job_end = self._job_ended
        self.app.log(_("Full process started: {steps}.").format(
            steps=", ".join(_(self._pages()[key].name) for key in self.run_state.steps)))
        self._next()

    def _stop(self):
        if self.run_state is not None:
            self.run_state.stop()
            self.app.log(_("The full process stops once this step has ended."))
            self.refresh_state()

    def _mark(self, key, text, colour=TEXT):
        self.marks[key].setText(text)
        self.marks[key].setStyleSheet(f"color: {colour};")

    def _next(self):
        run = self.run_state
        key = run.next()
        if key is None:
            self._end()
            return
        page = self._pages()[key]
        self._mark(key, _("running"), ACCENT)
        try:
            reason = self._prepare(key, page)
            settings = None if reason else page.read_settings()
        except ValueError:
            note = _("a number box holds something that is not a number")
        except DavarError as e:
            note = str(e)
        else:
            note = None
        if note is not None:
            self.app.log(_("Failed: {message}").format(message=f"{_(page.name)}: {note}"), error=True)
            self._ended(key, "failed", note)
            return
        if reason:
            self._ended(key, "skipped", reason)
            return
        if key == "rough_cut":
            settings["ask"] = False  # nobody is there to go through the list
        self.app.start_job(page, settings, step=(run.position, len(run.steps)))

    def _prepare(self, key, page):
        """Make a page ready to run unattended; returns why it cannot run, or ""."""
        if page.needs_video and not (self.app.video.text().strip() and self.app.video_path().is_file()):
            return _("Choose a video at the top first")
        if key == "titles" and page.topics_on.get():
            path = page._content_file(self.app.video_path())
            if path and path.is_file() and (self.fresh_content or not page._topic_lines()):
                page._take_chapters()
        if key == "social_clips":
            for tick in page.ticks:  # only the candidates found now are made
                tick.set(False)
            if not self.app.transcript():
                return _("Run Transcribe first")
            page._take_candidates()
            if not page._ticked():
                return _("Content Analysis suggested no clips")
        if key == "multicam" and not page.files:
            return _("no other cameras are set for this video")
        if key == "visuals" and page.asks() and not (page.direct.get() and page._program() is not None):
            return _("it needs Claude Code or Codex to run unattended")
        if key == "publish" and self.fresh_content:
            page.forget()  # the texts and the frame come from what Content Analysis has just written
        return page.missing()

    def _job_ended(self, page, outcome, note=""):
        if self.run_state is None or page.key not in self.run_state.steps:
            return
        if page.key == "content" and outcome == "done":
            self.fresh_content = True
        self._ended(page.key, outcome, note)

    def _ended(self, key, outcome, note=""):
        colours = {"done": GREEN, "failed": CUT, "skipped": AMBER, "nothing": AMBER}
        words = {"done": _("done"), "nothing": _("nothing written"), "skipped": _("skipped"), "failed": _("failed")}
        self._mark(key, words[outcome], colours[outcome])
        if outcome == "skipped":
            self.app.log(_("{workflow} skipped: {reason}").format(workflow=_(self._pages()[key].name), reason=note))
        self.run_state.ended(key, outcome, note)
        QTimer.singleShot(300, self._next)

    def _end(self):
        run, self.run_state = self.run_state, None
        for key in run.left():
            self._mark(key, _("did not run"), MUTED)
        self.app.running = None
        self.app.on_job_end = None
        self.app.log(run.report({key: _(page.name) for key, page in self._pages().items()}), tall=True)
        self.app.overall.setText(_("Finished"))
        self.app._refresh_pages()


PAGES = [FullProcessPage, AudioPage, PicturePage, TranscribePage, RoughCutPage, MultiCamPage, ContentAnalysisPage,
         TitlesPage, VisualAssetsPage, SocialClipsPage, PublishPage]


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
        numbers = QLocale.c()  # a point before the decimals, as in the Tk interface, whatever the system's language
        numbers.setNumberOptions(QLocale.OmitGroupSeparator | QLocale.RejectGroupSeparator)
        QLocale.setDefault(numbers)
        self.setLocale(numbers)  # the window itself was made before; what is put in it takes its locale
        self.setWindowTitle(f"Davar {VERSION}")
        qt_theme.apply(QApplication.instance())
        self.resize(*WINDOW)
        self.setMinimumSize(960, 520)
        self.busy = False
        self.running = None  # the full process under way (see FullProcessPage)
        self.on_job_end = None  # told how each job ended: (page, "done" / "nothing" / "failed", note)
        self.player = Player()  # for listening in the Rough Cut list and the transcript editor
        self.job_page = None
        self.last_output = None
        self.pages = []
        # the output folder belongs to the video; asked for through the field of the moment,
        # as the fields are made again when the language changes
        self.memory = gui_logic.Remembering(Held(lambda: self.folder.text(), lambda v: self.folder.setText(v)),
                                            lambda: self.pages[self.shown].key)
        self._pending = QTimer(self)
        self._pending.setSingleShot(True)
        self._pending.timeout.connect(self._remember)
        self.job = Job()
        self.job.progress.connect(self._progress)
        self.job.done.connect(self._done)
        self.job.failed.connect(self._failed)
        self.card_found.connect(self._tell_card)
        last = i18n.load_settings()
        self.shown = gui_logic.start_page(last, [p.key for p in PAGES])
        self.hints_shown = bool(last.get("qt_show_hints", False))  # the explanations under the settings
        self.log_open = bool(last.get("qt_log_open", False))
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
        self.memory.restoring = True  # until _recall has filled the new pages
        old = self.centralWidget()
        root = QWidget()
        root.setObjectName("root")
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._sidebar())
        main = QVBoxLayout()
        main.setContentsMargins(22, 18, 22, 18)
        main.setSpacing(16)
        main.addWidget(self._header())
        self.stack = QStackedWidget()
        self.pages = self.memory.pages = []
        for page_class in PAGES:
            number = gui_logic.page_number(page_class, PAGES)
            page = page_class(self, number)
            self.pages.append(page)
            self.stack.addWidget(page)
            item = QListWidgetItem((f"{number:02d}    " if number else "") + _(page_class.name))
            item.setData(Qt.UserRole, page_class.key)  # for its icon
            if not page_class.ready:
                item.setForeground(Qt.gray)
            self.menu.addItem(item)
        self.menu.currentRowChanged.connect(self.show_page)
        main.addWidget(self.stack, 1)
        main.addWidget(self._footer())
        layout.addLayout(main, 1)
        self.setCentralWidget(root)
        if old is not None:
            old.deleteLater()
        self.menu.setCurrentRow(self.shown)
        self._recall()
        for page in self.pages:
            page.all_built()
            page.show_hints(self.hints_shown)
        self.log(_("Davar is ready. Choose a video, then a workflow on the left."))

    def _sidebar(self):
        """The left column: the name, the workflows, and the interface language at the bottom."""
        side, layout = frame("sidebar", margins=(0, 20, 0, 16), spacing=0)
        side.setFixedWidth(244)
        brand = QHBoxLayout()
        brand.setContentsMargins(20, 0, 20, 0)
        brand.setSpacing(11)
        mark = label("D", "mark")
        mark.setFixedSize(34, 34)
        mark.setAlignment(Qt.AlignCenter)
        brand.addWidget(mark)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label("DAVAR", "logo"))
        names.addWidget(label(f"v{VERSION}", "version"))
        brand.addLayout(names)
        brand.addStretch(1)
        layout.addLayout(brand)
        layout.addSpacing(8)
        about = label(_("Pre-edit helper for DaVinci Resolve"), "small", wrap=True)
        about.setContentsMargins(20, 0, 20, 0)
        layout.addWidget(about)
        layout.addSpacing(22)
        self.menu = QListWidget()
        self.menu.setObjectName("menu")
        self.menu.setItemDelegate(MenuDelegate(self.menu))
        self.menu.setMouseTracking(True)
        self.menu.setCursor(Qt.PointingHandCursor)
        self.menu.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.menu.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(self.menu, 1)
        hints = QHBoxLayout()
        hints.setContentsMargins(20, 0, 20, 6)
        self.hints_box = QCheckBox(_("Show the explanations"))
        self.hints_box.setObjectName("small")
        self.hints_box.setChecked(self.hints_shown)
        self.hints_box.toggled.connect(self._show_hints)
        hints.addWidget(self.hints_box)
        layout.addLayout(hints)
        language = QHBoxLayout()
        language.setContentsMargins(20, 4, 20, 0)
        globe = QLabel()
        globe.setPixmap(qt_theme.icon_pixmap("globe-02", qt_theme.SUBTLE, 16))
        language.addWidget(globe)
        language.addSpacing(4)
        language.addWidget(label(_("Interface"), "small"))
        language.addStretch(1)
        self.language_box = QComboBox()
        self.language_box.addItems(list(i18n.LANGUAGES.values()))
        self.language_box.setCurrentText(i18n.LANGUAGES[i18n.language()])
        self.language_box.activated.connect(lambda _index: self._change_language())
        language.addWidget(self.language_box)
        layout.addLayout(language)
        return side

    def _header(self):
        """The video being worked on and where the outputs go, above every page."""
        top = QFrame()
        top.setObjectName("bar")
        grid = QGridLayout(top)
        grid.setContentsMargins(18, 14, 18, 14)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(4)
        video, folder = getattr(self, "video", None), getattr(self, "folder", None)
        self.video, self.folder = QLineEdit(), QLineEdit()
        if video is not None:  # built again for another language: what was typed stays
            self.video.setText(video.text())
            self.folder.setText(folder.text())
        self.folder.setPlaceholderText(_("Leave empty to write the outputs next to the video"))
        for column, (text, field, choose, picture) in enumerate(
                ((_("Video / audio file"), self.video, self._choose_video, "file-video"),
                 (_("Output folder"), self.folder, self._choose_folder, "folder-01"))):
            field.setMinimumWidth(200)
            grid.addWidget(label(text.upper(), "field"), 0, column * 2, 1, 2)
            grid.addWidget(field, 1, column * 2)
            button = QPushButton(" " + _("Choose"))
            button.setIcon(qt_theme.icon(picture, TEXT, 16))
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(choose)
            grid.addWidget(button, 1, column * 2 + 1)
            if column == 0:
                grid.setColumnMinimumWidth(1, button.sizeHint().width() + 18)  # a gap between the two
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(2, 2)
        self.video.textChanged.connect(lambda _text: self._video_changed())
        self.folder.textChanged.connect(lambda _text: (self._refresh_pages(), self.remember_soon()))
        return top

    def _footer(self):
        bottom, layout = frame("footer", margins=(18, 14, 18, 14), spacing=10)
        row = QHBoxLayout()
        row.setSpacing(14)
        row.addWidget(label(_("PROCESS"), "tag"))
        self.overall = label(_("Ready"))
        row.addWidget(self.overall)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        row.addWidget(self.bar, 1)
        self.folder_button = QPushButton(_("Show the output in its folder"))
        self.folder_button.setEnabled(False)
        self.folder_button.setCursor(Qt.PointingHandCursor)
        self.folder_button.clicked.connect(self._open_folder)
        row.addWidget(self.folder_button)
        self.log_button = QPushButton(" " + _("LOG"))
        self.log_button.setObjectName("ghost")
        self.log_button.setCursor(Qt.PointingHandCursor)
        self.log_button.clicked.connect(lambda: self._open_log(not self.log_open))
        row.addWidget(self.log_button)
        layout.addLayout(row)
        self.log_box = QTextEdit()
        self.log_box.setObjectName("log")
        self.log_box.setReadOnly(True)
        self.log_box.setFont(QFont(MONO, 9))
        self.log_box.setFixedHeight(LOG_HEIGHT)
        self.log_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout.addWidget(self.log_box)
        self._open_log(self.log_open, keep=False)
        return bottom

    def _open_log(self, shown, keep=True):
        """Show or fold away the log; whether it is open is remembered."""
        self.log_open = shown
        self.log_box.setVisible(shown)
        self.log_button.setIcon(qt_theme.icon("arrow-up-01" if not shown else "arrow-down-01", MUTED, 16))
        if keep:
            self._keep_look("qt_log_open", shown)

    def _show_hints(self, shown):
        self.hints_shown = shown
        for page in self.pages:
            page.show_hints(shown)
        self._keep_look("qt_show_hints", shown)

    @staticmethod
    def _keep_look(key, value):
        """Remember how the window was left (in the settings file the pages use too)."""
        settings = i18n.load_settings()
        settings[key] = value
        i18n.save_settings(settings)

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

    # --- remembered settings (see gui_logic.Remembering) ------------------------------
    def _recall(self):
        """Fill the freshly built pages with the settings last used."""
        self.memory.recall()
        self._refresh_pages()

    def _video_changed(self):
        """Another video was chosen: keep the settings of the one left, bring back those of the new one."""
        self._refresh_pages()
        if self.memory.restoring or not self.video.text().strip() or not self.video_path().is_file():
            return
        self._pending.stop()  # what is waiting to be written is written now, for the video being left
        if self.memory.video_changed(self.video_path()):
            self.log(_("The settings last used for this video were brought back."))

    def continue_with(self, video):
        """Carry on with a video made from the selected one; it keeps that one's settings."""
        self.memory.inherit = True
        self.video.setText(str(video))
        self.memory.inherit = False

    def remember_soon(self, *_value):
        """Something changed: write the settings shortly, once, however fast the changes come."""
        if not self.memory.restoring:
            self._pending.start(REMEMBER_AFTER)

    def _remember(self, touch=False):
        self._pending.stop()
        self.memory.remember(touch=touch)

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

    def _start_folder(self):
        """Where a file dialog opens: the folder of the video, when there is one."""
        start = self.video_path().parent if self.video.text().strip() else None
        return str(start) if start and start.is_dir() else ""

    def ask_files(self, title, types):
        """Files the user chooses; `types` is [(name, "*.mp4 ..."), ...]."""
        paths, _chosen = QFileDialog.getOpenFileNames(self, title, self._start_folder(), file_filter(types))
        return paths

    def ask_file(self, title, types):
        path, _chosen = QFileDialog.getOpenFileName(self, title, self._start_folder(), file_filter(types))
        return path

    def copy(self, text):
        QApplication.clipboard().setText(text)

    def open_path(self, path):
        """Open a file or folder with the program the system uses for it."""
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def page(self, page_class):
        return next(p for p in self.pages if isinstance(p, page_class))

    def in_background(self, work, done):
        """Run `work()` in a thread, then `done(outcome)` in the window: outcome holds "result" or "error"."""
        outcome = {}
        signal = Job(self)  # kept by the window until the work is done

        def run():
            try:
                outcome["result"] = work()
            except DavarError as e:
                outcome["error"] = str(e)
            except Exception as e:  # shown in the log, like the errors of a workflow
                outcome["error"] = _("Unexpected error: {kind}: {message}").format(kind=type(e).__name__, message=e)
            signal.failed.emit("")

        def finished(_message):
            signal.deleteLater()
            done(outcome)
        signal.failed.connect(finished)
        threading.Thread(target=run, daemon=True).start()

    def _choose_video(self):
        path = self.ask_file(_("Choose a video"), media_types())
        if path:
            self.video.setText(os.path.normpath(path))

    def _choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, _("Choose the output folder"))
        if path:
            self.folder.setText(os.path.normpath(path))

    def _refresh_pages(self):
        for page in self.pages:
            page.refresh_state()

    def log(self, text, error=False, tall=False):
        """Add a time-stamped entry to the log. `tall` makes room for a long entry."""
        if tall or error:  # a summary or a failure is worth seeing straight away
            self._open_log(True, keep=False)
        if tall:
            self.log_box.setFixedHeight(220)
        clock = f'<span style="color:{MUTED}">{time.strftime("%H:%M:%S")}</span>&nbsp;&nbsp;'
        body = html.escape(text.strip()).replace("\n", "<br>" + "&nbsp;" * 10)
        if error:
            body = f'<span style="color:{ACCENT}">{body}</span>'
        self.log_box.append(clock + body)
        self.log_box.verticalScrollBar().setValue(self.log_box.verticalScrollBar().maximum())

    def log_text(self):
        return self.log_box.toPlainText()

    # --- background work -----------------------------------------------------------
    def start_job(self, page, settings, step=None):
        """Run a page's work in the background; its news comes back through self.job's signals.
        `step` is (n, count) for a step of the full process: the progress bar then shows the whole process."""
        self.busy = True
        self.job_page = page
        self.log_box.setFixedHeight(LOG_HEIGHT)  # back to normal after a tall entry
        self.last_output = None
        self.folder_button.setEnabled(False)
        self.bar.setValue(0)
        self._refresh_pages()
        self.log(_("{workflow} started.").format(workflow=_(page.name)))

        def report(pct, msg):
            if step:
                n, count = step
                pct, msg = (n * 100 + pct) / count, f"{n + 1}/{count}  {_(page.name)}: {msg}"
            self.job.progress.emit(float(pct), str(msg))

        def work():
            try:
                result = page.run(settings, report)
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
        outcome, note = "done", ""
        try:
            result = page.finish(result)
        except DavarError as e:
            result, note = None, str(e)
            self.log(_("Failed: {message}").format(message=e), error=True)
        if result is None:
            outcome = "failed" if note else "nothing"
            self.bar.setValue(0)
            self.log(_("{workflow}: nothing was written.").format(workflow=_(page.name)))
            self.overall.setText(_("Ready"))
        else:
            self.last_output = result["output"]
            self.log(page.result_text(result))
            self.overall.setText(_("Finished"))
            self.folder_button.setEnabled(True)
        self._ended(outcome, note)

    def _failed(self, message):
        self.busy = False
        self.bar.setValue(0)
        self.log(_("Failed: {message}").format(message=message), error=True)
        self.overall.setText(_("Ready"))
        self._ended("failed", message)

    def _ended(self, outcome, note):
        self._refresh_pages()
        if self.on_job_end is not None:
            self.on_job_end(self.job_page, outcome, note)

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
    screen = application.primaryScreen().availableGeometry()
    if screen.width() < WINDOW[0] or screen.height() < WINDOW[1]:  # a laptop, or enlarged text: fill the screen
        window.showMaximized()
    else:
        window.show()
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
