"""Tests for EdsdkDriver using a mocked EDSDK.dll.

All ctypes DLL calls are intercepted via unittest.mock so the tests run
on any platform (including Linux/macOS CI) without the real Canon SDK.
"""
from __future__ import annotations

import ctypes
import pathlib
import sys
import threading
import time
import types
import unittest.mock as mock

import pytest

# ---------------------------------------------------------------------------
# Skip on non-Windows OR patch sys.platform so the module can be imported
# ---------------------------------------------------------------------------
# We patch sys.platform BEFORE importing the driver so the module-level
# Windows guard in _edsdk.py is satisfied.
_original_platform = sys.platform
sys.platform = "win32"

from photobooth_camera import CameraBackend, CameraInfo
from photobooth_camera._errors import (
    BackendNotAvailableError,
    CameraConnectionError,
    CaptureError,
)

# Restore after import so the rest of the test suite isn't affected
sys.platform = _original_platform


# ---------------------------------------------------------------------------
# Helpers to build a mock DLL that satisfies _configure_dll() and the thread
# ---------------------------------------------------------------------------

EDS_ERR_OK = 0x00000000


def _make_fake_dll() -> mock.MagicMock:
    """Return a MagicMock that behaves like a minimal EDSDK.dll."""
    dll = mock.MagicMock(spec=[])

    # All SDK functions return EDS_ERR_OK by default
    for fname in [
        "EdsInitializeSDK", "EdsTerminateSDK", "EdsRelease", "EdsRetain",
        "EdsGetCameraList", "EdsGetChildCount", "EdsGetChildAtIndex",
        "EdsGetDeviceInfo", "EdsOpenSession", "EdsCloseSession",
        "EdsGetPropertyData", "EdsSetPropertyData", "EdsSendCommand",
        "EdsSetObjectEventHandler", "EdsSetCameraStateEventHandler",
        "EdsSetPropertyEventHandler", "EdsCreateMemoryStream",
        "EdsCreateFileStream", "EdsGetLength", "EdsRead", "EdsSeek",
        "EdsCreateEvfImageRef", "EdsDownloadEvfImage",
        "EdsGetDirectoryItemInfo", "EdsDownload", "EdsDownloadComplete",
        "EdsDownloadCancel", "EdsSetCapacity", "EdsGetEvent",
    ]:
        fn = mock.MagicMock(return_value=EDS_ERR_OK)
        setattr(dll, fname, fn)

    # CFUNCTYPE factories — return identity so storing them works
    dll._ObjCb  = lambda f: f
    dll._StatCb = lambda f: f
    dll._PropCb = lambda f: f

    return dll


