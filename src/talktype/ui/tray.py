"""System tray icon with per-state artwork drawn at runtime (no asset files needed).

The icon carries a small language badge ("A" = auto-detect, "EN", "HE", …) and the
context menu has a Language submenu for quick switching.
"""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QActionGroup, QBrush, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from talktype import languages

STATE_COLORS = {
    "idle": "#4a90d9",
    "recording": "#e74c3c",
    "processing": "#f39c12",
    "error": "#95a5a6",
}


def _mic_icon(color: str, badge: str = "") -> QIcon:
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
    if badge:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(28, 28, 30, 235))
        p.drawRoundedRect(QRectF(34, 36, 30, 24), 6, 6)
        font = QFont()
        font.setPixelSize(17)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(34, 36, 30, 24), Qt.AlignCenter, badge)
    p.end()
    return QIcon(pm)


class Tray(QSystemTrayIcon):
    settings_requested = Signal()
    history_requested = Signal()
    toggle_requested = Signal()
    quit_requested = Signal()
    language_selected = Signal(str)  # language code or "auto"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = "idle"
        self._badge = ""
        self._icons: dict[str, QIcon] = {}

        # The menu must be kept as an attribute: setContextMenu does not take
        # ownership, and a local would be garbage-collected -> dead tray icon.
        menu = self._menu = QMenu()
        self._toggle_action = menu.addAction("Start dictation")
        self._toggle_action.triggered.connect(self.toggle_requested)
        menu.addSeparator()

        self._lang_menu = menu.addMenu("Language")
        self._lang_group = QActionGroup(self._lang_menu)
        self._lang_group.setExclusive(True)
        self._lang_actions: dict[str, object] = {}

        menu.addAction("Settings…").triggered.connect(self.settings_requested)
        menu.addAction("History…").triggered.connect(self.history_requested)
        menu.addSeparator()
        menu.addAction("Quit TalkType").triggered.connect(self.quit_requested)
        self.setContextMenu(menu)

        self.activated.connect(self._on_activated)
        self.set_language("auto")
        self.set_state("idle")

    def set_language_choices(self, codes: list[str], current: str) -> None:
        """Rebuild the Language submenu: auto + the user's enabled languages."""
        self._lang_menu.clear()
        for action in list(self._lang_group.actions()):
            self._lang_group.removeAction(action)
        self._lang_actions.clear()
        for code in codes:
            action = self._lang_menu.addAction(languages.label_for(code))
            action.setCheckable(True)
            action.setData(code)
            self._lang_group.addAction(action)
            self._lang_actions[code] = action
            action.triggered.connect(
                lambda checked=False, c=code: self.language_selected.emit(c)
            )
        self._check_language(current)

    def _check_language(self, code: str) -> None:
        action = self._lang_actions.get(code)
        if action is not None:
            action.setChecked(True)

    def set_language(self, code: str) -> None:
        self._badge = languages.badge_for(code)
        self._icons = {
            state: _mic_icon(color, self._badge) for state, color in STATE_COLORS.items()
        }
        self._check_language(code)
        self.set_state(self._state)

    def set_state(self, state: str) -> None:
        self._state = state
        self.setIcon(self._icons.get(state, self._icons["idle"]))
        lang = languages.label_for("auto" if self._badge == "A" else self._badge.lower())
        tips = {
            "idle": f"TalkType — ready ({lang})",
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
