from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


class PrintScreen(QWidget):
    """Shows printing status. Printing starts automatically on state entry.

    The cancel signal is only reachable after the print completes (or if the
    session was cancelled externally). During active printing the button is
    disabled.
    """

    cancel = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(24)
        layout.setContentsMargins(60, 60, 60, 60)

        self._status_label = QLabel("Printing...")
        self._status_label.setObjectName("title")
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._status_label)

        self._detail_label = QLabel("Please wait")
        self._detail_label.setObjectName("subtitle")
        self._detail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._detail_label)

        layout.addSpacing(40)

        self._btn_cancel = QPushButton("Cancel")
        self._btn_cancel.setObjectName("secondary")
        self._btn_cancel.setMinimumSize(160, 80)
        self._btn_cancel.setEnabled(False)  # disabled while printing
        self._btn_cancel.clicked.connect(self.cancel)
        layout.addWidget(self._btn_cancel, alignment=Qt.AlignmentFlag.AlignCenter)

    def set_status(self, message: str, detail: str = "", allow_cancel: bool = False) -> None:
        self._status_label.setText(message)
        self._detail_label.setText(detail)
        self._btn_cancel.setEnabled(allow_cancel)
