# Camera Library (`photobooth-camera`)

## Package Layout

```
camera-lib/src/photobooth_camera/
├── __init__.py          # Public API re-exports
├── _abc.py              # Abstract CameraDriver base class
├── _enums.py            # CameraBackend, CameraState, ImageFormat
├── _errors.py           # CameraError exception hierarchy
├── _manager.py          # CameraManager: discovery + lifecycle
├── _preview.py          # PreviewStream: threaded frame loop
├── _types.py            # CameraInfo, PreviewFrame, CaptureResult
├── drivers/
│   ├── _dummy.py        # Synthetic frames (Pillow)
│   ├── _edsdk.py        # Canon EDSDK (Windows, ctypes)
│   └── _gphoto2.py      # libgphoto2 (Linux/Raspberry Pi)
└── util/
    └── _image.py        # jpeg_dimensions() shared utility
```

---

## Public API

Everything exported from `photobooth_camera.__init__`:

```python
from photobooth_camera import (
    CameraDriver,       # Abstract base class
    CameraManager,      # Facade for detection and lifecycle
    PreviewStream,      # Threaded preview loop
    CameraInfo,         # NamedTuple: name, port, backend
    PreviewFrame,       # NamedTuple: data, width, height
    CaptureResult,      # NamedTuple: path, format, camera_filename
    CameraBackend,      # Enum: GPHOTO2, EDSDK, DUMMY
    CameraState,        # Enum: DISCONNECTED, CONNECTED, PREVIEWING, CAPTURING
    ImageFormat,        # Enum: JPEG, RAW
)
```

---

## `CameraDriver` (ABC)

Defined in `_abc.py`. Every driver implements this interface.

```python
class CameraDriver(ABC):

    def connect(self, info: CameraInfo) -> None:
        """Open a session with the camera identified by *info*."""

    def disconnect(self) -> None:
        """Close the session and release resources. Safe to call when not connected."""

    def capture_image(self, save_to: pathlib.Path) -> CaptureResult:
        """Trigger shutter and save the full-resolution image to *save_to*.

        Raises CaptureError on failure.
        """

    def capture_preview(self) -> PreviewFrame:
        """Return a single JPEG frame from the live viewfinder.

        Raises PreviewError on failure.
        """

    def get_config(self) -> dict[str, Any]:
        """Return the current camera configuration as a flat dict.

        Keys use dotted notation: "imgsettings.iso", "capturesettings.shutterspeed", etc.
        """

    def set_config(self, key: str, value: Any) -> None:
        """Set a single configuration value.

        Raises ConfigError for unknown keys or invalid values.
        """

    @property
    def is_connected(self) -> bool: ...

    @property
    def info(self) -> CameraInfo | None: ...
```

---

## `CameraManager`

Defined in `_manager.py`. High-level facade used by the app.

```python
manager = CameraManager()

# Discover connected cameras across all available backends
cameras: list[CameraInfo] = manager.detect_cameras()

# Open the first available camera (auto-selects backend)
driver: CameraDriver = manager.open()

# Or open a specific camera
driver = manager.open(cameras[0])

# Reconnect after USB disconnect
manager.reconnect(retries=5, delay=2.0)

# Release
manager.close()
```

**Backend selection order:**
1. If `info.backend` is specified → use that driver.
2. On Windows → try `EdsdkDriver` first, fall back to `GPhoto2Driver`.
3. On Linux/macOS → use `GPhoto2Driver`.
4. If neither is available → raise `BackendNotAvailableError`.
5. `DummyDriver` is selected only when `--camera dummy` is passed explicitly.

---

## `PreviewStream`

Defined in `_preview.py`. Calls `driver.capture_preview()` in a loop on a daemon thread, rate-limited to `target_fps`.

```python
stream = PreviewStream(driver, target_fps=15.0)

def on_frame(frame: PreviewFrame) -> None:
    # Called on the worker thread — marshal to UI thread yourself
    ...

def on_error(exc: Exception) -> None:
    # Called on the worker thread on unrecoverable error
    ...

stream.start(on_frame, on_error)

# Later
stream.stop()

# Actual measured FPS
print(stream.actual_fps)
```

**Important:** `on_frame` is called on the worker thread. The application is responsible for marshalling frames to the Qt main thread (see [Threading](threading.md)).

---

## Data Types

### `CameraInfo`

```python
@dataclass(frozen=True)
class CameraInfo:
    name: str            # Human-readable model name, e.g. "Canon EOS R5"
    port: str            # Port path, e.g. "USB:001,002" or ""
    backend: CameraBackend
```

### `PreviewFrame`

```python
@dataclass(frozen=True)
class PreviewFrame:
    data: bytes          # Raw JPEG bytes
    width: int           # Pixel width (0 if unknown)
    height: int          # Pixel height (0 if unknown)
```

### `CaptureResult`

```python
@dataclass(frozen=True)
class CaptureResult:
    path: pathlib.Path        # Where the file was saved on disk
    format: ImageFormat       # JPEG or RAW
    camera_filename: str      # Original filename on camera storage
```

---

## Error Hierarchy

```
CameraError
├── BackendNotAvailableError   # Driver/SDK not installed or not loadable
├── CameraConnectionError      # Camera not found, session error, USB disconnect
├── CaptureError               # Shutter/download failure
├── PreviewError               # EVF stream failure
└── ConfigError                # Unknown property key or invalid value
```

All errors are defined in `_errors.py` and importable from `photobooth_camera`.

---

## Installation

```bash
# Minimal (DummyDriver only — no camera hardware needed)
pip install -e "camera-lib/[dummy]"

# Linux / Raspberry Pi (gphoto2 backend)
pip install -e "camera-lib/[gphoto2]"

# Windows (EDSDK — requires Canon EDSDK.dll separately)
pip install -e "camera-lib/[edsdk]"

# All optional extras + dev tools
pip install -e "camera-lib/[gphoto2,dummy,edsdk,dev]"
```

The `gphoto2` Python package requires `libgphoto2` to be installed at the system level:

```bash
# Debian / Ubuntu / Raspberry Pi OS
sudo apt install libgphoto2-dev

# Fedora
sudo dnf install libgphoto2-devel
```
