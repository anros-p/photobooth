from __future__ import annotations
import sys
import threading

from PySide6.QtCore import QMetaObject, Qt, Q_ARG, Slot
from PySide6.QtWidgets import QApplication

from photobooth_camera import CameraBackend, CameraManager
from photobooth_camera._types import PreviewFrame

from .config import AppConfig
from .state import SessionController, SessionState
from .storage.session import SessionStorage
from .ui.main_window import MainWindow
from .ui.styles import KIOSK_STYLESHEET


class PhotoboothApp:
    """Top-level application class. Wires together camera, controller, and UI."""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._qt_app = QApplication.instance() or QApplication(sys.argv)
        self._qt_app.setStyleSheet(KIOSK_STYLESHEET)

        # Camera
        backend = self._resolve_backend(config.camera_backend)
        self._camera = CameraManager(preferred_backend=backend)

        # Storage
        self._storage = SessionStorage(config.storage_path)

        # Controller
        self._controller = SessionController(config, self._camera)
        self._controller.state_changed.connect(self._on_state_changed)

        # Window
        self._window = MainWindow(config, self._controller)

        if config.fullscreen:
            self._window.showFullScreen()
        else:
            self._window.resize(config.window_width, config.window_height)
            self._window.show()

    def run(self) -> int:
        # Connect camera (best-effort)
        try:
            self._camera.open()
        except Exception as exc:
            print(f"Warning: Could not connect camera: {exc}", file=sys.stderr)
            print("Running with no camera — preview will be blank.", file=sys.stderr)

        # Start preview stream
        if self._camera.preview:
            self._camera.preview.start(
                on_frame=self._on_preview_frame,
                on_error=self._on_preview_error,
            )

        return self._qt_app.exec()

    # --- Internal callbacks -----------------------------------------------

    def _on_preview_frame(self, frame: PreviewFrame) -> None:
        """Called from PreviewStream's worker thread."""
        self._window.update_preview_frame(frame.data)

    def _on_preview_error(self, exc: Exception) -> None:
        print(f"Preview error: {exc}", file=sys.stderr)

    @Slot(object, object)
    def _on_state_changed(self, old: SessionState, new: SessionState) -> None:
        if new == SessionState.CAPTURING:
            self._do_capture()
        elif new == SessionState.COLLAGE_REVIEW:
            self._do_render_collage()
        elif new == SessionState.PRINTING:
            self._do_print()

    def _do_capture(self) -> None:
        """Trigger camera capture in a background thread."""
        storage = self._storage
        controller = self._controller
        camera = self._camera

        # Align storage session dir with controller's session dir on first capture
        if controller.session_dir is not None and storage.session_dir != controller.session_dir:
            storage._session_dir = controller.session_dir  # noqa: SLF001
            storage._photo_count = 0  # noqa: SLF001

        def _worker() -> None:
            try:
                path = storage.next_photo_path()
                if camera.driver is None:
                    raise RuntimeError("No camera driver available")
                result = camera.driver.capture_image(path)
                QMetaObject.invokeMethod(
                    controller,
                    "on_capture_complete",
                    Qt.ConnectionType.QueuedConnection,
                    Q_ARG(object, result.path),
                )
            except Exception as exc:
                QMetaObject.invokeMethod(
                    controller,
                    "set_error",
                    Qt.ConnectionType.QueuedConnection,
                    Q_ARG(str, f"Capture failed: {exc}"),
                )

        threading.Thread(target=_worker, daemon=True, name="capture-worker").start()

    def _do_print(self) -> None:
        """Send the current photo/collage to the printer in a background thread."""
        controller = self._controller
        config = self._config

        photos = controller.current_photos
        if not photos:
            controller.on_print_complete()
            return

        print_path = controller.collage_path or photos[-1]

        def _worker() -> None:
            try:
                from .printing.qt_printer import QtPrintManager
                mgr = QtPrintManager()
                mgr.print_image(
                    print_path,
                    printer_name=config.printer_name or None,
                    copies=config.print_copies,
                )
                QMetaObject.invokeMethod(
                    controller,
                    "on_print_complete",
                    Qt.ConnectionType.QueuedConnection,
                )
            except Exception as exc:
                QMetaObject.invokeMethod(
                    controller,
                    "set_error",
                    Qt.ConnectionType.QueuedConnection,
                    Q_ARG(str, f"Print failed: {exc}"),
                )

        threading.Thread(target=_worker, daemon=True, name="print-worker").start()

    def _do_render_collage(self) -> None:
        """Render the collage in a background thread after all shots are captured."""
        storage = self._storage
        controller = self._controller

        photos = controller.current_photos
        template_name = controller.collage_template_name
        output_path = storage.next_collage_path()

        def _worker() -> None:
            try:
                from .collage.renderer import CollageRenderer
                from .collage.templates import BUILTIN_TEMPLATES
                template = BUILTIN_TEMPLATES.get(template_name)
                if template is None:
                    raise ValueError(f"Unknown collage template: {template_name!r}")
                renderer = CollageRenderer(template)
                for i, photo in enumerate(photos):
                    renderer.add_photo(photo, i)
                renderer.render(output_path)
                QMetaObject.invokeMethod(
                    controller,
                    "set_collage_path",
                    Qt.ConnectionType.QueuedConnection,
                    Q_ARG(object, output_path),
                )
            except Exception as exc:
                QMetaObject.invokeMethod(
                    controller,
                    "set_error",
                    Qt.ConnectionType.QueuedConnection,
                    Q_ARG(str, f"Collage rendering failed: {exc}"),
                )

        threading.Thread(target=_worker, daemon=True, name="collage-worker").start()

    @staticmethod
    def _resolve_backend(camera_backend: str) -> CameraBackend | None:
        mapping = {
            "gphoto2": CameraBackend.GPHOTO2,
            "edsdk": CameraBackend.EDSDK,
            "dummy": CameraBackend.DUMMY,
        }
        return mapping.get(camera_backend.lower())
