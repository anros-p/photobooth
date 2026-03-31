from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


class IdleScreen(QWidget):
    """Landing screen shown when no session is active."""

    start_single = Signal()
    start_collage = Signal()
    open_gallery = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(24)
        layout.setContentsMargins(60, 60, 60, 60)

        title = QLabel("PHOTOBOOTH")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        subtitle = QLabel("Touch to start your session")
        subtitle.setObjectName("subtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)

        layout.addSpacing(40)

        btn_single = QPushButton("Take a Photo")
        btn_single.setMinimumSize(300, 90)
        btn_single.clicked.connect(self.start_single)
        layout.addWidget(btn_single, alignment=Qt.AlignmentFlag.AlignCenter)

        btn_collage = QPushButton("Photo Collage")
        btn_collage.setMinimumSize(300, 90)
        btn_collage.clicked.connect(self.start_collage)
        layout.addWidget(btn_collage, alignment=Qt.AlignmentFlag.AlignCenter)

        layout.addSpacing(20)

        btn_gallery = QPushButton("Gallery")
        btn_gallery.setObjectName("secondary")
        btn_gallery.setMinimumSize(200, 70)
        btn_gallery.clicked.connect(self.open_gallery)
        layout.addWidget(btn_gallery, alignment=Qt.AlignmentFlag.AlignCenter)
