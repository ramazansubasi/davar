"""Binds Qt widgets to settings that can be read, filled and watched, the way the Tk interface
reads its tk variables. A page keeps each remembered setting as one of these, so that
remembering (memory.py), "Back to defaults" and the greying out of a card work the same for
every kind of widget:

    self.normalize = bind(QCheckBox(...))
    self.normalize.get()                   # True
    self.normalize.set(False)
    self.normalize.on_change(callback)     # called with no arguments after every change

Values are the plain Python values the settings file holds: bool for a tick, float for a
number or a slider, str for a text, a choice or a text box. A setting with no widget of its own
(a list of files) is a Held: it is read and filled through two functions of the page.
"""

from PySide6.QtWidgets import (QAbstractButton, QAbstractSlider, QComboBox, QDoubleSpinBox,
                               QLineEdit, QPlainTextEdit, QSpinBox, QTextEdit)


class Bound:
    """A widget's value, read and filled as a setting."""

    def __init__(self, widget, get, set, signal):
        self.widget = widget
        self._get, self._set, self._signal = get, set, signal

    def get(self):
        return self._get()

    def set(self, value):
        self._set(value)

    def on_change(self, callback):
        """Call `callback()` whenever the value changes, by hand or by `set`."""
        if self._signal is not None:
            self._signal.connect(lambda *_args: callback())


class Held:
    """A setting kept by the page itself (a list of files): read and filled through two functions.
    The page calls `changed()` after it changes the value, so that it is remembered."""

    def __init__(self, get, set):
        self._get, self._set = get, set
        self._callbacks = []

    def get(self):
        return self._get()

    def set(self, value):
        self._set(value)
        self.changed()

    def on_change(self, callback):
        self._callbacks.append(callback)

    def changed(self):
        for callback in self._callbacks:
            callback()


def _set_combo(widget, value):
    value = str(value)
    index = widget.findText(value)
    if index >= 0:
        widget.setCurrentIndex(index)
    elif widget.isEditable():
        widget.setEditText(value)
    # a fixed list that does not hold the value keeps its choice: a remembered value may be out of date


def bind(widget):
    """The setting shown by `widget`."""
    if isinstance(widget, QAbstractButton):  # a tick box, or a button that stays down
        return Bound(widget, widget.isChecked, lambda v: widget.setChecked(bool(v)), widget.toggled)
    if isinstance(widget, QLineEdit):
        return Bound(widget, widget.text, lambda v: widget.setText(str(v)), widget.textChanged)
    if isinstance(widget, QComboBox):
        return Bound(widget, widget.currentText, lambda v: _set_combo(widget, v), widget.currentTextChanged)
    if isinstance(widget, QDoubleSpinBox):
        return Bound(widget, lambda: float(widget.value()), lambda v: widget.setValue(float(v)), widget.valueChanged)
    if isinstance(widget, QSpinBox):
        return Bound(widget, lambda: float(widget.value()), lambda v: widget.setValue(round(float(v))),
                     widget.valueChanged)
    if isinstance(widget, QAbstractSlider):
        return Bound(widget, lambda: float(widget.value()), lambda v: widget.setValue(round(float(v))),
                     widget.valueChanged)
    if isinstance(widget, (QPlainTextEdit, QTextEdit)):
        return Bound(widget, widget.toPlainText, lambda v: widget.setPlainText(str(v)), widget.textChanged)
    raise TypeError(f"no binding for {type(widget).__name__}")


def bind_choice(widget, choices, value=None):
    """A fixed list shown by its labels but kept by its meanings, which do not change with the interface
    language: `choices` is [(meaning, label), ...]. A meaning not in the list keeps the choice made."""
    widget.clear()
    for meaning, label in choices:
        widget.addItem(label, meaning)

    def set_value(meaning):
        index = widget.findData(meaning)
        if index >= 0:
            widget.setCurrentIndex(index)
    if value is not None:
        set_value(value)
    return Bound(widget, widget.currentData, set_value, widget.currentIndexChanged)
