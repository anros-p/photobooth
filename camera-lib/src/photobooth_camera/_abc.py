from __future__ import annotations
import pathlib
from abc import ABC, abstractmethod
from typing import Any

from ._types import CameraInfo, CaptureResult, PreviewFrame


class CameraDriver(ABC):
    """Abstract base class for all camera backend drivers."""

    @abstractmethod
    def connect(self, info: CameraInfo) -> None:
        """Connect to the given camera."""

    @abstractmethod
    def disconnect(self) -> None:
        """Disconnect from the camera."""

    @abstractmethod
    def capture_image(self, save_to: pathlib.Path) -> CaptureResult:
        """Trigger capture and download the image to save_to. Returns capture metadata."""

    @abstractmethod
    def capture_preview(self) -> PreviewFrame:
        """Capture a single preview (viewfinder) frame as JPEG bytes."""

    @abstractmethod
    def get_config(self) -> dict[str, Any]:
        """Return camera configuration as a flat dict with dotted-key paths."""

    @abstractmethod
    def set_config(self, key: str, value: Any) -> None:
        """Set a camera configuration value by dotted-key path."""

    @property
    @abstractmethod
    def is_connected(self) -> bool:
        """Return True if currently connected to a camera."""

    @property
    @abstractmethod
    def info(self) -> CameraInfo | None:
        """Return the CameraInfo for the connected camera, or None if not connected."""
