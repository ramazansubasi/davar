"""The look of the Qt interface: its colours, the style sheet every window shares, and the
drawing of the workflow menu. The Tk interface keeps its own colours in gui_logic.py.

Dark and quiet: near-black surfaces in a few close steps, thin borders instead of filled
blocks, rounded corners, and Davar's red kept for what matters (Start, the chosen workflow,
progress, what will be cut).
"""

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

# --- colours ---------------------------------------------------------------------------
BACKGROUND = "#0B0D11"  # behind everything
SIDEBAR = "#0F1116"  # the menu on the left
CARD = "#15181E"  # a group of settings
CARD_BORDER = "#22262E"
RAISED = "#1B1F26"  # buttons, the header row of a list
FIELD = "#0E1014"  # where something is typed or chosen
BORDER = "#2A2F38"  # around a field
BORDER_HOVER = "#3C4350"
TEXT = "#ECEEF2"
MUTED = "#8B93A3"
SUBTLE = "#5C6472"  # what cannot be used now
RED = "#E5202E"
RED_HOVER = "#F2394A"
RED_PRESSED = "#C11523"
RED_TINT = "rgba(229, 32, 46, 0.13)"  # behind what is chosen
RED_TINT_COLOUR = QColor(229, 32, 46, 34)
ACCENT = "#FF6B76"  # red text on a dark surface
CUT = "#FF5A64"  # the sound or word that will be cut
AMBER = "#F2B84B"  # low confidence, skipped
GREEN = "#6FD08C"  # done
SELECTION = "#2B3240"  # selected text in a field

ICONS = (Path(__file__).resolve().parent / "icons").as_posix()
FONT = "Segoe UI"
MONO = "Consolas"

