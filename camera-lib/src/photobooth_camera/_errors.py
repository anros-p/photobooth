from __future__ import annotations


class CameraError(Exception):
    """Base exception for all camera errors."""


class CameraConnectionError(CameraError):
    """Raised when a camera cannot be connected or connection is lost."""


class CameraNotFoundError(CameraConnectionError):
    """Raised when no camera is detected."""


class CaptureError(CameraError):
    """Raised when image capture fails."""


class PreviewError(CameraError):
    """Raised when preview frame cannot be retrieved."""


class ConfigError(CameraError):
    """Raised when getting or setting camera configuration fails."""


class BackendNotAvailableError(CameraError):
    """Raised when the requested camera backend is not available on this platform."""
