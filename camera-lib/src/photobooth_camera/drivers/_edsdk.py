"""Canon EDSDK driver for Windows.

Requirements
------------
* EDSDK.dll (64-bit) from the Canon Developer Program — not freely redistributable.
  Place it in one of:
    - The application working directory
    - C:/Program Files/Canon/EOS SDK/DLL/
    - Any directory on the system PATH
* Windows 10/11, 64-bit Python 3.10+

Thread model
------------
EDSDK requires **all SDK calls** to originate from the same thread that called
EdsInitializeSDK(), and EdsGetEvent() must be called periodically to deliver
callbacks.  This driver runs a dedicated ``_EdsdkThread`` that:

  1. Loads the DLL and calls EdsInitializeSDK().
  2. Loops: dequeues submitted callables, executes them, then calls EdsGetEvent().
  3. On stop: calls EdsTerminateSDK() and exits.

Every public CameraDriver method submits a closure to the queue via
``_EdsdkThread.submit()`` and blocks until the result is ready.

Live view (EVF)
---------------
Live view frames are JPEG images retrieved by:
  EdsCreateMemoryStream → EdsCreateEvfImageRef → EdsDownloadEvfImage → EdsRead

Image capture
-------------
Capture is triggered with EdsSendCommand(kEdsCameraCommand_TakePicture).
The file arrives asynchronously via the kEdsObjectEvent_DirItemCreated callback,
which downloads it to the host path and signals a threading.Event.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import pathlib
import queue
import sys
import threading
import time
from concurrent.futures import Future
from typing import Any, Callable

from .._abc import CameraDriver
from .._enums import CameraBackend, ImageFormat
from .._errors import (
    BackendNotAvailableError,
    CameraConnectionError,
    CaptureError,
    ConfigError,
    PreviewError,
)
from .._types import CameraInfo, CaptureResult, PreviewFrame

# ---------------------------------------------------------------------------
# EDSDK error codes
# ---------------------------------------------------------------------------
EDS_ERR_OK = 0x00000000
EDS_ERR_UNIMPLEMENTED = 0x00000001
EDS_ERR_INTERNAL_ERROR = 0x00000002
EDS_ERR_MEM_ALLOC_FAILED = 0x00000003
EDS_ERR_OPERATION_CANCELLED = 0x00000005
EDS_ERR_INCOMPATIBLE_VERSION = 0x00000006
EDS_ERR_NOT_SUPPORTED = 0x00000007
EDS_ERR_INVALID_HANDLE = 0x00000040
EDS_ERR_INVALID_PARAM = 0x00000042
EDS_ERR_INVALID_FN_CALL = 0x00000046
EDS_ERR_WAIT_TIMEOUT_ERROR = 0x00000049
EDS_ERR_SESSION_NOT_OPEN = 0x00002003
EDS_ERR_INCOMPLETE_TRANSFER = 0x00002007
EDS_ERR_DEVICE_BUSY = 0x00000A00
EDS_ERR_OBJECT_NOTREADY = 0x0000200C

# ---------------------------------------------------------------------------
# Property IDs
# ---------------------------------------------------------------------------
kEdsPropID_SaveTo               = 0x0000000B
kEdsPropID_BatteryLevel         = 0x00000010
kEdsPropID_AEMode               = 0x00000400
kEdsPropID_DriveMode            = 0x00000401
kEdsPropID_ISOSpeed             = 0x00000402
kEdsPropID_MeteringMode         = 0x00000403
kEdsPropID_AFMode               = 0x00000404
kEdsPropID_Av                   = 0x00000405
kEdsPropID_Tv                   = 0x00000406
kEdsPropID_ExposureCompensation = 0x00000407
kEdsPropID_AvailableShots       = 0x0000040A
kEdsPropID_LensName             = 0x00000410
kEdsPropID_ImageQuality         = 0x00000100
kEdsPropID_WhiteBalance         = 0x00000106
kEdsPropID_Evf_Mode             = 0x00000500
kEdsPropID_Evf_OutputDevice     = 0x00000501
kEdsPropID_Evf_Zoom             = 0x00000502
kEdsPropID_Evf_DepthOfFieldPreview = 0x00000507

# Save destinations
kEdsSaveTo_Camera = 1
kEdsSaveTo_Host   = 2
kEdsSaveTo_Both   = 3

# EVF output devices
kEdsEvfOutputDevice_TFT  = 0x00000001  # Camera LCD
kEdsEvfOutputDevice_PC   = 0x00000002  # Live view to PC

# Camera commands
kEdsCameraCommand_TakePicture        = 0x00000000
kEdsCameraCommand_ExtendShutDownTimer= 0x00000001
kEdsCameraCommand_PressShutterButton = 0x00000004
kEdsCameraCommand_DoEvfAf            = 0x00000103

kEdsShutterButton_OFF               = 0x00000000
kEdsShutterButton_Halfway           = 0x00000001
kEdsShutterButton_Completely        = 0x00000003

# Object events
kEdsObjectEvent_All          = 0x000000FF
kEdsObjectEvent_DirItemCreated = 0x00000202
kEdsObjectEvent_DirItemRemoved = 0x00000203

# State events
kEdsStateEvent_All           = 0x000000FF
kEdsStateEvent_Shutdown      = 0x00000001
kEdsStateEvent_WillSoonShutDown = 0x00000701
kEdsStateEvent_CaptureError  = 0x00000720

# Property events
kEdsPropertyEvent_All              = 0x000000FF
kEdsPropertyEvent_PropertyChanged  = 0x00000100

# Seek origins
kEdsSeek_Cur   = 0
kEdsSeek_Begin = 1
kEdsSeek_End   = 2

# File access / creation
kEdsAccess_ReadWrite                         = 2
kEdsFileCreateDisposition_CreateAlways       = 1

# ---------------------------------------------------------------------------
# EDSDK structures
# ---------------------------------------------------------------------------

class _EdsDeviceInfo(ctypes.Structure):
    _fields_ = [
        ("szPortName",         ctypes.c_char * 256),
        ("szDeviceDescription",ctypes.c_char * 256),
        ("deviceSubType",      ctypes.c_uint32),
        ("reserved",           ctypes.c_uint32),
    ]


class _EdsDirectoryItemInfo(ctypes.Structure):
    _fields_ = [
        ("size",       ctypes.c_uint64),
        ("isFolder",   ctypes.c_int32),
        ("groupID",    ctypes.c_uint32),
        ("option",     ctypes.c_uint32),
        ("szFileName", ctypes.c_char * 256),
        ("format",     ctypes.c_uint32),
        ("dateTime",   ctypes.c_uint32),
    ]


class _EdsCapacity(ctypes.Structure):
    _fields_ = [
        ("numberOfFreeClusters", ctypes.c_int32),
        ("bytesPerSector",       ctypes.c_int32),
        ("reset",                ctypes.c_int32),
    ]


# ---------------------------------------------------------------------------
# DLL search paths
# ---------------------------------------------------------------------------
_DLL_CANDIDATES = [
    "EDSDK.dll",
    r"C:\Program Files\Canon\EOS SDK\DLL\EDSDK.dll",
    r"C:\Program Files (x86)\Canon\EOS SDK\DLL\EDSDK.dll",
]


def _load_dll() -> ctypes.CDLL:
    """Find and load EDSDK.dll. Raises BackendNotAvailableError if not found."""
    for candidate in _DLL_CANDIDATES:
        try:
            dll = ctypes.CDLL(candidate)
            if not hasattr(dll, "EdsInitializeSDK"):
                continue
            return dll
        except OSError:
            continue
    raise BackendNotAvailableError(
        "EDSDK.dll not found.\n"
        "Download the Canon EOS SDK from https://developercommunity.usa.canon.com\n"
        "and place EDSDK.dll in the application directory or "
        "C:\\Program Files\\Canon\\EOS SDK\\DLL\\"
    )


def _configure_dll(dll: ctypes.CDLL) -> None:
    """Attach argtypes/restype to every function we use."""
    REF   = ctypes.c_void_p
    REF_P = ctypes.POINTER(ctypes.c_void_p)
    U32   = ctypes.c_uint32
    U32_P = ctypes.POINTER(ctypes.c_uint32)
    I32   = ctypes.c_int32
    U64   = ctypes.c_uint64
    U64_P = ctypes.POINTER(ctypes.c_uint64)

    # --- Lifecycle ---
    dll.EdsInitializeSDK.restype  = U32
    dll.EdsInitializeSDK.argtypes = []
    dll.EdsTerminateSDK.restype   = U32
    dll.EdsTerminateSDK.argtypes  = []
    dll.EdsRelease.restype        = U32
    dll.EdsRelease.argtypes       = [REF]
    dll.EdsGetEvent.restype       = U32
    dll.EdsGetEvent.argtypes      = []

    # --- Camera list ---
    dll.EdsGetCameraList.restype  = U32
    dll.EdsGetCameraList.argtypes = [REF_P]
    dll.EdsGetChildCount.restype  = U32
    dll.EdsGetChildCount.argtypes = [REF, U32_P]
    dll.EdsGetChildAtIndex.restype  = U32
    dll.EdsGetChildAtIndex.argtypes = [REF, I32, REF_P]
    dll.EdsGetDeviceInfo.restype  = U32
    dll.EdsGetDeviceInfo.argtypes = [REF, ctypes.POINTER(_EdsDeviceInfo)]

    # --- Session ---
    dll.EdsOpenSession.restype  = U32
    dll.EdsOpenSession.argtypes = [REF]
    dll.EdsCloseSession.restype = U32
    dll.EdsCloseSession.argtypes= [REF]

    # --- Properties ---
    dll.EdsGetPropertyData.restype  = U32
    dll.EdsGetPropertyData.argtypes = [REF, U32, I32, U32, ctypes.c_void_p]
    dll.EdsSetPropertyData.restype  = U32
    dll.EdsSetPropertyData.argtypes = [REF, U32, I32, U32, ctypes.c_void_p]

    # --- Commands ---
    dll.EdsSendCommand.restype  = U32
    dll.EdsSendCommand.argtypes = [REF, U32, I32]

    # --- Event handlers ---
    ObjCb   = ctypes.CFUNCTYPE(U32, U32, REF, ctypes.c_void_p)
    StatCb  = ctypes.CFUNCTYPE(U32, U32, U32, ctypes.c_void_p)
    PropCb  = ctypes.CFUNCTYPE(U32, U32, U32, I32, ctypes.c_void_p)
    dll.EdsSetObjectEventHandler.restype  = U32
    dll.EdsSetObjectEventHandler.argtypes = [REF, U32, ObjCb, ctypes.c_void_p]
    dll.EdsSetCameraStateEventHandler.restype  = U32
    dll.EdsSetCameraStateEventHandler.argtypes = [REF, U32, StatCb, ctypes.c_void_p]
    dll.EdsSetPropertyEventHandler.restype  = U32
    dll.EdsSetPropertyEventHandler.argtypes = [REF, U32, PropCb, ctypes.c_void_p]
    # Keep callback types alive so GC doesn't collect the function pointers
    dll._ObjCb  = ObjCb
    dll._StatCb = StatCb
    dll._PropCb = PropCb

    # --- Streams ---
    dll.EdsCreateMemoryStream.restype  = U32
    dll.EdsCreateMemoryStream.argtypes = [U64, REF_P]
    dll.EdsCreateFileStream.restype    = U32
    dll.EdsCreateFileStream.argtypes   = [ctypes.c_char_p, U32, U32, REF_P]
    dll.EdsGetLength.restype           = U32
    dll.EdsGetLength.argtypes          = [REF, U64_P]
    dll.EdsRead.restype                = U32
    dll.EdsRead.argtypes               = [REF, U64, ctypes.c_void_p, U64_P]
    dll.EdsSeek.restype                = U32
    dll.EdsSeek.argtypes               = [REF, I32, U32]

    # --- EVF (live view) ---
    dll.EdsCreateEvfImageRef.restype  = U32
    dll.EdsCreateEvfImageRef.argtypes = [REF, REF_P]
    dll.EdsDownloadEvfImage.restype   = U32
    dll.EdsDownloadEvfImage.argtypes  = [REF, REF]

    # --- Directory item (file download) ---
    dll.EdsGetDirectoryItemInfo.restype  = U32
    dll.EdsGetDirectoryItemInfo.argtypes = [REF, ctypes.POINTER(_EdsDirectoryItemInfo)]
    dll.EdsDownload.restype              = U32
    dll.EdsDownload.argtypes             = [REF, U64, REF]
    dll.EdsDownloadComplete.restype      = U32
    dll.EdsDownloadComplete.argtypes     = [REF]
    dll.EdsDownloadCancel.restype        = U32
    dll.EdsDownloadCancel.argtypes       = [REF]
    dll.EdsSetCapacity.restype           = U32
    dll.EdsSetCapacity.argtypes          = [REF, _EdsCapacity]


# ---------------------------------------------------------------------------
# Config key → (property_id, byte_size) mapping
# ---------------------------------------------------------------------------
_PROP_MAP: dict[str, tuple[int, int]] = {
    "imgsettings.iso":                    (kEdsPropID_ISOSpeed,             4),
    "capturesettings.av":                 (kEdsPropID_Av,                   4),
    "capturesettings.tv":                 (kEdsPropID_Tv,                   4),
    "capturesettings.exposurecompensation":(kEdsPropID_ExposureCompensation, 4),
    "imgsettings.imagequality":           (kEdsPropID_ImageQuality,         4),
    "capturesettings.whitebalance":       (kEdsPropID_WhiteBalance,         4),
    "capturesettings.meteringmode":       (kEdsPropID_MeteringMode,         4),
    "capturesettings.drivemode":          (kEdsPropID_DriveMode,            4),
    "capturesettings.aemode":             (kEdsPropID_AEMode,               4),
    "status.availableshots":              (kEdsPropID_AvailableShots,       4),
    "status.batterylevel":                (kEdsPropID_BatteryLevel,         4),
}


def _edsdk_err(err: int) -> str:
    return f"EDSDK error 0x{err:08X}"


# ---------------------------------------------------------------------------
# Dedicated EDSDK thread
# ---------------------------------------------------------------------------

class _EdsdkThread(threading.Thread):
    """All SDK calls must originate here.  Callers use submit() to dispatch."""

    def __init__(self, dll: ctypes.CDLL) -> None:
        super().__init__(name="edsdk-thread", daemon=True)
        self._dll = dll
        self._q: queue.Queue[tuple[Callable[[], Any], Future[Any]] | None] = queue.Queue()

        # SDK state (only accessed from within this thread)
        self._camera: ctypes.c_void_p = ctypes.c_void_p(None)
        self._session_open = False
        self._evf_active   = False

        # Download synchronisation (set/read from multiple threads)
        self._dl_event  = threading.Event()
        self._dl_path:  pathlib.Path | None = None
        self._dl_error: Exception | None    = None

        # Callback objects — stored to prevent GC of function pointer
        self._obj_cb:  Any = None
        self._stat_cb: Any = None
        self._prop_cb: Any = None

        # Startup synchronisation
        self._ready      = threading.Event()
        self._init_error: Exception | None = None

    # ------------------------------------------------------------------
    # Public interface (called from any thread)
    # ------------------------------------------------------------------

    def submit(self, fn: Callable[[], Any], timeout: float = 15.0) -> Any:
        """Submit *fn* to the EDSDK thread and block until it returns."""
        future: Future[Any] = Future()
        self._q.put((fn, future))
        return future.result(timeout=timeout)

    def stop(self) -> None:
        self._q.put(None)
        self.join(timeout=5.0)

    # ------------------------------------------------------------------
    # Thread body
    # ------------------------------------------------------------------

    def run(self) -> None:
        try:
            err = self._dll.EdsInitializeSDK()
            if err != EDS_ERR_OK:
                raise CameraConnectionError(
                    f"EdsInitializeSDK failed: {_edsdk_err(err)}"
                )
        except Exception as exc:
            self._init_error = exc
            self._ready.set()
            return

        self._ready.set()

        while True:
            try:
                item = self._q.get(timeout=0.01)
                if item is None:
                    break  # stop signal
                fn, future = item
                try:
                    future.set_result(fn())
                except Exception as exc:
                    future.set_exception(exc)
            except queue.Empty:
                pass

            self._dll.EdsGetEvent()

        # Clean up open session/EVF before terminating
        if self._evf_active:
            self._do_evf_stop()
        if self._session_open and self._camera.value:
            self._dll.EdsCloseSession(self._camera)
        if self._camera.value:
            self._dll.EdsRelease(self._camera)

        self._dll.EdsTerminateSDK()

    # ------------------------------------------------------------------
    # _do_* methods — run on the EDSDK thread via submit()
    # ------------------------------------------------------------------

    def _do_list_cameras(self) -> list[CameraInfo]:
        cam_list = ctypes.c_void_p(None)
        err = self._dll.EdsGetCameraList(ctypes.byref(cam_list))
        if err != EDS_ERR_OK:
            raise CameraConnectionError(f"EdsGetCameraList: {_edsdk_err(err)}")
        try:
            count = ctypes.c_uint32(0)
            self._dll.EdsGetChildCount(cam_list, ctypes.byref(count))
            cameras: list[CameraInfo] = []
            for i in range(count.value):
                cam_ref = ctypes.c_void_p(None)
                self._dll.EdsGetChildAtIndex(cam_list, i, ctypes.byref(cam_ref))
                info = _EdsDeviceInfo()
                self._dll.EdsGetDeviceInfo(cam_ref, ctypes.byref(info))
                cameras.append(CameraInfo(
                    name=info.szDeviceDescription.decode("utf-8", errors="replace"),
                    port=info.szPortName.decode("utf-8", errors="replace"),
                    backend=CameraBackend.EDSDK,
                ))
                self._dll.EdsRelease(cam_ref)
            return cameras
        finally:
            self._dll.EdsRelease(cam_list)

    def _do_connect(self, port: str) -> str:
        """Open a session with the camera at *port*. Returns model name."""
        cam_list = ctypes.c_void_p(None)
        err = self._dll.EdsGetCameraList(ctypes.byref(cam_list))
        if err != EDS_ERR_OK:
            raise CameraConnectionError(f"EdsGetCameraList: {_edsdk_err(err)}")

        try:
            count = ctypes.c_uint32(0)
            self._dll.EdsGetChildCount(cam_list, ctypes.byref(count))
            for i in range(count.value):
                cam_ref = ctypes.c_void_p(None)
                self._dll.EdsGetChildAtIndex(cam_list, i, ctypes.byref(cam_ref))
                di = _EdsDeviceInfo()
                self._dll.EdsGetDeviceInfo(cam_ref, ctypes.byref(di))
                if di.szPortName.decode() == port or port == "":
                    err = self._dll.EdsOpenSession(cam_ref)
                    if err != EDS_ERR_OK:
                        self._dll.EdsRelease(cam_ref)
                        raise CameraConnectionError(
                            f"EdsOpenSession: {_edsdk_err(err)}"
                        )
                    self._camera = cam_ref
                    self._session_open = True
                    self._register_handlers()
                    return di.szDeviceDescription.decode("utf-8", errors="replace")
                self._dll.EdsRelease(cam_ref)
        finally:
            self._dll.EdsRelease(cam_list)

        raise CameraConnectionError(f"Camera not found at port {port!r}")

    def _do_disconnect(self) -> None:
        if self._evf_active:
            self._do_evf_stop()
        if self._session_open and self._camera.value:
            self._dll.EdsCloseSession(self._camera)
            self._session_open = False
        if self._camera.value:
            self._dll.EdsRelease(self._camera)
            self._camera = ctypes.c_void_p(None)

    def _do_evf_start(self) -> None:
        """Enable live view and route output to PC."""
        evf_mode = ctypes.c_uint32(1)
        err = self._dll.EdsSetPropertyData(
            self._camera, kEdsPropID_Evf_Mode, 0, 4, ctypes.byref(evf_mode)
        )
        if err != EDS_ERR_OK:
            raise PreviewError(f"Failed to enable EVF mode: {_edsdk_err(err)}")

        out_dev = ctypes.c_uint32(kEdsEvfOutputDevice_PC)
        err = self._dll.EdsSetPropertyData(
            self._camera, kEdsPropID_Evf_OutputDevice, 0, 4, ctypes.byref(out_dev)
        )
        if err != EDS_ERR_OK:
            raise PreviewError(f"Failed to set EVF output device: {_edsdk_err(err)}")

        self._evf_active = True

    def _do_evf_stop(self) -> None:
        """Route EVF back to the camera LCD and disable PC live view."""
        if not self._evf_active:
            return
        out_dev = ctypes.c_uint32(kEdsEvfOutputDevice_TFT)
        self._dll.EdsSetPropertyData(
            self._camera, kEdsPropID_Evf_OutputDevice, 0, 4, ctypes.byref(out_dev)
        )
        evf_mode = ctypes.c_uint32(0)
        self._dll.EdsSetPropertyData(
            self._camera, kEdsPropID_Evf_Mode, 0, 4, ctypes.byref(evf_mode)
        )
        self._evf_active = False

    def _do_capture_preview(self) -> bytes:
        """Return one JPEG preview frame from the EVF stream."""
        if not self._evf_active:
            self._do_evf_start()

        stream = ctypes.c_void_p(None)
        err = self._dll.EdsCreateMemoryStream(0, ctypes.byref(stream))
        if err != EDS_ERR_OK:
            raise PreviewError(f"EdsCreateMemoryStream: {_edsdk_err(err)}")
        try:
            evf_img = ctypes.c_void_p(None)
            err = self._dll.EdsCreateEvfImageRef(stream, ctypes.byref(evf_img))
            if err != EDS_ERR_OK:
                raise PreviewError(f"EdsCreateEvfImageRef: {_edsdk_err(err)}")
            try:
                err = self._dll.EdsDownloadEvfImage(self._camera, evf_img)
                if err == EDS_ERR_OBJECT_NOTREADY:
                    raise PreviewError("EVF image not ready — camera may still be starting live view")
                if err != EDS_ERR_OK:
                    raise PreviewError(f"EdsDownloadEvfImage: {_edsdk_err(err)}")
            finally:
                self._dll.EdsRelease(evf_img)

            # Rewind stream and read JPEG bytes
            length = ctypes.c_uint64(0)
            self._dll.EdsGetLength(stream, ctypes.byref(length))
            self._dll.EdsSeek(stream, 0, kEdsSeek_Begin)
            buf = (ctypes.c_char * length.value)()
            read = ctypes.c_uint64(0)
            self._dll.EdsRead(stream, length.value, buf, ctypes.byref(read))
            return bytes(buf[: read.value])
        finally:
            self._dll.EdsRelease(stream)

    def _do_capture_image(self, save_to: pathlib.Path) -> str:
        """Trigger capture and download the image to *save_to*. Returns camera filename."""
        # Host-save setup
        save_dest = ctypes.c_uint32(kEdsSaveTo_Host)
        err = self._dll.EdsSetPropertyData(
            self._camera, kEdsPropID_SaveTo, 0, 4, ctypes.byref(save_dest)
        )
        if err != EDS_ERR_OK:
            raise CaptureError(f"EdsSetPropertyData(SaveTo): {_edsdk_err(err)}")

        capacity = _EdsCapacity(0x7FFFFFFF, 0x1000, 1)
        self._dll.EdsSetCapacity(self._camera, capacity)

        # Arm the download event
        self._dl_event.clear()
        self._dl_path   = save_to
        self._dl_error  = None
        self._dl_filename = ""

        err = self._dll.EdsSendCommand(
            self._camera, kEdsCameraCommand_TakePicture, 0
        )
        if err != EDS_ERR_OK:
            raise CaptureError(f"EdsSendCommand(TakePicture): {_edsdk_err(err)}")

        # Wait for DirItemCreated callback to complete the download
        if not self._dl_event.wait(timeout=30.0):
            raise CaptureError("Capture timed out waiting for image download")

        if self._dl_error is not None:
            raise self._dl_error

        return self._dl_filename

    def _do_get_property_u32(self, prop_id: int) -> int:
        val = ctypes.c_uint32(0)
        err = self._dll.EdsGetPropertyData(
            self._camera, prop_id, 0, 4, ctypes.byref(val)
        )
        if err != EDS_ERR_OK:
            raise ConfigError(f"EdsGetPropertyData(0x{prop_id:08X}): {_edsdk_err(err)}")
        return val.value

    def _do_set_property_u32(self, prop_id: int, value: int) -> None:
        val = ctypes.c_uint32(value)
        err = self._dll.EdsSetPropertyData(
            self._camera, prop_id, 0, 4, ctypes.byref(val)
        )
        if err != EDS_ERR_OK:
            raise ConfigError(
                f"EdsSetPropertyData(0x{prop_id:08X}={value}): {_edsdk_err(err)}"
            )

    # ------------------------------------------------------------------
    # Event callbacks — called on this thread by EdsGetEvent()
    # ------------------------------------------------------------------

    def _register_handlers(self) -> None:
        # Object events (file created → download)
        self._obj_cb = self._dll._ObjCb(self._on_object_event)
        self._dll.EdsSetObjectEventHandler(
            self._camera, kEdsObjectEvent_All, self._obj_cb, None
        )
        # State events (shutdown, capture error)
        self._stat_cb = self._dll._StatCb(self._on_state_event)
        self._dll.EdsSetCameraStateEventHandler(
            self._camera, kEdsStateEvent_All, self._stat_cb, None
        )
        # Property events (no-op, just acknowledge)
        self._prop_cb = self._dll._PropCb(self._on_property_event)
        self._dll.EdsSetPropertyEventHandler(
            self._camera, kEdsPropertyEvent_All, self._prop_cb, None
        )

    def _on_object_event(
        self,
        event: int,
        obj: ctypes.c_void_p,
        context: ctypes.c_void_p,
    ) -> int:
        """Called when an object event fires (file created on camera)."""
        if event == kEdsObjectEvent_DirItemCreated:
            self._download_dir_item(obj)
        elif obj:
            self._dll.EdsRelease(obj)
        return EDS_ERR_OK

    def _download_dir_item(self, item: ctypes.c_void_p) -> None:
        """Download the newly created item to the pre-set _dl_path."""
        try:
            item_info = _EdsDirectoryItemInfo()
            err = self._dll.EdsGetDirectoryItemInfo(item, ctypes.byref(item_info))
            if err != EDS_ERR_OK:
                raise CaptureError(f"EdsGetDirectoryItemInfo: {_edsdk_err(err)}")

            camera_filename = item_info.szFileName.decode("utf-8", errors="replace")

            if self._dl_path is None:
                # No download pending — just cancel
                self._dll.EdsDownloadCancel(item)
                self._dll.EdsRelease(item)
                return

            save_to = self._dl_path
            save_to.parent.mkdir(parents=True, exist_ok=True)

            stream = ctypes.c_void_p(None)
            err = self._dll.EdsCreateFileStream(
                str(save_to).encode(),
                kEdsFileCreateDisposition_CreateAlways,
                kEdsAccess_ReadWrite,
                ctypes.byref(stream),
            )
            if err != EDS_ERR_OK:
                self._dll.EdsDownloadCancel(item)
                self._dll.EdsRelease(item)
                raise CaptureError(f"EdsCreateFileStream: {_edsdk_err(err)}")

            try:
                err = self._dll.EdsDownload(item, item_info.size, stream)
                if err != EDS_ERR_OK:
                    raise CaptureError(f"EdsDownload: {_edsdk_err(err)}")
                err = self._dll.EdsDownloadComplete(item)
                if err != EDS_ERR_OK:
                    raise CaptureError(f"EdsDownloadComplete: {_edsdk_err(err)}")
                self._dl_filename = camera_filename
            finally:
                self._dll.EdsRelease(stream)
                self._dll.EdsRelease(item)

        except Exception as exc:
            self._dl_error = exc
        finally:
            self._dl_event.set()

    def _on_state_event(
        self,
        event: int,
        param: int,
        context: ctypes.c_void_p,
    ) -> int:
        if event == kEdsStateEvent_WillSoonShutDown:
            # Reset the camera's auto-off timer
            self._dll.EdsSendCommand(
                self._camera, kEdsCameraCommand_ExtendShutDownTimer, 0
            )
        elif event == kEdsStateEvent_Shutdown:
            # Camera USB disconnected — mark session closed
            self._session_open = False
            self._evf_active   = False
        elif event == kEdsStateEvent_CaptureError:
            if not self._dl_event.is_set():
                self._dl_error = CaptureError(f"Camera capture error (state event 0x{param:08X})")
                self._dl_event.set()
        return EDS_ERR_OK

    def _on_property_event(
        self,
        event: int,
        prop_id: int,
        param: int,
        context: ctypes.c_void_p,
    ) -> int:
        return EDS_ERR_OK


# ---------------------------------------------------------------------------
# Public CameraDriver implementation
# ---------------------------------------------------------------------------

class EdsdkDriver(CameraDriver):
    """Canon EDSDK camera driver for Windows.

    Uses EDSDK.dll loaded at runtime via ctypes.  All SDK calls are
    dispatched to a dedicated background thread to satisfy EDSDK's thread-
    affinity requirement.

    Download EDSDK.dll from the Canon Developer Program and place it in the
    application directory or C:/Program Files/Canon/EOS SDK/DLL/.
    """

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise BackendNotAvailableError("Canon EDSDK is only available on Windows")

        try:
            dll = _load_dll()
            _configure_dll(dll)
        except BackendNotAvailableError:
            raise
        except Exception as exc:
            raise BackendNotAvailableError(f"Failed to load EDSDK.dll: {exc}") from exc

        self._thread = _EdsdkThread(dll)
        self._thread.start()

        # Wait for the SDK thread to initialise (or fail)
        if not self._thread._ready.wait(timeout=10.0):
            raise BackendNotAvailableError("EDSDK thread failed to start within 10 seconds")
        if self._thread._init_error is not None:
            raise BackendNotAvailableError(str(self._thread._init_error))

        self._info: CameraInfo | None = None

    # --- Detection --------------------------------------------------------

    def list_cameras(self) -> list[CameraInfo]:
        return self._thread.submit(self._thread._do_list_cameras)

    # --- CameraDriver protocol --------------------------------------------

    def connect(self, info: CameraInfo) -> None:
        try:
            model_name = self._thread.submit(
                lambda: self._thread._do_connect(info.port)
            )
        except Exception as exc:
            raise CameraConnectionError(str(exc)) from exc
        self._info = CameraInfo(
            name=model_name,
            port=info.port,
            backend=CameraBackend.EDSDK,
            serial=info.serial,
        )

    def disconnect(self) -> None:
        if not self._thread.is_alive():
            return
        try:
            self._thread.submit(self._thread._do_disconnect)
        except Exception:
            pass
        finally:
            self._info = None

    def capture_image(self, save_to: pathlib.Path) -> CaptureResult:
        self._require_connected()
        try:
            camera_filename = self._thread.submit(
                lambda: self._thread._do_capture_image(save_to),
                timeout=35.0,
            )
        except CaptureError:
            raise
        except Exception as exc:
            raise CaptureError(f"Capture failed: {exc}") from exc

        ext = pathlib.Path(camera_filename).suffix.lower()
        fmt = (
            ImageFormat.RAW
            if ext in (".cr2", ".cr3")
            else ImageFormat.JPEG
        )
        return CaptureResult(
            path=save_to,
            format=fmt,
            camera_filename=camera_filename,
        )

    def capture_preview(self) -> PreviewFrame:
        self._require_connected()
        try:
            jpeg_bytes = self._thread.submit(self._thread._do_capture_preview)
        except PreviewError:
            raise
        except Exception as exc:
            raise PreviewError(f"Preview failed: {exc}") from exc

        from ..util._image import jpeg_dimensions
        width, height = jpeg_dimensions(jpeg_bytes)

        return PreviewFrame(data=jpeg_bytes, width=width, height=height)

    def get_config(self) -> dict[str, Any]:
        self._require_connected()
        result: dict[str, Any] = {}
        for key, (prop_id, _size) in _PROP_MAP.items():
            try:
                result[key] = self._thread.submit(
                    lambda p=prop_id: self._thread._do_get_property_u32(p)
                )
            except ConfigError:
                pass  # Property not supported on this camera model
        return result

    def set_config(self, key: str, value: Any) -> None:
        self._require_connected()
        entry = _PROP_MAP.get(key)
        if entry is None:
            raise ConfigError(f"Unknown config key: {key!r}. Supported: {list(_PROP_MAP)}")
        prop_id, _ = entry
        try:
            self._thread.submit(
                lambda p=prop_id, v=int(value): self._thread._do_set_property_u32(p, v)
            )
        except ConfigError:
            raise
        except Exception as exc:
            raise ConfigError(str(exc)) from exc

    def reconnect(self, retries: int = 5, delay: float = 2.0) -> None:
        """Attempt to reconnect after a USB disconnect."""
        if self._info is None:
            raise CameraConnectionError("No previous connection to reconnect to")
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

    @property
    def is_connected(self) -> bool:
        return (
            self._info is not None
            and self._thread.is_alive()
            and self._thread._session_open
        )

    @property
    def info(self) -> CameraInfo | None:
        return self._info

    def __del__(self) -> None:
        try:
            if self._thread.is_alive():
                self._thread.stop()
        except Exception:
            pass

    # --- Internal ---------------------------------------------------------

    def _require_connected(self) -> None:
        if not self.is_connected:
            raise CameraConnectionError("Not connected to any camera")
