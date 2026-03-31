from __future__ import annotations

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QWidget


class PreviewWidget(QWidget):
    """Displays live camera preview frames.

    Frames are fed via update_frame() which must be called on the Qt main thread.
    Thread bridging from PreviewStream is handled by the app layer.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self.setMinimumSize(640, 480)

    @Slot(bytes)
    def update_frame(self, jpeg_data: bytes) -> None:
        """Update the displayed frame. Must be called on the main thread."""
        pixmap = QPixmap()
        pixmap.loadFromData(jpeg_data, "JPEG")
        if not pixmap.isNull():
            self._pixmap = pixmap
            self.update()

    def paintEvent(self, event: object) -> None:
        painter = QPainter(self)
        # Fast transformation during live preview for RPi performance
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        if self._pixmap is not None:
            scaled = self._pixmap.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
        else:
            painter.fillRect(self.rect(), Qt.GlobalColor.black)

    def clear(self) -> None:
        self._pixmap = None
        self.update()
