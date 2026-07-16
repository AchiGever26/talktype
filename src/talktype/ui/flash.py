"""On-screen flash: briefly shows the selected language, then disappears.

Same no-focus rules as the recording indicator — it must never steal focus.
"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

FLASH_MS = 1400
H = 52


class OsdFlash(QWidget):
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
        self._text = ""
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def flash(self, text: str) -> None:
        self._text = text
        font = QFont()
        font.setPointSize(13)
        font.setBold(True)
        width = max(160, len(text) * 14 + 60)
        self.setFixedSize(width, H)
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.move(geo.center().x() - width // 2, geo.bottom() - H - 90)
        self.show()
        self.update()
        self._timer.start(FLASH_MS)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(28, 28, 30, 235))
        p.drawRoundedRect(self.rect(), H / 2, H / 2)
        font = QFont()
        font.setPointSize(13)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#ecf0f1"))
        p.drawText(self.rect(), Qt.AlignCenter, self._text)
        p.end()
