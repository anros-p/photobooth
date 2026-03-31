from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class ErrorScreen(QWidget):
    """Displays an error message with Retry and Home options."""

    retry = Signal()
    go_home = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(24)
        layout.setContentsMargins(60, 60, 60, 60)

        icon_label = QLabel("!")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setStyleSheet(
            "font-size: 96px; font-weight: bold; color: #e94560;"
        )
        layout.addWidget(icon_label)

        title = QLabel("Something went wrong")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        self._message_label = QLabel("")
        self._message_label.setObjectName("subtitle")
        self._message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._message_label.setWordWrap(True)
        layout.addWidget(self._message_label)

        layout.addSpacing(40)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(20)

        btn_retry = QPushButton("Try Again")
        btn_retry.setMinimumSize(180, 80)
        btn_retry.clicked.connect(self.retry)
        btn_layout.addWidget(btn_retry)

        btn_home = QPushButton("Home")
        btn_home.setObjectName("secondary")
        btn_home.setMinimumSize(140, 80)
        btn_home.clicked.connect(self.go_home)
        btn_layout.addWidget(btn_home)

        layout.addLayout(btn_layout)

    def set_message(self, message: str) -> None:
        self._message_label.setText(message)
