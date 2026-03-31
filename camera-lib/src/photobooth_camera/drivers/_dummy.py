from __future__ import annotations
import io
import pathlib
import time
from typing import Any

from .._abc import CameraDriver
from .._enums import CameraBackend, ImageFormat
from .._errors import CameraConnectionError
from .._types import CameraInfo, CaptureResult, PreviewFrame

try:
    from PIL import Image, ImageDraw, ImageFont
    _PILLOW_AVAILABLE = True
except ImportError:
    _PILLOW_AVAILABLE = False

_DUMMY_CAMERA_INFO = CameraInfo(
    name="Dummy Camera",
    port="dummy:0",
    backend=CameraBackend.DUMMY,
    serial="DUMMY0001",
)

# Rotating background colors for visual variety
_COLORS = [
    (180, 60, 60),
    (60, 120, 180),
    (60, 160, 90),
    (160, 120, 40),
    (100, 60, 160),
]


class DummyDriver(CameraDriver):
    """Generates synthetic JPEG frames for development and testing.

    Does not require any camera hardware or external libraries beyond Pillow.
    """

    WIDTH = 960
    HEIGHT = 640

    def __init__(self) -> None:
        self._connected = False
        self._info: CameraInfo | None = None
        self._frame_index = 0

    # --- Detection ---------------------------------------------------------

    def list_cameras(self) -> list[CameraInfo]:
        return [_DUMMY_CAMERA_INFO]

    # --- CameraDriver protocol --------------------------------------------

    def connect(self, info: CameraInfo) -> None:
        self._info = info
        self._connected = True
        self._frame_index = 0

    def disconnect(self) -> None:
        self._connected = False
        self._info = None

    def capture_image(self, save_to: pathlib.Path) -> CaptureResult:
        self._require_connected()
        save_to.parent.mkdir(parents=True, exist_ok=True)
        frame = self._make_frame(self._frame_index, high_res=True)
        save_to.write_bytes(frame.data)
        self._frame_index += 1
        filename = save_to.name
        return CaptureResult(
            path=save_to,
            format=ImageFormat.JPEG,
            camera_filename=filename,
        )

    def capture_preview(self) -> PreviewFrame:
        self._require_connected()
        frame = self._make_frame(self._frame_index)
        self._frame_index += 1
        return frame

    def get_config(self) -> dict[str, Any]:
        return {
            "imgsettings.iso": "400",
            "capturesettings.shutterspeed": "1/100",
            "capturesettings.aperture": "5.6",
        }

    def set_config(self, key: str, value: Any) -> None:
        pass  # No-op for dummy driver

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def info(self) -> CameraInfo | None:
        return self._info

    # --- Internal ----------------------------------------------------------

    def _require_connected(self) -> None:
        if not self._connected:
            raise CameraConnectionError("Dummy camera is not connected")

    def _make_frame(self, index: int, high_res: bool = False) -> PreviewFrame:
        width = self.WIDTH * 2 if high_res else self.WIDTH
        height = self.HEIGHT * 2 if high_res else self.HEIGHT

        if _PILLOW_AVAILABLE:
            color = _COLORS[index % len(_COLORS)]
            img = Image.new("RGB", (width, height), color=color)
            draw = ImageDraw.Draw(img)

            # Draw a grid pattern
            step = width // 8
            for x in range(0, width, step):
                draw.line([(x, 0), (x, height)], fill=(255, 255, 255, 80), width=1)
            for y in range(0, height, step):
                draw.line([(0, y), (width, y)], fill=(255, 255, 255, 80), width=1)

            # Draw frame info text
            label = f"DUMMY CAMERA | Frame #{index} | {width}x{height}"
            ts_label = f"t={time.monotonic():.3f}s"
            try:
                font = ImageFont.load_default(size=max(24, width // 30))
            except TypeError:
                font = ImageFont.load_default()
            draw.text((20, 20), label, fill=(255, 255, 255), font=font)
            draw.text((20, 60), ts_label, fill=(220, 220, 100), font=font)

            # Draw crosshair in center
            cx, cy = width // 2, height // 2
            size = min(width, height) // 10
            draw.line([(cx - size, cy), (cx + size, cy)], fill=(255, 255, 255), width=2)
            draw.line([(cx, cy - size), (cx, cy + size)], fill=(255, 255, 255), width=2)
            draw.ellipse([(cx - size, cy - size), (cx + size, cy + size)],
                         outline=(255, 255, 255), width=2)

            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=85)
            data = buf.getvalue()
        else:
            # Minimal valid JPEG (1x1 white pixel) as fallback
            data = (
                b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
                b"\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t"
                b"\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a"
                b"\x1f\x1e\x1d\x1a\x1c\x1c $.\' \",#\x1c\x1c(7),01444\x1f'9=82<.342\x1e\xc0"
                b"\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4\x00\x1f\x00"
                b"\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00"
                b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xda\x00\x08\x01"
                b"\x01\x00\x00?\x00\xf5\x00\x00\x1f\xff\xd9"
            )

        return PreviewFrame(data=data, width=width, height=height)
