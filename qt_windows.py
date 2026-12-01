"""The two windows of the Qt interface that open over the main one: the Rough Cut's list of cut
candidates (ReviewWindow) and the transcript editor (TranscriptWindow), and the sound player
both use to listen. The Tk interface has the same two windows in davar_gui.pyw.

A window is made and filled first, then shown with exec(), so that the tests can fill and
press it without showing it.
"""

import html
import sys
import tempfile
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from PySide6.QtCore import Qt, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QFont  # noqa: E402
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel,  # noqa: E402
                               QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

import dictionary  # noqa: E402
import gui_logic  # noqa: E402
import roughcut  # noqa: E402
import transcript  # noqa: E402
from common import SAMPLE_RATE, DavarError, format_time, run, video_info  # noqa: E402
import qt_theme  # noqa: E402
from qt_theme import ACCENT, AMBER, CUT, MUTED, TEXT  # noqa: E402
from i18n import _  # noqa: E402

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
except ImportError:  # Qt built without its sound module
    QMediaPlayer = None
try:
    import winsound  # used when Qt cannot play sound
except ImportError:
    winsound = None


class Player:
    """Plays a sound file, one at a time. Qt's own player works on every system; on Windows
    winsound stands in for it when Qt's sound module is missing."""

    def __init__(self):
        self.player = None  # made on first use: it looks for the sound devices, which takes a moment

    def available(self):
        return QMediaPlayer is not None or winsound is not None

    def play(self, path):
        self.stop()
        if QMediaPlayer is not None:
            if self.player is None:
                self.player = QMediaPlayer()
                self.output = QAudioOutput()
                self.player.setAudioOutput(self.output)
            self.player.setSource(QUrl.fromLocalFile(str(path)))
            self.player.play()
        elif winsound is not None:
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)

    def stop(self):
        """Stop, and let go of the file so that it can be written again."""
        if QMediaPlayer is not None:
            if self.player is not None:
                self.player.stop()
                self.player.setSource(QUrl())
        elif winsound is not None:
            winsound.PlaySound(None, winsound.SND_PURGE)


def tidy(table):
    """The look of a list: roomy rows, no grid, the heading on the left."""
    table.setShowGrid(False)
    table.setFocusPolicy(Qt.StrongFocus)
    table.verticalHeader().setDefaultSectionSize(34)
    table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    table.horizontalHeader().setHighlightSections(False)
    return table


def plain(button):
    """Cancel and the like: a quiet button."""
    button.setObjectName("ghost")
    return button


def heading(text, name):
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setWordWrap(True)
    return widget


