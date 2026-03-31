from __future__ import annotations
import pathlib

from PySide6.QtCore import QMetaObject, QTimer, Qt, Q_ARG, Slot
from PySide6.QtWidgets import QMainWindow, QStackedWidget

from ..collage.templates import BUILTIN_TEMPLATES
from ..config import AppConfig
from ..state import SessionController, SessionState
from .collage_screen import CollageScreen
from .countdown_overlay import CountdownOverlay
from .error_screen import ErrorScreen
from .gallery_screen import GalleryScreen
from .idle_screen import IdleScreen
from .preview_widget import PreviewWidget
from .print_screen import PrintScreen
from .review_screen import ReviewScreen

_SCREEN_IDLE = 0
_SCREEN_PREVIEW = 1
_SCREEN_REVIEW = 2
_SCREEN_COLLAGE = 3
_SCREEN_GALLERY = 4
_SCREEN_PRINT = 5
_SCREEN_ERROR = 6


class MainWindow(QMainWindow):
    """Main application window with QStackedWidget for screen switching."""

    def __init__(self, config: AppConfig, controller: SessionController) -> None:
        super().__init__()
        self._config = config
        self._controller = controller
        self._build_ui()
        self._connect_signals()

    def _build_ui(self) -> None:
        self.setWindowTitle("Photobooth")

        self._stack = QStackedWidget()
        self.setCentralWidget(self._stack)

        self._idle = IdleScreen()
        self._preview = PreviewWidget()
        self._review = ReviewScreen()
        self._collage = CollageScreen()
        self._gallery = GalleryScreen()
        self._print = PrintScreen()
        self._error = ErrorScreen()

        self._stack.addWidget(self._idle)     # _SCREEN_IDLE    = 0
        self._stack.addWidget(self._preview)  # _SCREEN_PREVIEW = 1
        self._stack.addWidget(self._review)   # _SCREEN_REVIEW  = 2
        self._stack.addWidget(self._collage)  # _SCREEN_COLLAGE = 3
        self._stack.addWidget(self._gallery)  # _SCREEN_GALLERY = 4
        self._stack.addWidget(self._print)    # _SCREEN_PRINT   = 5
        self._stack.addWidget(self._error)    # _SCREEN_ERROR   = 6

        # Countdown overlay sits on top of the preview widget
        self._countdown = CountdownOverlay(
            seconds=self._config.countdown_seconds,
            parent=self._preview,
        )
        self._countdown.resize(self._preview.size())

        # Inactivity timer — returns to IDLE after configured timeout
        self._inactivity_timer = QTimer(self)
        self._inactivity_timer.setSingleShot(True)
        self._inactivity_timer.timeout.connect(self._on_inactivity)
        if self._config.inactivity_timeout > 0:
            self._inactivity_timer.start(self._config.inactivity_timeout * 1000)

        self._stack.setCurrentIndex(_SCREEN_IDLE)

    def _connect_signals(self) -> None:
        ctrl = self._controller

        # Idle → controller
        self._idle.start_single.connect(lambda: ctrl.start_session("single"))
        self._idle.start_collage.connect(lambda: ctrl.start_session("collage"))
        self._idle.open_gallery.connect(ctrl.open_gallery)

        # Preview: clicking the preview widget starts the countdown
        self._preview.mousePressEvent = lambda e: ctrl.start_countdown()  # type: ignore[method-assign]

        # Review → controller
        self._review.accepted.connect(ctrl.accept)
        self._review.retake_requested.connect(ctrl.retake)
        self._review.print_requested.connect(ctrl.print_current)

        # Collage → controller
        self._collage.next_shot.connect(ctrl.resume_collage)
        self._collage.cancel.connect(ctrl.cancel)

        # Gallery → controller
        self._gallery.back.connect(ctrl.close_gallery)

        # Print screen — printing auto-starts on state entry; only Cancel available
        self._print.cancel.connect(ctrl.cancel)

        # Error screen
        self._error.retry.connect(ctrl.recover)
        self._error.go_home.connect(ctrl.recover)

        # Countdown finished → trigger capture
        self._countdown.finished.connect(ctrl.on_capture_triggered)

        # Controller → window
        ctrl.state_changed.connect(self._on_state_changed)
        ctrl.photo_captured.connect(self._on_photo_captured)
        ctrl.collage_ready.connect(self._on_collage_ready)
        ctrl.error_occurred.connect(self._error.set_message)

    @Slot(object, object)
    def _on_state_changed(self, old: SessionState, new: SessionState) -> None:
        if new == SessionState.IDLE:
            self._countdown.stop()
            self._preview.clear()
            self._stack.setCurrentIndex(_SCREEN_IDLE)

        elif new == SessionState.PREVIEW:
            self._countdown.stop()
            self._stack.setCurrentIndex(_SCREEN_PREVIEW)

        elif new == SessionState.COUNTDOWN:
            self._stack.setCurrentIndex(_SCREEN_PREVIEW)
            self._countdown.resize(self._preview.size())
            self._countdown.start()

        elif new == SessionState.CAPTURING:
            # Stay on preview; capture is handled by app.py worker
            pass

        elif new == SessionState.REVIEW:
            self._stack.setCurrentIndex(_SCREEN_REVIEW)

        elif new == SessionState.COLLAGE_PROGRESS:
            shots = len(self._controller.current_photos)
            template = BUILTIN_TEMPLATES.get(self._config.collage_template)
            total = len(template.slots) if template else 4
            self._collage.set_progress(shots, total)
            self._stack.setCurrentIndex(_SCREEN_COLLAGE)

        elif new == SessionState.COLLAGE_REVIEW:
            # Show last captured photo immediately; collage.jpg will replace it
            # once _on_collage_ready fires after background rendering
            if self._controller.current_photos:
                self._review.show_photo(self._controller.current_photos[-1])
            self._stack.setCurrentIndex(_SCREEN_REVIEW)

        elif new == SessionState.GALLERY:
            self._gallery.load_photos(self._config.storage_path)
            self._stack.setCurrentIndex(_SCREEN_GALLERY)

        elif new == SessionState.PRINTING:
            self._print.set_status("Printing...", "Please wait", allow_cancel=False)
            self._stack.setCurrentIndex(_SCREEN_PRINT)

        elif new == SessionState.ERROR:
            self._stack.setCurrentIndex(_SCREEN_ERROR)

    @Slot(str)
    def _on_photo_captured(self, path: str) -> None:
        if self._controller.state == SessionState.REVIEW:
            self._review.show_photo(pathlib.Path(path))

    @Slot(str)
    def _on_collage_ready(self, path: str) -> None:
        """Replace the preview image with the rendered collage once ready."""
        self._review.show_photo(pathlib.Path(path))

    @Slot()
    def _on_inactivity(self) -> None:
        """Return to idle after a period of no user interaction."""
        if self._controller.state not in (SessionState.IDLE, SessionState.GALLERY):
            self._controller.cancel()

    def _reset_inactivity(self) -> None:
        if self._config.inactivity_timeout > 0:
            self._inactivity_timer.start(self._config.inactivity_timeout * 1000)

    def update_preview_frame(self, jpeg_data: bytes) -> None:
        """Deliver a JPEG frame to the preview widget from any thread."""
        QMetaObject.invokeMethod(
            self._preview,
            "update_frame",
            Qt.ConnectionType.QueuedConnection,
            Q_ARG(bytes, jpeg_data),
        )

    def mousePressEvent(self, event: object) -> None:
        self._reset_inactivity()
        super().mousePressEvent(event)  # type: ignore[arg-type]

    def keyPressEvent(self, event: object) -> None:
        self._reset_inactivity()
        super().keyPressEvent(event)  # type: ignore[arg-type]

    def resizeEvent(self, event: object) -> None:
        self._countdown.resize(self._preview.size())
        super().resizeEvent(event)  # type: ignore[arg-type]