def _patch_load_dll(dll: mock.MagicMock):
    """Context manager: makes _load_dll() and _configure_dll() use *dll*."""
    return mock.patch.multiple(
        "photobooth_camera.drivers._edsdk",
        _load_dll=mock.Mock(return_value=dll),
        _configure_dll=mock.Mock(),
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def fake_dll() -> mock.MagicMock:
    return _make_fake_dll()


@pytest.fixture
def driver(fake_dll: mock.MagicMock):
    """An EdsdkDriver with a mocked DLL. Stopped automatically after the test."""
    from photobooth_camera.drivers._edsdk import EdsdkDriver
    with _patch_load_dll(fake_dll):
        drv = EdsdkDriver()
    yield drv
    # Cleanly stop the background thread
    drv._thread.stop()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_init_succeeds(fake_dll: mock.MagicMock) -> None:
    from photobooth_camera.drivers._edsdk import EdsdkDriver
    with _patch_load_dll(fake_dll):
        drv = EdsdkDriver()
    assert not drv.is_connected
    drv._thread.stop()


def test_init_raises_when_sdk_init_fails(fake_dll: mock.MagicMock) -> None:
    fake_dll.EdsInitializeSDK.return_value = 0x00000002  # EDS_ERR_INTERNAL_ERROR
    from photobooth_camera.drivers._edsdk import EdsdkDriver
    with _patch_load_dll(fake_dll):
        with pytest.raises(BackendNotAvailableError):
            EdsdkDriver()


def test_list_cameras_returns_empty_when_no_cameras(driver) -> None:
    # EdsGetChildCount fills count=0 by default
    cameras = driver.list_cameras()
    assert cameras == []


def test_list_cameras_returns_one_camera(fake_dll: mock.MagicMock) -> None:
    from photobooth_camera.drivers._edsdk import EdsdkDriver, _EdsDeviceInfo

    def fake_get_child_count(ref, count_ptr):
        ctypes.cast(count_ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 1
        return EDS_ERR_OK

    def fake_get_child_at_index(ref, idx, out_ptr):
        ctypes.cast(out_ptr, ctypes.POINTER(ctypes.c_void_p)).contents.value = 0xDEAD
        return EDS_ERR_OK

    def fake_get_device_info(ref, info_ptr):
        info = ctypes.cast(info_ptr, ctypes.POINTER(_EdsDeviceInfo)).contents
        info.szDeviceDescription = b"Canon EOS R5"
        info.szPortName = b"USB:001,002"
        return EDS_ERR_OK

    fake_dll.EdsGetChildCount.side_effect = fake_get_child_count
    fake_dll.EdsGetChildAtIndex.side_effect = fake_get_child_at_index
    fake_dll.EdsGetDeviceInfo.side_effect = fake_get_device_info

    with _patch_load_dll(fake_dll):
        drv = EdsdkDriver()
    cameras = drv.list_cameras()
    drv._thread.stop()

    assert len(cameras) == 1
    assert cameras[0].name == "Canon EOS R5"
    assert cameras[0].port == "USB:001,002"
    assert cameras[0].backend == CameraBackend.EDSDK


def test_connect_succeeds(fake_dll: mock.MagicMock) -> None:
    from photobooth_camera.drivers._edsdk import EdsdkDriver, _EdsDeviceInfo

    def fake_get_child_count(ref, count_ptr):
        ctypes.cast(count_ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 1
        return EDS_ERR_OK

    def fake_get_child_at_index(ref, idx, out_ptr):
        ctypes.cast(out_ptr, ctypes.POINTER(ctypes.c_void_p)).contents.value = 0xBEEF
        return EDS_ERR_OK

    def fake_get_device_info(ref, info_ptr):
        info = ctypes.cast(info_ptr, ctypes.POINTER(_EdsDeviceInfo)).contents
        info.szDeviceDescription = b"Canon EOS 90D"
        info.szPortName = b"USB:001,003"
        return EDS_ERR_OK

    fake_dll.EdsGetChildCount.side_effect = fake_get_child_count
    fake_dll.EdsGetChildAtIndex.side_effect = fake_get_child_at_index
    fake_dll.EdsGetDeviceInfo.side_effect = fake_get_device_info

    with _patch_load_dll(fake_dll):
        drv = EdsdkDriver()

    cam_info = CameraInfo(name="Canon EOS 90D", port="USB:001,003", backend=CameraBackend.EDSDK)
    drv.connect(cam_info)
    assert drv.is_connected
    assert drv.info is not None
    assert drv.info.name == "Canon EOS 90D"
    drv._thread.stop()


def test_disconnect(driver) -> None:
    # Can call disconnect even without connecting
    driver.disconnect()
    assert not driver.is_connected


def test_capture_preview_starts_evf_and_returns_jpeg(fake_dll: mock.MagicMock) -> None:
    """capture_preview() should enable EVF and return JPEG bytes."""
    from photobooth_camera.drivers._edsdk import EdsdkDriver, _EdsDeviceInfo

    # Minimal JPEG bytes (SOI + EOI)
    fake_jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"

    def fake_get_child_count(ref, p):
        ctypes.cast(p, ctypes.POINTER(ctypes.c_uint32)).contents.value = 1
        return EDS_ERR_OK

    def fake_get_child_at(ref, i, p):
        ctypes.cast(p, ctypes.POINTER(ctypes.c_void_p)).contents.value = 1
        return EDS_ERR_OK

    def fake_get_dev_info(ref, p):
        info = ctypes.cast(p, ctypes.POINTER(_EdsDeviceInfo)).contents
        info.szDeviceDescription = b"Canon EOS R6"
        info.szPortName = b"USB:001,004"
        return EDS_ERR_OK

    def fake_get_length(ref, p):
        ctypes.cast(p, ctypes.POINTER(ctypes.c_uint64)).contents.value = len(fake_jpeg)
        return EDS_ERR_OK

    def fake_read(ref, size, buf_ptr, read_ptr):
        ctypes.cast(read_ptr, ctypes.POINTER(ctypes.c_uint64)).contents.value = len(fake_jpeg)
        ctypes.memmove(buf_ptr, fake_jpeg, len(fake_jpeg))
        return EDS_ERR_OK

    fake_dll.EdsGetChildCount.side_effect = fake_get_child_count
    fake_dll.EdsGetChildAtIndex.side_effect = fake_get_child_at
    fake_dll.EdsGetDeviceInfo.side_effect = fake_get_dev_info
    fake_dll.EdsGetLength.side_effect = fake_get_length
    fake_dll.EdsRead.side_effect = fake_read

    with _patch_load_dll(fake_dll):
        drv = EdsdkDriver()

    cam_info = CameraInfo(name="Canon EOS R6", port="USB:001,004", backend=CameraBackend.EDSDK)
    drv.connect(cam_info)
    frame = drv.capture_preview()

    assert isinstance(frame.data, bytes)
    assert frame.data == fake_jpeg
    # EVF should have been enabled
    assert drv._thread._evf_active

    drv._thread.stop()


def test_get_config_returns_dict(fake_dll: mock.MagicMock) -> None:
    from photobooth_camera.drivers._edsdk import EdsdkDriver, _EdsDeviceInfo

    def fake_child_count(ref, p):
        ctypes.cast(p, ctypes.POINTER(ctypes.c_uint32)).contents.value = 1
        return EDS_ERR_OK

    def fake_child_at(ref, i, p):
        ctypes.cast(p, ctypes.POINTER(ctypes.c_void_p)).contents.value = 1
        return EDS_ERR_OK

    def fake_dev_info(ref, p):
        info = ctypes.cast(p, ctypes.POINTER(_EdsDeviceInfo)).contents
        info.szDeviceDescription = b"Canon EOS R"
        info.szPortName = b""
        return EDS_ERR_OK

    def fake_get_prop(ref, prop_id, param, size, data_ptr):
        ctypes.cast(data_ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = 0x60
        return EDS_ERR_OK

    fake_dll.EdsGetChildCount.side_effect = fake_child_count
    fake_dll.EdsGetChildAtIndex.side_effect = fake_child_at
    fake_dll.EdsGetDeviceInfo.side_effect = fake_dev_info
    fake_dll.EdsGetPropertyData.side_effect = fake_get_prop

    with _patch_load_dll(fake_dll):
        drv = EdsdkDriver()

    cam_info = CameraInfo(name="Canon EOS R", port="", backend=CameraBackend.EDSDK)
    drv.connect(cam_info)
    config = drv.get_config()

    assert isinstance(config, dict)
    assert "imgsettings.iso" in config
    assert config["imgsettings.iso"] == 0x60

    drv._thread.stop()


def test_require_connected_raises(driver) -> None:
    with pytest.raises(CameraConnectionError):
        driver.capture_preview()
    with pytest.raises(CameraConnectionError):
        driver.get_config()
    with pytest.raises(CameraConnectionError):
        driver.set_config("imgsettings.iso", 400)
    with pytest.raises(CameraConnectionError):
        driver.capture_image(pathlib.Path("out.jpg"))


def test_set_config_unknown_key(fake_dll: mock.MagicMock) -> None:
    from photobooth_camera.drivers._edsdk import EdsdkDriver, _EdsDeviceInfo
    from photobooth_camera._errors import ConfigError

    def fake_cc(ref, p):
        ctypes.cast(p, ctypes.POINTER(ctypes.c_uint32)).contents.value = 1
        return EDS_ERR_OK

    def fake_ca(ref, i, p):
        ctypes.cast(p, ctypes.POINTER(ctypes.c_void_p)).contents.value = 1
        return EDS_ERR_OK

    def fake_di(ref, p):
        info = ctypes.cast(p, ctypes.POINTER(_EdsDeviceInfo)).contents
        info.szDeviceDescription = b"Camera"
        info.szPortName = b""
        return EDS_ERR_OK

    fake_dll.EdsGetChildCount.side_effect = fake_cc
    fake_dll.EdsGetChildAtIndex.side_effect = fake_ca
    fake_dll.EdsGetDeviceInfo.side_effect = fake_di

    with _patch_load_dll(fake_dll):
        drv = EdsdkDriver()

    drv.connect(CameraInfo(name="Camera", port="", backend=CameraBackend.EDSDK))
    with pytest.raises(ConfigError, match="Unknown config key"):
        drv.set_config("nonexistent.key", 42)
    drv._thread.stop()