class TranscriptWindow(QDialog):
    """Line-by-line editor for the transcript. `summary` says what was saved, once it is closed."""

    def __init__(self, parent, record, video, player=None):
        super().__init__(parent)
        self.record, self.video = record, video
        self.language = record.get("language", "tr")
        self.words = [list(w) for w in record["words"]]
        self.corrections = []
        self.changed = False
        self.edited = set()  # start times of the corrected lines
        self.summary = ""
        self.temp = tempfile.TemporaryDirectory(prefix="davar_text_")
        self.player = player or Player()
        self.setWindowTitle("Davar — " + _("edit the text"))
        self.resize(1100, 700)
        self.setMinimumSize(820, 460)
        self.setObjectName("dialog")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(heading(_("Edit the text"), "title"))
        layout.addWidget(heading(_("Select a line, correct it in the box below and press Enter: the correction "
                                   "is applied and the next line is selected. Saving also rewrites the subtitle "
                                   "and text files."), "muted"))
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels([_("Time"), _("Text")])
        tidy(self.table)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.cellDoubleClicked.connect(lambda _row, _column: self._listen())
        layout.addWidget(self.table, 1)

        self.entry = QLineEdit()
        self.entry.setFont(QFont("Segoe UI", 12))
        self.entry.returnPressed.connect(self._apply)
        layout.addWidget(self.entry)
        row = QHBoxLayout()
        for text, command in ((_("Listen"), self._listen), (_("Apply and next (Enter)"), self._apply)):
            button = QPushButton((" " + text) if text == _("Listen") else text)
            if text == _("Listen"):
                button.setIcon(qt_theme.icon("volume-high", TEXT, 16))
            button.setAutoDefault(False)
            button.clicked.connect(command)
            row.addWidget(button)
        self.status = QLabel("")
        row.addSpacing(14)
        row.addWidget(self.status, 1)
        cancel = plain(QPushButton(_("Cancel")))
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        save = QPushButton(_("Save"))
        save.setObjectName("main")
        save.setAutoDefault(False)
        save.clicked.connect(self._save)
        row.addWidget(cancel)
        row.addWidget(save)
        layout.addLayout(row)
        self.finished.connect(self._closed)

        self._fill(0.0)
        self.entry.setFocus()

    def _line_text(self, group):
        return " ".join(self.words[i][0] for i in group)

    def _fill(self, select_time):
        """Rebuild the list and select the line closest to the given time."""
        self.groups = transcript.line_groups(self.words, language=self.language)
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.groups))
        closest, gap = None, 1e9
        for i, group in enumerate(self.groups):
            start = self.words[group[0]][1]
            time_item = QTableWidgetItem(format_time(start))
            time_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            text_item = QTableWidgetItem(self._line_text(group))
            colour = QColor(ACCENT if round(start, 2) in self.edited else TEXT)
            for item in (time_item, text_item):
                item.setForeground(colour)
            self.table.setItem(i, 0, time_item)
            self.table.setItem(i, 1, text_item)
            if abs(start - select_time) < gap:
                closest, gap = i, abs(start - select_time)
        self.table.blockSignals(False)
        if closest is not None:
            self._select(closest)
        self.status.setText(_("{lines} lines, {edited} corrected").format(
            lines=len(self.groups), edited=len(self.edited)))

    def _select(self, i):
        i = min(max(i, 0), len(self.groups) - 1)
        self.table.selectRow(i)
        self.table.scrollToItem(self.table.item(i, 0))
        self._selection_changed()

    def _selected(self):
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def _selection_changed(self):
        i = self._selected()
        if i is not None:
            self.entry.setText(self._line_text(self.groups[i]))
            self.entry.end(False)

    def _apply(self):
        i = self._selected()
        if i is None:
            return
        group, new = self.groups[i], self.entry.text().strip()
        start = self.words[group[0]][1]
        following = self.words[self.groups[i + 1][0]][1] if i + 1 < len(self.groups) else start
        if new and new != self._line_text(group):
            self.words, corrections = transcript.edit_line(self.words, group, new)
            self.corrections += corrections
            self.edited.add(round(start, 2))
            self.changed = True
        self._fill(following)

    def _listen(self):
        i = self._selected()
        if i is None:
            return
        if not self.player.available():
            self.status.setText(_("Listening only works on Windows."))
            return
        group = self.groups[i]
        start = max(self.words[group[0]][1] - 0.2, 0)
        length = self.words[group[-1]][2] + 0.3 - start
        path = Path(self.temp.name) / "line.wav"
        self.player.stop()  # let the previous playback release the file
        try:
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.2f}", "-t", f"{length:.2f}",
                 "-i", str(self.video), "-vn", "-ac", "1", "-ar", "22050", str(path)])
        except DavarError as e:
            self.status.setText(str(e).splitlines()[0])
            return
        self.player.play(path)

    def ask(self, title, question):
        """Ask a yes or no question; the tests answer it themselves."""
        return QMessageBox.question(self, title, question) == QMessageBox.Yes

    def _save(self):
        i = self._selected()
        if self.groups and self.entry.text().strip() != self._line_text(self.groups[i or 0]):
            self._apply()  # do not lose a correction still waiting in the box
        if not self.changed:
            self.reject()
            return
        self.record["words"] = self.words
        transcript.save(self.record)
        folder, stem = Path(self.record["path"]).parent, self.video.stem
        rewritten = []
        for file, write in ((folder / (stem + ".srt"), transcript.write_srt),
                            (folder / (stem + "_transcript.txt"), transcript.write_text)):
            if file.exists():
                write(self.record, file)
                rewritten.append(file.name)
        # the subtitles of the Rough Cut timeline follow the correction too
        timeline = folder / (stem + "_cut.fcpxml")
        if timeline.exists():
            try:
                info = video_info(self.video)
                known = roughcut.read_timeline(timeline, self.video, info)
            except DavarError:
                known = None
            if known:
                subtitles = roughcut.cut_subtitles_path(timeline)
                roughcut.write_cut_subtitles(subtitles, self.words, known["parts"], float(info["fps"]),
                                             self.language)
                rewritten.append(subtitles.name)
        self.summary = _("Text corrected: {n} lines saved.").format(n=len(self.edited))
        if rewritten:
            self.summary += " " + _("Files rewritten: {files}.").format(files=", ".join(rewritten))
        # offer to add single-word corrections to the dictionary
        pairs = list(dict.fromkeys((old, new) for old, new in self.corrections if old and new))
        if pairs:
            shown = "\n".join(f"   {old}  →  {new}" for old, new in pairs[:12])
            if len(pairs) > 12:
                shown += "\n   " + _("… and {n} more").format(n=len(pairs) - 12)
            if self.ask(_("Add to the dictionary?"),
                        _("Add these corrections to your personal dictionary? They will then be fixed "
                          "automatically in every video from now on.") + "\n\n" + shown):
                dictionary.add(pairs)
                self.summary += " " + _("{n} words added to the dictionary.").format(n=len(pairs))
        self.accept()

    def _closed(self, _result):
        self.player.stop()
        try:
            self.temp.cleanup()
        except OSError:
            pass


