from __future__ import annotations
import enum


class CameraBackend(enum.Enum):
    GPHOTO2 = "gphoto2"
    EDSDK = "edsdk"
    WPD = "wpd"
    DUMMY = "dummy"


class CameraState(enum.Enum):
    DISCONNECTED = "disconnected"
    CONNECTED = "connected"
    PREVIEWING = "previewing"
    CAPTURING = "capturing"


class ImageFormat(enum.Enum):
    JPEG = "jpeg"
    RAW = "raw"
    RAW_JPEG = "raw+jpeg"