STYLE = f"""
* {{ outline: 0; }}
QMainWindow, QDialog, QWidget#root {{ background: {BACKGROUND}; }}
QWidget {{ color: {TEXT}; font-family: "{FONT}"; font-size: 10pt; }}
QLabel, QCheckBox {{ background: transparent; }}

/* --- the menu on the left --- */
QFrame#sidebar {{ background: {SIDEBAR}; border-right: 1px solid {CARD_BORDER}; }}
QLabel#mark {{ background: {RED}; color: white; border-radius: 8px; font-size: 13pt; font-weight: 800; }}
QLabel#logo {{ color: white; font-size: 15pt; font-weight: 700; letter-spacing: 2px; }}
QLabel#version {{ color: {SUBTLE}; font-size: 8.5pt; }}
QLabel#section {{ color: {SUBTLE}; font-size: 8pt; font-weight: 600; letter-spacing: 1px; }}
QListWidget#menu {{ background: transparent; border: none; }}

/* --- the top bar and the pages --- */
QFrame#bar {{ background: {CARD}; border-radius: 12px; }}
QFrame#page, QFrame#panel {{ background: transparent; }}
QFrame#card {{ background: {CARD}; border-radius: 12px; }}
QFrame#footer {{ background: {CARD}; border-radius: 12px; }}
QLabel#title {{ color: white; font-size: 21pt; font-weight: 600; }}
QLabel#tag {{ color: {MUTED}; font-size: 8pt; font-weight: 600; letter-spacing: 1px; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#small, QCheckBox#small {{ color: {MUTED}; font-size: 8.5pt; }}
QLabel#field {{ color: {MUTED}; font-size: 9pt; font-weight: 600; }}
QLabel#status {{ color: {AMBER}; font-size: 9pt; }}
QLabel#cardTitle, QCheckBox#cardTitle {{ color: white; font-size: 11pt; font-weight: 600; }}
QLabel#cardMuted {{ color: {MUTED}; font-size: 9pt; }}
QLabel:disabled, QCheckBox:disabled {{ color: {SUBTLE}; }}

/* --- tick boxes: a thin outline, a plain tick --- */
QCheckBox {{ spacing: 9px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; background: {FIELD}; border: 1px solid {BORDER_HOVER};
    border-radius: 5px; }}
QCheckBox::indicator:hover {{ border-color: {MUTED}; }}
QCheckBox::indicator:checked {{ image: url("{ICONS}/check.svg"); border-color: {MUTED}; }}
QCheckBox::indicator:disabled {{ border-color: {BORDER}; background: transparent; }}
QCheckBox::indicator:checked:disabled {{ image: url("{ICONS}/check-disabled.svg"); }}

/* --- fields --- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit, QListWidget#files {{
    background: {FIELD}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 7px;
    padding: 5px 9px; selection-background-color: {SELECTION}; selection-color: white; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ min-height: 20px; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QPlainTextEdit:hover {{
    border-color: {BORDER_HOVER}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus,
QTextEdit:focus, QListWidget#files:focus {{ border-color: {RED}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QPlainTextEdit:disabled,
QListWidget#files:disabled {{ background: transparent; color: {SUBTLE}; border-color: {CARD_BORDER}; }}
QComboBox {{ padding-right: 26px; }}
QComboBox QLineEdit {{ border: none; padding: 0; margin: 0; background: transparent; min-height: 0;
    border-radius: 0; }}
QComboBox::drop-down {{ border: none; width: 26px; subcontrol-origin: padding; subcontrol-position: center right; }}
QComboBox::down-arrow {{ image: url("{ICONS}/chevron-down.svg"); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER};
    border-radius: 8px; padding: 4px; selection-background-color: {RED_TINT}; selection-color: white; }}
QComboBox QAbstractItemView::item {{ min-height: 26px; padding: 0 8px; border-radius: 5px; }}
QSpinBox, QDoubleSpinBox {{ padding-right: 22px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right;
    width: 20px; border: none; border-top-right-radius: 7px; margin: 1px 1px 0 0; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right;
    width: 20px; border: none; border-bottom-right-radius: 7px; margin: 0 1px 1px 0; }}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{ background: {RAISED}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{ICONS}/chevron-up-small.svg"); width: 10px; height: 7px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{ICONS}/chevron-down-small.svg"); width: 10px;
    height: 7px; }}
QListWidget#files::item {{ padding: 3px 4px; border-radius: 4px; }}
QListWidget#files::item:selected {{ background: {RED_TINT}; color: white; }}

/* --- buttons --- */
QPushButton {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 7px;
    padding: 6px 14px; font-weight: 600; }}
QPushButton:hover {{ background: #232833; border-color: {BORDER_HOVER}; }}
QPushButton:pressed {{ background: {FIELD}; }}
QPushButton:disabled {{ background: transparent; color: {SUBTLE}; border-color: {CARD_BORDER}; }}
QPushButton#main {{ background: {RED}; color: white; border: none; border-radius: 9px; padding: 9px 30px;
    font-size: 11pt; }}
QPushButton#main:hover {{ background: {RED_HOVER}; }}
QPushButton#main:pressed {{ background: {RED_PRESSED}; }}
QPushButton#main:disabled {{ background: #2A171A; color: #7D5A5F; }}
QPushButton#ghost {{ background: transparent; border: none; color: {MUTED}; padding: 6px 10px; }}
QPushButton#ghost:hover {{ color: {TEXT}; background: {RAISED}; }}
QPushButton#frame {{ background: {FIELD}; border: 2px solid {CARD_BORDER}; border-radius: 8px; padding: 0; }}
QPushButton#frame:hover {{ border-color: {BORDER_HOVER}; }}
QPushButton#chosenFrame {{ background: {FIELD}; border: 2px solid {RED}; border-radius: 8px; padding: 0; }}

/* --- progress, slider --- */
QProgressBar {{ background: {RAISED}; border: none; border-radius: 3px; }}
QProgressBar::chunk {{ background: {RED}; border-radius: 3px; }}
QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {RED}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: white; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}
QSlider::handle:horizontal:hover {{ background: #FFD9DC; }}
QSlider::sub-page:horizontal:disabled {{ background: {BORDER_HOVER}; }}
QSlider::handle:horizontal:disabled {{ background: {SUBTLE}; }}

/* --- the log --- */
QTextEdit#log {{ background: {FIELD}; border: 1px solid {CARD_BORDER}; border-radius: 8px; padding: 6px 8px;
    font-family: "{MONO}"; font-size: 9pt; }}

/* --- lists in the windows that open over the main one --- */
QTableWidget {{ background: {CARD}; alternate-background-color: #171B22; border: none;
    border-radius: 10px; gridline-color: transparent; selection-background-color: #2A1A1F;
    selection-color: white; }}
QTableWidget::item {{ padding: 0 8px; border-bottom: 1px solid {CARD_BORDER}; }}
QTableWidget::item:selected {{ background: #2A1A1F; color: white; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {CARD}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER};
    padding: 8px; font-size: 8.5pt; font-weight: 600; }}
QTableCornerButton::section {{ background: {CARD}; border: none; }}

/* --- scrolling --- */
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; min-height: 32px; border-radius: 3px; }}
QScrollBar::handle:vertical:hover {{ background: {BORDER_HOVER}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {BORDER}; min-width: 32px; border-radius: 3px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* --- small pieces --- */
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 6px; padding: 5px 8px; }}
QMessageBox {{ background: {CARD}; }}
QMessageBox QLabel {{ color: {TEXT}; }}
QMenu {{ background: {RAISED}; border: 1px solid {BORDER}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 6px 14px; border-radius: 5px; }}
QMenu::item:selected {{ background: {RED_TINT}; }}
"""