class ReviewWindow(QDialog):
    """The list of cut candidates: listen, change a tick, apply. `approved` once Apply is pressed;
    on Cancel the ticks go back to what Davar suggested."""

    COLUMNS = 6  # cut, time, length, kind, confidence, context

    def __init__(self, parent, state, player=None):
        super().__init__(parent)
        self.state = state
        self.candidates = state["candidates"]
        self.suggested = [c["selected"] for c in self.candidates]
        self.approved = False
        self.temp = tempfile.TemporaryDirectory(prefix="davar_listen_")
        self.player = player or Player()
        self.setWindowTitle("Davar — " + _("Rough Cut candidates"))
        self.resize(1200, 680)
        self.setMinimumSize(1080, 460)
        self.setObjectName("dialog")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(heading(_("Review the cut candidates"), "title"))
        layout.addWidget(heading(
            _("Ticked ones will be cut. Double-click a row: listen. Click the first column "
              "or press space: change the tick. Silences are not in this list; they are "
              "cut directly.")
            + ("" if state["has_transcript"] else "  " + _("There is no transcript, so no context text.")), "muted"))
        row = QHBoxLayout()
        row.addWidget(QLabel(_("Show")))
        self.views = {_("All"): "all", _("To be cut"): "ticked", _("Not to be cut"): "unticked",
                      _("Uncertain ones"): "uncertain", _("Non-speech sounds"): "sounds",
                      _("Repeats and retakes"): "retakes"}
        self.view = QComboBox()
        self.view.addItems(list(self.views))
        self.view.currentIndexChanged.connect(lambda _i: (self._fill(), self.table.setFocus()))
        row.addWidget(self.view)
        row.addSpacing(14)
        row.addWidget(heading(_("A row whose tick you change stays in the list until you choose again."), "muted"), 1)
        layout.addLayout(row)

        self.table = QTableWidget(0, self.COLUMNS)
        self.table.setHorizontalHeaderLabels([_("Cut"), _("Time"), _("Length"), _("Kind"), _("Confidence"),
                                              _("Context")])
        tidy(self.table)
        header = self.table.horizontalHeader()
        for column in range(self.COLUMNS - 1):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(self.COLUMNS - 1, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.cellClicked.connect(self._click)
        self.table.cellDoubleClicked.connect(lambda _row, _column: self._listen(False))
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.installEventFilter(self)
        layout.addWidget(self.table, 1)

        self.summary = QLabel("")
        layout.addWidget(self.summary)
        row = QHBoxLayout()
        for text, command in ((_("Listen"), lambda: self._listen(False)),
                              (_("Listen with the cut"), lambda: self._listen(True)),
                              (_("Tick the medium ones too"), self._tick_medium),
                              (_("Tick all"), lambda: self._set_all(True)),
                              (_("Tick none"), lambda: self._set_all(False)),
                              (_("Back to suggested"), lambda: self._set_all(None))):
            button = QPushButton((" " + text) if text == _("Listen") else text)
            if text == _("Listen"):
                button.setIcon(qt_theme.icon("volume-high", TEXT, 16))
            button.setAutoDefault(False)
            button.clicked.connect(command)
            row.addWidget(button)
        row.addStretch(1)
        cancel = plain(QPushButton(_("Cancel")))
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        apply = QPushButton(_("Apply"))
        apply.setObjectName("main")
        apply.setAutoDefault(False)
        apply.clicked.connect(self._apply)
        row.addWidget(cancel)
        row.addWidget(apply)
        layout.addLayout(row)
        self.finished.connect(self._closed)

        self.rows = []  # candidate index shown on each row
        self.current = None  # the selected candidate index
        self._fill()
        self.table.setFocus()

    def eventFilter(self, watched, event):
        """Space changes the tick, Enter listens; the arrows move as in any list."""
        if watched is self.table and event.type() == event.Type.KeyPress:
            if event.key() == Qt.Key_Space:
                self._toggle()
                return True
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self._listen(False)
                return True
        return super().eventFilter(watched, event)

    # --- list -----------------------------------------------------------------
    def _context(self, c):
        """The sentence around the candidate as rich text, the cut sound in red."""
        parts = []
        for n, (word, is_cut) in enumerate(c.get("parts", [])):
            word = html.escape(word)
            if is_cut and c["selected"]:
                word = f'<span style="color:{CUT}; font-weight:600">{word}</span>'
            parts.append((" " if n else "") + word)
        return "".join(parts)

    def _write_row(self, row, i):
        """Show candidate `i` on the given row; a row that will not be cut is greyed."""
        c = self.candidates[i]
        colour = QColor(TEXT if c["selected"] else MUTED)
        values = ("☑" if c["selected"] else "☐", format_time(c["start"]),
                  f"{c['end'] - c['start']:.2f} " + _("s"), roughcut.kind_name(c),
                  roughcut.confidence_name(c["confidence"]))
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setForeground(QColor(AMBER) if column == 4 and c["confidence"] == "low" and c["selected"]
                               else colour)
            if column in (1, 2):
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            elif column == 0:
                item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, column, item)
        context = QLabel(self._context(c))
        context.setTextFormat(Qt.RichText)
        context.setStyleSheet(f"color: {TEXT if c['selected'] else MUTED}; background: transparent; padding: 0 4px;")
        context.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.table.setCellWidget(row, self.COLUMNS - 1, context)
        # the plain text too, for reading the list back
        self.table.setItem(row, self.COLUMNS - 1, QTableWidgetItem(""))

    def _fill(self):
        view = self.views[self.view.currentText()]
        self.rows = [i for i, c in enumerate(self.candidates) if gui_logic.shown_in(view, c)]
        self.table.blockSignals(True)
        self.table.clearContents()
        self.table.setRowCount(len(self.rows))
        for row, i in enumerate(self.rows):
            self._write_row(row, i)
        self.table.blockSignals(False)
        self._select(self.current if self.current in self.rows else (self.rows[0] if self.rows else None))
        self._summarize()

    def _summarize(self):
        cuts, _parts = roughcut.cut_plan(self.state)
        removed = sum(end - start for start, end in cuts) / self.state["fps"]
        self.summary.setText(
            _("{selected} of {total} candidates will be cut ({shown} in the list). With the silences "
              "the timeline gets {time} shorter.").format(
                selected=sum(c["selected"] for c in self.candidates), total=len(self.candidates),
                shown=len(self.rows), time=format_time(removed)))

    def _select(self, i):
        self.current = i
        if i is not None:
            row = self.rows.index(i)
            self.table.blockSignals(True)
            self.table.selectRow(row)
            self.table.blockSignals(False)
            self.table.scrollToItem(self.table.item(row, 0))
        else:
            self.table.clearSelection()

    def _selection_changed(self):
        rows = self.table.selectionModel().selectedRows()
        if rows and rows[0].row() < len(self.rows):
            self.current = self.rows[rows[0].row()]

    def _selected(self):
        return self.current

    def _toggle(self, i=None):
        i = self.current if i is None else i
        if i is None:
            return
        self.candidates[i]["selected"] = not self.candidates[i]["selected"]
        self._write_row(self.rows.index(i), i)
        self._select(i)
        self._summarize()

    def _click(self, row, column):
        if 0 <= row < len(self.rows):
            self._select(self.rows[row])
            if column == 0:  # the tick column
                self._toggle()

    def _set_all(self, value):
        for i, c in enumerate(self.candidates):
            c["selected"] = self.suggested[i] if value is None else value
        self._fill()

    def _tick_medium(self):
        """Also tick the medium-confidence sound candidates that arrive unticked, such as short hesitations."""
        for c in self.candidates:
            if c["confidence"] == "medium" and c["kind"] in ("alone", "before_word", "noise"):
                c["selected"] = True
        self._fill()

    # --- listening --------------------------------------------------------------
    def _listen(self, with_cut):
        i = self._selected()
        if i is None:
            return
        if not self.player.available():
            self.summary.setText(_("Listening only works on Windows."))
            return
        c, samples = self.candidates[i], self.state["samples"]
        first, last = int(max(c["start"] - 1.5, 0) * SAMPLE_RATE), int((c["end"] + 1.5) * SAMPLE_RATE)
        if with_cut:
            pad = roughcut.HESITATION_PAD
            piece = roughcut.np.concatenate((samples[first:int((c["start"] + pad) * SAMPLE_RATE)],
                                             samples[int((c["end"] - pad) * SAMPLE_RATE):last]))
        else:
            piece = samples[first:last]
        path = Path(self.temp.name) / f"candidate_{i}_{int(with_cut)}.wav"
        self.player.stop()
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SAMPLE_RATE)
            w.writeframes((roughcut.np.clip(piece, -1, 1) * 32767).astype("<i2").tobytes())
        self.player.play(path)

    # --- closing ----------------------------------------------------------------
    def _apply(self):
        self.approved = True
        self.accept()

    def _closed(self, _result):
        self.player.stop()
        if not self.approved:  # on cancel the ticks go back to what they were
            for i, c in enumerate(self.candidates):
                c["selected"] = self.suggested[i]
        try:
            self.temp.cleanup()
        except OSError:
            pass
