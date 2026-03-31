from __future__ import annotations
import sys
from typing import TYPE_CHECKING

from ._abc import CameraDriver
from ._enums import CameraBackend
from ._errors import BackendNotAvailableError, CameraConnectionError, CameraNotFoundError
from ._preview import PreviewStream
from ._types import CameraInfo

if TYPE_CHECKING:
    pass


class CameraManager:
    """High-level facade: discover cameras, select driver, manage lifecycle."""

    def __init__(self, preferred_backend: CameraBackend | None = None) -> None:
        self._preferred_backend = preferred_backend
        self._driver: CameraDriver | None = None
        self._preview: PreviewStream | None = None

    def detect_cameras(self) -> list[CameraInfo]:
        """Return a list of detected cameras across all available backends."""
        cameras: list[CameraInfo] = []
        for backend in self._backend_priority():
            driver = self._create_driver(backend)
            if driver is None:
                continue
            try:
                cameras.extend(self._list_cameras_for_driver(driver, backend))
            except Exception:
                pass
        return cameras

    def open(self, info: CameraInfo | None = None) -> CameraDriver:
        """Open a camera. If info is None, open the first detected camera."""
        self.close()

        if info is None:
            cameras = self.detect_cameras()
            if not cameras:
                raise CameraNotFoundError("No cameras detected")
            info = cameras[0]

        driver = self._create_driver(info.backend)
        if driver is None:
            raise BackendNotAvailableError(f"Backend {info.backend} is not available")

        driver.connect(info)
        self._driver = driver
        self._preview = PreviewStream(driver)
        return driver

    def close(self) -> None:
        """Stop preview and disconnect the current camera."""
        if self._preview is not None:
            self._preview.stop()
            self._preview = None
        if self._driver is not None:
            try:
                self._driver.disconnect()
            except Exception:
                pass
            self._driver = None

    @property
    def driver(self) -> CameraDriver | None:
        return self._driver

    @property
    def preview(self) -> PreviewStream | None:
        return self._preview

    def reconnect(self, retries: int = 5, delay: float = 2.0) -> None:
        """Attempt to reconnect the current driver after a disconnect."""
        if self._driver is None:
            raise CameraConnectionError("No driver to reconnect")
        if hasattr(self._driver, "reconnect"):
            self._driver.reconnect(retries=retries, delay=delay)  # type: ignore[union-attr]
        else:
            info = self._driver.info
            self.open(info)

    def _backend_priority(self) -> list[CameraBackend]:
        if self._preferred_backend is not None:
            return [self._preferred_backend]
        if sys.platform == "win32":
            return [CameraBackend.EDSDK, CameraBackend.GPHOTO2]
        return [CameraBackend.GPHOTO2]

    def _create_driver(self, backend: CameraBackend) -> CameraDriver | None:
        if backend == CameraBackend.DUMMY:
            from .drivers._dummy import DummyDriver
            return DummyDriver()
        if backend == CameraBackend.GPHOTO2:
            try:
                from .drivers._gphoto2 import GPhoto2Driver
                return GPhoto2Driver()
            except ImportError:
                return None
        if backend == CameraBackend.EDSDK:
            try:
                from .drivers._edsdk import EdsdkDriver
                return EdsdkDriver()
            except (ImportError, OSError):
                return None
        return None

    def _list_cameras_for_driver(
        self, driver: CameraDriver, backend: CameraBackend
    ) -> list[CameraInfo]:
        # Each driver exposes detection differently; use a protocol approach
        if hasattr(driver, "list_cameras"):
            return driver.list_cameras()  # type: ignore[no-any-return]
        return []
