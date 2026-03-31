from __future__ import annotations

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QWidget


class CountdownOverlay(QWidget):
    """Transparent overlay showing countdown numbers then a white flash.

    Sits on top of PreviewWidget. Emits finished when the countdown completes.
    """

    finished = Signal()

    def __init__(self, seconds: int = 3, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self._total = seconds
        self._current = seconds
        self._flash = False

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(1000)
        self._tick_timer.timeout.connect(self._tick)

        self._flash_timer = QTimer(self)
        self._flash_timer.setInterval(120)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(self._end_flash)

        self.hide()

    def start(self) -> None:
        self._current = self._total
        self._flash = False
        self.show()
        self.raise_()
        self.update()
        self._tick_timer.start()

    def stop(self) -> None:
        self._tick_timer.stop()
        self._flash_timer.stop()
        self._flash = False
        self.hide()

    def _tick(self) -> None:
        self._current -= 1
        if self._current <= 0:
            self._tick_timer.stop()
            self._current = 0
            self._flash = True
            self.update()
            self._flash_timer.start()
        else:
            self.update()

    def _end_flash(self) -> None:
        self._flash = False
        self.hide()
        self.finished.emit()

    def paintEvent(self, event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self._flash:
            painter.fillRect(self.rect(), QColor(255, 255, 255, 240))
            return

        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))

        if self._current > 0:
            font_size = min(self.height() // 3, 200)
            font = QFont("Arial", font_size, QFont.Weight.Bold)
            painter.setFont(font)

            # Drop shadow
            painter.setPen(QColor(0, 0, 0, 160))
            painter.drawText(
                self.rect().adjusted(4, 4, 4, 4),
                Qt.AlignmentFlag.AlignCenter,
                str(self._current),
            )
            # Main text
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, str(self._current))
