"""photobooth-camera: Cross-platform camera control library for photobooth applications."""
from ._abc import CameraDriver
from ._enums import CameraBackend, CameraState, ImageFormat
from ._errors import (
    BackendNotAvailableError,
    CameraConnectionError,
    CameraError,
    CameraNotFoundError,
    CaptureError,
    ConfigError,
    PreviewError,
)
from ._manager import CameraManager
from ._preview import PreviewStream
from ._types import CameraInfo, CaptureResult, PreviewFrame

__all__ = [
    "CameraManager",
    "CameraDriver",
    "PreviewStream",
    "CameraInfo",
    "CaptureResult",
    "PreviewFrame",
    "CameraBackend",
    "CameraState",
    "ImageFormat",
    "CameraError",
    "CameraConnectionError",
    "CameraNotFoundError",
    "CaptureError",
    "PreviewError",
    "ConfigError",
    "BackendNotAvailableError",
]

__version__ = "0.1.0"
