"""System tray icon with per-state artwork drawn at runtime (no asset files needed)."""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

STATE_COLORS = {
    "idle": "#4a90d9",
    "recording": "#e74c3c",
    "processing": "#f39c12",
    "error": "#95a5a6",
}


def _mic_icon(color: str) -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    c = QColor(color)
    p.setBrush(QBrush(c))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(22, 6, 20, 32), 10, 10)  # mic capsule
    pen = QPen(c, 5)
    p.setPen(pen)
    p.drawArc(QRectF(14, 18, 36, 32), 180 * 16, 180 * 16)  # cradle
    p.drawLine(32, 50, 32, 58)  # stem
    p.drawLine(22, 58, 42, 58)  # base
    p.end()
    return QIcon(pm)


class Tray(QSystemTrayIcon):
    settings_requested = Signal()
    history_requested = Signal()
    toggle_requested = Signal()
    quit_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._icons = {state: _mic_icon(color) for state, color in STATE_COLORS.items()}
        self.set_state("idle")

        # The menu must be kept as an attribute: setContextMenu does not take
        # ownership, and a local would be garbage-collected -> dead tray icon.
        menu = self._menu = QMenu()
        self._toggle_action = menu.addAction("Start dictation")
        self._toggle_action.triggered.connect(self.toggle_requested)
        menu.addSeparator()
        menu.addAction("Settings…").triggered.connect(self.settings_requested)
        menu.addAction("History…").triggered.connect(self.history_requested)
        menu.addSeparator()
        menu.addAction("Quit TalkType").triggered.connect(self.quit_requested)
        self.setContextMenu(menu)

        self.activated.connect(self._on_activated)

    def set_state(self, state: str) -> None:
        self.setIcon(self._icons.get(state, self._icons["idle"]))
        tips = {
            "idle": "TalkType — ready",
            "recording": "TalkType — recording…",
            "processing": "TalkType — transcribing…",
            "error": "TalkType — error (see log)",
        }
        self.setToolTip(tips.get(state, "TalkType"))
        if hasattr(self, "_toggle_action"):
            self._toggle_action.setText(
                "Stop dictation" if state == "recording" else "Start dictation"
            )

    def _on_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,  # single left-click
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.settings_requested.emit()

    def toast(self, title: str, message: str, error: bool = False) -> None:
        icon = QSystemTrayIcon.MessageIcon.Warning if error else QSystemTrayIcon.MessageIcon.Information
        self.showMessage(title, message, icon, 4000)
