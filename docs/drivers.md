# Camera Drivers

## Driver Overview

| Driver | Module | Platform | Requires |
|---|---|---|---|
| `GPhoto2Driver` | `drivers/_gphoto2.py` | Linux, Raspberry Pi | `gphoto2` package + `libgphoto2` |
| `EdsdkDriver` | `drivers/_edsdk.py` | Windows | Canon EDSDK.dll |
| `DummyDriver` | `drivers/_dummy.py` | Any | `Pillow` |

---

## GPhoto2Driver

**File:** `camera-lib/src/photobooth_camera/drivers/_gphoto2.py`

Wraps the `gphoto2` Python bindings, which in turn call `libgphoto2`. Supports over 2000 cameras (Canon, Nikon, Sony, and others) that implement PTP/MTP.

### How It Works

- `list_cameras()` — uses `CameraAbilitiesList.detect()` to discover all connected USB cameras.
- `connect(info)` — creates a `gp.Camera`, looks up the port in `PortInfoList`, and calls `camera.init()`.
- `capture_preview()` — calls `camera.capture_preview()` which returns a JPEG from the camera's EVF/live-view stream. Dimensions are parsed from the JPEG SOF marker via `jpeg_dimensions()`.
- `capture_image(save_to)` — triggers `GP_CAPTURE_IMAGE`, downloads the file via `camera.file_get()` and saves it with `camera_file.save()`.
- `get_config()` / `set_config()` — uses gphoto2's widget tree, flattened to dotted keys by `_flatten_config()`.

### Error Recovery

```python
# GPhoto2 error codes indicating USB disconnect
_GP_ERROR_IO = -7
_GP_ERROR_IO_USB_FIND = -52
_GP_ERROR_CAMERA_NOT_FOUND = -105
```

When `capture_preview()` receives a disconnect error, it calls `_handle_disconnect()` to clean up state and raises `CameraConnectionError`. The `reconnect(retries, delay)` method repeatedly calls `disconnect()` + `connect()` until the camera reappears or the retry budget is exhausted.

### Config Keys (gphoto2)

Config keys are camera-model-specific. Common examples:

| Key | Description |
|---|---|
| `imgsettings.iso` | ISO speed |
| `capturesettings.shutterspeed` | Shutter speed |
| `capturesettings.aperture` | Aperture / f-stop |
| `capturesettings.imageformat` | JPEG quality / RAW format |
| `actions.eosremoterelease` | Remote shutter trigger |

Use `driver.get_config()` to enumerate all keys supported by a connected camera.

---

## EdsdkDriver

**File:** `camera-lib/src/photobooth_camera/drivers/_edsdk.py`

Wraps Canon's official EDSDK (EOS Digital SDK) via `ctypes`. Provides the most reliable Windows support for Canon EOS cameras.

### Thread Model

EDSDK has a strict **single-thread affinity** requirement: all SDK calls must be made from the same thread that called `EdsInitializeSDK()`. The driver enforces this with `_EdsdkThread`:

```
Caller thread              _EdsdkThread (daemon)
─────────────              ─────────────────────
driver.capture_preview()   loop:
  submit(fn)  ─────────►     EdsGetEvent()   # 10 ms event pump
    Future.result(timeout)   fn()  ◄─────────  dequeue + execute
                  ◄──────    future.set_result(...)
```

`submit(fn, timeout=15.0)` wraps the callable in a `concurrent.futures.Future` and puts it on a `queue.Queue`. The thread dequeues and calls it, then sets the result. The caller blocks on `Future.result()`.

### DLL Loading

The driver searches for `EDSDK.dll` in these locations (first match wins):

1. `EDSDK.dll` — system PATH
2. `C:\Program Files\Canon\EOS SDK\DLL\EDSDK.dll` — default SDK install

If neither is found, `_load_dll()` raises `BackendNotAvailableError`.

### Live Preview (EVF)

Live view uses the Electronic View Finder (EVF) stream:

1. `EdsSetPropertyData(camera, kEdsPropID_Evf_OutputDevice, ..., kEdsEvfOutputDevice_PC)` — directs EVF output to PC.
2. `EdsCreateMemoryStream(0)` — allocate a buffer.
3. `EdsCreateEvfImageRef(stream)` — create EVF image reference.
4. `EdsDownloadEvfImage(camera, evf_ref)` — fill the buffer with current JPEG frame.
5. `EdsGetLength` + `EdsRead` — copy bytes out of the stream.
6. EVF is stopped by clearing `kEdsEvfOutputDevice_PC` from the output device bitmask.

### Image Capture

Capture is event-driven rather than synchronous:

1. `EdsSendCommand(camera, kEdsCameraCommand_TakePicture)` — trigger shutter.
2. EDSDK fires `kEdsObjectEvent_DirItemCreated` callback on the SDK thread when the image is ready.
3. The `_on_object_event` callback calls `_download_dir_item()` which runs `EdsDownload` + `EdsDownloadComplete`.
4. A `threading.Event` (`_dl_event`) is set to unblock the `capture_image()` caller.

### CFUNCTYPE Callback GC Protection

Python's garbage collector can collect `CFUNCTYPE` instances if no Python reference is held. All three callback factories are stored as attributes:

```python
dll._ObjCb  = WINFUNCTYPE(c_uint32, c_uint32, c_void_p, c_void_p)
dll._StatCb = WINFUNCTYPE(c_uint32, c_uint32, c_uint32, c_void_p)
dll._PropCb = WINFUNCTYPE(c_uint32, c_uint32, c_uint32, c_uint32, c_void_p)

self._obj_cb  = dll._ObjCb(self._on_object_event)
self._stat_cb = dll._StatCb(self._on_state_event)
self._prop_cb = dll._PropCb(self._on_property_event)
```

### Config Keys (EDSDK)

The EDSDK driver maps dotted config keys to EDSDK property IDs:

| Key | EDSDK Property | Size |
|---|---|---|
| `imgsettings.iso` | `kEdsPropID_ISOSpeed` | 4 bytes |
| `capturesettings.shutterspeed` | `kEdsPropID_Tv` | 4 bytes |
| `capturesettings.aperture` | `kEdsPropID_Av` | 4 bytes |
| `imgsettings.imageformat` | `kEdsPropID_ImageQuality` | 4 bytes |

Unknown keys raise `ConfigError("Unknown config key: ...")`.

---

## DummyDriver

**File:** `camera-lib/src/photobooth_camera/drivers/_dummy.py`

Generates synthetic JPEG frames using Pillow. Requires no hardware and no SDK. Used for:

- Development without a camera attached.
- All automated tests.
- CI/CD pipelines.

### Frame Generation

Each call to `capture_preview()` draws a new frame:

- Background color cycles through HSV hue over time (creates a slowly rotating color wheel effect).
- White crosshair centered on frame.
- Frame counter text in the top-left corner.
- Default resolution: 1280×720 at JPEG quality 85.

`capture_image()` generates a higher-resolution (4000×3000) JPEG and saves it to `save_to`.

### Configuration

```python
DummyDriver(
    width=1280,
    height=720,
    fps=15.0,         # simulated frame rate in capture_preview()
    latency=0.0,      # extra sleep to simulate slow cameras
)
```
