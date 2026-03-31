from __future__ import annotations
import pathlib

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class ReviewScreen(QWidget):
    """Shows a captured photo with Accept / Retake / Print buttons."""

    accepted = Signal()
    retake_requested = Signal()
    print_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._current_path: pathlib.Path | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        title = QLabel("How does it look?")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        self._image_label = QLabel()
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_label.setMinimumHeight(400)
        layout.addWidget(self._image_label, stretch=1)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(20)

        btn_retake = QPushButton("Retake")
        btn_retake.setObjectName("secondary")
        btn_retake.setMinimumSize(160, 80)
        btn_retake.clicked.connect(self.retake_requested)
        btn_layout.addWidget(btn_retake)

        btn_print = QPushButton("Print")
        btn_print.setObjectName("secondary")
        btn_print.setMinimumSize(160, 80)
        btn_print.clicked.connect(self.print_requested)
        btn_layout.addWidget(btn_print)

        btn_accept = QPushButton("Keep Photo")
        btn_accept.setMinimumSize(200, 80)
        btn_accept.clicked.connect(self.accepted)
        btn_layout.addWidget(btn_accept)

        layout.addLayout(btn_layout)

    def show_photo(self, path: pathlib.Path) -> None:
        self._current_path = path
        self._reload_pixmap()

    def _reload_pixmap(self) -> None:
        if self._current_path is None:
            return
        pixmap = QPixmap(str(self._current_path))
        if not pixmap.isNull():
            available = self._image_label.size()
            if available.isEmpty():
                available = self._image_label.minimumSize()
            scaled = pixmap.scaled(
                available,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._image_label.setPixmap(scaled)

    def resizeEvent(self, event: object) -> None:
        self._reload_pixmap()
        super().resizeEvent(event)  # type: ignore[arg-type]
