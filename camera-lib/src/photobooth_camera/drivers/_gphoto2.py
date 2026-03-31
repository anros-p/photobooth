from __future__ import annotations
import io
import pathlib
import time
from typing import Any

from .._abc import CameraDriver
from .._enums import CameraBackend, ImageFormat
from .._errors import BackendNotAvailableError, CameraConnectionError, CaptureError, ConfigError, PreviewError
from .._types import CameraInfo, CaptureResult, PreviewFrame

# GP error codes that indicate a lost/disconnected camera
_GP_ERROR_IO = -7
_GP_ERROR_IO_USB_FIND = -52
_GP_ERROR_CAMERA_NOT_FOUND = -105

def _is_disconnect_error(exc: Exception) -> bool:
    """Return True if a GPhoto2Error indicates the camera was disconnected."""
    try:
        return getattr(exc, "code", None) in (_GP_ERROR_IO, _GP_ERROR_IO_USB_FIND, _GP_ERROR_CAMERA_NOT_FOUND)
    except Exception:
        return False

try:
    import gphoto2 as gp
    _GPHOTO2_AVAILABLE = True
except ImportError:
    _GPHOTO2_AVAILABLE = False


class GPhoto2Driver(CameraDriver):
    """Camera driver using libgphoto2 (Linux/Raspberry Pi).

    Supports Canon, Nikon, and many other cameras via PTP/MTP.
    Requires the `gphoto2` Python package and libgphoto2 system library.
    """

    def __init__(self) -> None:
        if not _GPHOTO2_AVAILABLE:
            raise BackendNotAvailableError(
                "gphoto2 Python package is not installed. "
                "Install with: pip install gphoto2"
            )
        self._camera: Any = None
        self._context: Any = None
        self._info: CameraInfo | None = None

    # --- Detection ---------------------------------------------------------

    def list_cameras(self) -> list[CameraInfo]:
        context = gp.Context()
        camera_list = gp.CameraList()
        port_info_list = gp.PortInfoList()
        port_info_list.load()
        abilities_list = gp.CameraAbilitiesList()
        abilities_list.load(context)
        abilities_list.detect(port_info_list, camera_list, context)

        cameras = []
        for index in range(len(camera_list)):
            name = camera_list.get_name(index)
            port = camera_list.get_value(index)
            cameras.append(CameraInfo(name=name, port=port, backend=CameraBackend.GPHOTO2))
        return cameras

    # --- CameraDriver protocol --------------------------------------------

    def connect(self, info: CameraInfo) -> None:
        try:
            self._context = gp.Context()
            camera = gp.Camera()

            port_info_list = gp.PortInfoList()
            port_info_list.load()
            idx = port_info_list.lookup_path(info.port)
            camera.set_port_info(port_info_list[idx])

            camera.init(self._context)
            self._camera = camera
            self._info = info
        except gp.GPhoto2Error as exc:
            raise CameraConnectionError(f"Failed to connect to {info}: {exc}") from exc

    def disconnect(self) -> None:
        if self._camera is not None:
            try:
                self._camera.exit(self._context)
            except Exception:
                pass
            self._camera = None
        self._context = None
        self._info = None

    def capture_image(self, save_to: pathlib.Path) -> CaptureResult:
        self._require_connected()
        save_to.parent.mkdir(parents=True, exist_ok=True)
        try:
            file_path = self._camera.capture(gp.GP_CAPTURE_IMAGE, self._context)
            camera_file = self._camera.file_get(
                file_path.folder, file_path.name,
                gp.GP_FILE_TYPE_NORMAL, self._context
            )
            camera_file.save(str(save_to))
            # Optionally delete from camera memory card
            # self._camera.file_delete(file_path.folder, file_path.name, self._context)
        except gp.GPhoto2Error as exc:
            raise CaptureError(f"Capture failed: {exc}") from exc

        ext = pathlib.Path(file_path.name).suffix.lower()
        fmt = ImageFormat.RAW if ext in (".cr2", ".cr3", ".nef", ".arw") else ImageFormat.JPEG

        return CaptureResult(
            path=save_to,
            format=fmt,
            camera_filename=file_path.name,
        )

    def capture_preview(self) -> PreviewFrame:
        self._require_connected()
        try:
            camera_file = gp.CameraFile()
            self._camera.capture_preview(camera_file, self._context)
            data = camera_file.get_data_and_size()
            jpeg_bytes = bytes(data)
        except gp.GPhoto2Error as exc:
            if _is_disconnect_error(exc):
                self._handle_disconnect()
                raise CameraConnectionError("Camera disconnected during preview") from exc
            raise PreviewError(f"Preview failed: {exc}") from exc

        width, height = _jpeg_dimensions(jpeg_bytes)
        return PreviewFrame(data=jpeg_bytes, width=width, height=height)

    def reconnect(self, retries: int = 5, delay: float = 2.0) -> None:
        """Attempt to reconnect to the same camera after a disconnect.

        Tries up to `retries` times with `delay` seconds between attempts.
        Raises CameraConnectionError if all attempts fail.
        """
        if self._info is None:
            raise CameraConnectionError("No previous camera to reconnect to")
        info = self._info
        last_exc: Exception = CameraConnectionError("No attempts made")
        for attempt in range(1, retries + 1):
            try:
                self.disconnect()
                self.connect(info)
                return
            except Exception as exc:
                last_exc = exc
                if attempt < retries:
                    time.sleep(delay)
        raise CameraConnectionError(
            f"Failed to reconnect after {retries} attempts"
        ) from last_exc

    def _handle_disconnect(self) -> None:
        """Clean up internal state after a disconnect without raising."""
        try:
            if self._camera is not None:
                self._camera.exit(self._context)
        except Exception:
            pass
        self._camera = None
        # Keep self._info so reconnect() can use it

    def get_config(self) -> dict[str, Any]:
        self._require_connected()
        try:
            config = self._camera.get_config(self._context)
            return _flatten_config(config)
        except gp.GPhoto2Error as exc:
            raise ConfigError(f"get_config failed: {exc}") from exc

    def set_config(self, key: str, value: Any) -> None:
        self._require_connected()
        try:
            config = self._camera.get_config(self._context)
            parts = key.split(".")
            widget = config
            for part in parts:
                widget = widget.get_child_by_name(part)
            widget.set_value(str(value))
            self._camera.set_config(config, self._context)
        except gp.GPhoto2Error as exc:
            raise ConfigError(f"set_config({key}={value}) failed: {exc}") from exc

    @property
    def is_connected(self) -> bool:
        return self._camera is not None

    @property
    def info(self) -> CameraInfo | None:
        return self._info

    # --- Internal ----------------------------------------------------------

    def _require_connected(self) -> None:
        if self._camera is None:
            raise CameraConnectionError("Not connected to any camera")


def _flatten_config(widget: Any, prefix: str = "") -> dict[str, Any]:
    """Recursively flatten a gphoto2 widget tree into dotted-key dict."""
    result: dict[str, Any] = {}
    try:
        child_count = widget.count_children()
    except Exception:
        child_count = 0

    if child_count == 0:
        try:
            result[prefix.lstrip(".")] = widget.get_value()
        except Exception:
            pass
    else:
        for i in range(child_count):
            child = widget.get_child(i)
            child_name = child.get_name()
            _prefix = f"{prefix}.{child_name}" if prefix else child_name
            result.update(_flatten_config(child, _prefix))
    return result


from ..util._image import jpeg_dimensions as _jpeg_dimensions  # noqa: E402
