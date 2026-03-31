from __future__ import annotations
import dataclasses
import pathlib
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ._enums import CameraBackend, ImageFormat


@dataclasses.dataclass(frozen=True, slots=True)
class CameraInfo:
    name: str
    port: str
    backend: "CameraBackend"
    serial: str | None = None

    def __str__(self) -> str:
        return f"{self.name} @ {self.port}"


@dataclasses.dataclass(frozen=True, slots=True)
class PreviewFrame:
    data: bytes
    width: int
    height: int
    timestamp: float = dataclasses.field(default_factory=time.monotonic)


@dataclasses.dataclass(frozen=True, slots=True)
class CaptureResult:
    path: pathlib.Path
    format: "ImageFormat"
    camera_filename: str
    timestamp: float = dataclasses.field(default_factory=time.monotonic)
