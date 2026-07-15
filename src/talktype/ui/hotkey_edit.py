"""'Press keys to set hotkey' capture button."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QPushButton

_QT_KEY_NAMES = {
    Qt.Key_Control: "ctrl",
    Qt.Key_Shift: "shift",
    Qt.Key_Alt: "alt",
    Qt.Key_Meta: "win",
    Qt.Key_Space: "space",
    Qt.Key_CapsLock: "capslock",
}
for i in range(1, 13):
    _QT_KEY_NAMES[getattr(Qt, f"Key_F{i}")] = f"f{i}"


class HotkeyEdit(QPushButton):
    """Click, then press the desired combo. Emits combo_changed('ctrl+win')."""

    combo_changed = Signal(str)

    def __init__(self, combo: str = ""):
        super().__init__()
        self.combo = combo
        self._capturing = False
        self._pressed: list[str] = []
        self.setText(combo or "Click to set…")
        self.clicked.connect(self._begin_capture)

    def _begin_capture(self) -> None:
        self._capturing = True
        self._pressed = []
        self.setText("Press keys…")
        self.grabKeyboard()

    def _finish_capture(self) -> None:
        self.releaseKeyboard()
        self._capturing = False
        if self._pressed:
            self.combo = "+".join(self._pressed)
            self.combo_changed.emit(self.combo)
        self.setText(self.combo or "Click to set…")

    def keyPressEvent(self, event) -> None:
        if not self._capturing:
            return super().keyPressEvent(event)
        if event.key() == Qt.Key_Escape:
            self._pressed = []
            self._finish_capture()
            return
        name = _QT_KEY_NAMES.get(event.key())
        if name is None and event.text() and event.text().isprintable():
            name = event.text().lower()
        if name and name not in self._pressed:
            self._pressed.append(name)
            self.setText("+".join(self._pressed))

    def keyReleaseEvent(self, event) -> None:
        if self._capturing and self._pressed:
            self._finish_capture()
        else:
            super().keyReleaseEvent(event)
