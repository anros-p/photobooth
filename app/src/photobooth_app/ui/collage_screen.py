from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


class CollageScreen(QWidget):
    """Shows collage-in-progress status between shots."""

    next_shot = Signal()
    cancel = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(24)
        layout.setContentsMargins(60, 60, 60, 60)

        self._progress_label = QLabel("Photo 1 of 4 done")
        self._progress_label.setObjectName("title")
        self._progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._progress_label)

        self._hint_label = QLabel("Get ready for the next shot!")
        self._hint_label.setObjectName("subtitle")
        self._hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._hint_label)

        layout.addSpacing(40)

        btn_next = QPushButton("Next Shot")
        btn_next.setMinimumSize(240, 90)
        btn_next.clicked.connect(self.next_shot)
        layout.addWidget(btn_next, alignment=Qt.AlignmentFlag.AlignCenter)

        btn_cancel = QPushButton("Cancel")
        btn_cancel.setObjectName("secondary")
        btn_cancel.setMinimumSize(160, 70)
        btn_cancel.clicked.connect(self.cancel)
        layout.addWidget(btn_cancel, alignment=Qt.AlignmentFlag.AlignCenter)

    def set_progress(self, shots_taken: int, total: int) -> None:
        self._progress_label.setText(f"Photo {shots_taken} of {total} done")
        remaining = total - shots_taken
        self._hint_label.setText(
            f"{remaining} photo{'s' if remaining != 1 else ''} remaining — get ready!"
        )