def apply(app):
    """Give the whole application the look, so the windows that open over the main one have it too.
    Done once: setting it again makes Qt style every widget anew."""
    if app.styleSheet() != STYLE:
        app.setStyleSheet(STYLE)


# --- icons (Hugeicons, free set, MIT licence: icons/hugeicons/LICENSE.md) ----------------
PAGE_ICONS = {"full": "workflow-square-10", "audio": "audio-wave-01", "picture": "crop",
              "transcribe": "ai-transcribe-audio", "rough_cut": "scissor-01", "multicam": "camera-01",
              "content": "ai-search", "titles": "text-font", "visuals": "image-02", "social_clips": "share-08",
              "publish": "upload-04"}
_drawn = {}


def icon_pixmap(name, colour, size=18):
    """An icon from icons/hugeicons drawn in `colour`, `size` px square (sharp on a high-density screen)."""
    key = (name, colour, size)
    if key not in _drawn:
        from PySide6.QtCore import QByteArray
        from PySide6.QtGui import QGuiApplication, QPixmap
        from PySide6.QtSvg import QSvgRenderer
        svg = (Path(ICONS) / "hugeicons" / f"{name}.svg").read_text(encoding="utf-8")
        renderer = QSvgRenderer(QByteArray(svg.replace("currentColor", colour).encode()))
        screen = QGuiApplication.primaryScreen()
        ratio = screen.devicePixelRatio() if screen else 1.0
        pixmap = QPixmap(round(size * ratio), round(size * ratio))
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.end()
        pixmap.setDevicePixelRatio(ratio)
        _drawn[key] = pixmap
    return _drawn[key]


def icon(name, colour=MUTED, size=18):
    from PySide6.QtGui import QIcon
    return QIcon(icon_pixmap(name, colour, size))


class MenuDelegate(QStyledItemDelegate):
    """Draws a workflow in the menu: its icon, its name, its number quiet at the right; the chosen
    one on a soft red ground with a red line at its left edge. The item's text stays "04    Name"."""

    HEIGHT = 38

    def sizeHint(self, option, index):
        return QSize(200, self.HEIGHT)  # the width is the menu's; asking the item for it loops

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        text = index.data(Qt.DisplayRole) or ""
        number, _gap, name = text.partition("    ")
        if not name:
            number, name = "", text
        chosen = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        greyed = index.data(Qt.ForegroundRole) is not None

        area = QRectF(option.rect).adjusted(10, 2, -10, -2)
        if chosen or hover:
            path = QPainterPath()
            path.addRoundedRect(area, 8, 8)
            painter.fillPath(path, RED_TINT_COLOUR if chosen else QColor(RAISED))
        if chosen:
            painter.fillRect(QRectF(area.left(), area.top() + 9, 3, area.height() - 18), QColor(RED))

        font = QFont(option.font)
        font.setPointSizeF(10)
        left = area.left() + 14
        page = index.data(Qt.UserRole)
        if page in PAGE_ICONS:
            colour = "white" if chosen else (SUBTLE if greyed else MUTED)
            painter.drawPixmap(int(left), int(area.center().y() - 9), icon_pixmap(PAGE_ICONS[page], colour))
            left += 30
        if number:
            font.setPointSizeF(8.5)
            font.setWeight(QFont.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor(ACCENT if chosen else SUBTLE))
            painter.drawText(QRectF(area.right() - 40, area.top(), 28, area.height()),
                             Qt.AlignVCenter | Qt.AlignRight, number)
        font.setPointSizeF(10)
        font.setWeight(QFont.DemiBold if chosen else QFont.Medium)
        painter.setFont(font)
        painter.setPen(QColor("white" if chosen else (SUBTLE if greyed else "#C9CED8")))
        painter.drawText(QRectF(left, area.top(), area.right() - left - 44, area.height()),
                         Qt.AlignVCenter | Qt.AlignLeft, name)
        painter.restore()
