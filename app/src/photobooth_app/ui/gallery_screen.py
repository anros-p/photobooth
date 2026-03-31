from __future__ import annotations
import pathlib

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

THUMB_SIZE = 200


class GalleryScreen(QWidget):
    """Scrollable grid of past photos."""

    photo_selected = Signal(str)  # file path
    back = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        # Header
        header = QHBoxLayout()
        title = QLabel("Gallery")
        title.setObjectName("title")
        header.addWidget(title)
        header.addStretch()
        btn_back = QPushButton("Back")
        btn_back.setObjectName("secondary")
        btn_back.setMinimumSize(120, 70)
        btn_back.clicked.connect(self.back)
        header.addWidget(btn_back)
        layout.addLayout(header)

        # Scrollable grid
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self._grid_widget = QWidget()
        self._grid_layout = QGridLayout(self._grid_widget)
        self._grid_layout.setSpacing(12)
        scroll.setWidget(self._grid_widget)
        layout.addWidget(scroll, stretch=1)

    def load_photos(self, directory: pathlib.Path) -> None:
        """Populate the grid with JPEG images found recursively under directory."""
        while self._grid_layout.count():
            item = self._grid_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()

        if not directory.exists():
            return

        photos = sorted(directory.rglob("*.jpg"), reverse=True)[:100]
        cols = max(1, self.width() // (THUMB_SIZE + 12)) or 4

        for i, photo in enumerate(photos):
            btn = QPushButton()
            btn.setFixedSize(THUMB_SIZE, THUMB_SIZE)
            pixmap = QPixmap(str(photo))
            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    THUMB_SIZE - 8,
                    THUMB_SIZE - 8,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                btn.setIcon(QIcon(scaled))
                btn.setIconSize(QSize(THUMB_SIZE - 8, THUMB_SIZE - 8))
            btn.clicked.connect(lambda checked, p=photo: self.photo_selected.emit(str(p)))
            self._grid_layout.addWidget(btn, i // cols, i % cols)
