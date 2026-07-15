"""Recording indicator: a small pill at the bottom-center of the screen.

Must never take focus — text is injected into whatever window the user was in.
"""

import math

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

PILL_W, PILL_H = 180, 44
BARS = 9


class RecordingIndicator(QWidget):
    def __init__(self):
        super().__init__(
            None,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(PILL_W, PILL_H)

        self._mode = "recording"  # or "processing"
        self._level = 0.0
        self._levels = [0.0] * BARS
        self._spin = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def show_recording(self) -> None:
        self._mode = "recording"
        self._levels = [0.0] * BARS
        self._place()
        self._timer.start(66)
        self.show()

    def show_processing(self) -> None:
        self._mode = "processing"
        self._spin = 0
        if not self.isVisible():
            self._place()
            self.show()
        if not self._timer.isActive():
            self._timer.start(66)

    def hide_indicator(self) -> None:
        self._timer.stop()
        self.hide()

    def set_level(self, rms: float) -> None:
        self._level = min(1.0, rms * 12)

    def _place(self) -> None:
        screen = QGuiApplication.screenAt(QGuiApplication.primaryScreen().geometry().center())
        geo = (screen or QGuiApplication.primaryScreen()).availableGeometry()
        self.move(geo.center().x() - PILL_W // 2, geo.bottom() - PILL_H - 24)

    def _tick(self) -> None:
        if self._mode == "recording":
            self._levels = self._levels[1:] + [self._level]
        else:
            self._spin = (self._spin + 1) % 12
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(28, 28, 30, 235))
        p.drawRoundedRect(self.rect(), PILL_H / 2, PILL_H / 2)

        if self._mode == "recording":
            p.setBrush(QColor("#e74c3c"))
            p.drawEllipse(18, PILL_H // 2 - 6, 12, 12)
            p.setBrush(QColor("#ecf0f1"))
            bar_w, gap, base_x = 6, 4, 44
            for i, level in enumerate(self._levels):
                h = 4 + level * 24
                x = base_x + i * (bar_w + gap)
                p.drawRoundedRect(int(x), int(PILL_H / 2 - h / 2), bar_w, int(h), 2, 2)
        else:
            cx, cy, r = PILL_W // 2, PILL_H // 2, 12
            for i in range(12):
                alpha = 255 - ((i - self._spin) % 12) * 20
                p.setBrush(QColor(236, 240, 241, max(40, alpha)))
                angle = i * math.pi / 6
                x = cx + r * math.cos(angle) - 2
                y = cy + r * math.sin(angle) - 2
                p.drawEllipse(int(x), int(y), 5, 5)
        p.end()
