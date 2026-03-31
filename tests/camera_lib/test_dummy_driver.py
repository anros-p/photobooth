import pathlib
import tempfile

import pytest

from photobooth_camera import CameraBackend, CameraConnectionError, CameraInfo, ImageFormat
from photobooth_camera._types import CaptureResult, PreviewFrame
from photobooth_camera.drivers._dummy import DummyDriver

DUMMY_INFO = CameraInfo(name="Dummy Camera", port="dummy:0", backend=CameraBackend.DUMMY)


def test_list_cameras():
    driver = DummyDriver()
    cameras = driver.list_cameras()
    assert len(cameras) == 1
    assert cameras[0].backend == CameraBackend.DUMMY


def test_connect_disconnect():
    driver = DummyDriver()
    assert not driver.is_connected
    driver.connect(DUMMY_INFO)
    assert driver.is_connected
    assert driver.info == DUMMY_INFO
    driver.disconnect()
    assert not driver.is_connected
    assert driver.info is None


def test_capture_preview_returns_valid_jpeg():
    driver = DummyDriver()
    driver.connect(DUMMY_INFO)
    frame = driver.capture_preview()
    assert isinstance(frame, PreviewFrame)
    assert len(frame.data) > 0
    assert frame.width > 0
    assert frame.height > 0
    assert frame.data[:2] == b"\xff\xd8"  # JPEG SOI marker


def test_capture_preview_frames_differ():
    driver = DummyDriver()
    driver.connect(DUMMY_INFO)
    frame0 = driver.capture_preview()
    frame1 = driver.capture_preview()
    assert frame0.data != frame1.data


def test_capture_image_saves_file():
    driver = DummyDriver()
    driver.connect(DUMMY_INFO)
    with tempfile.TemporaryDirectory() as tmpdir:
        save_path = pathlib.Path(tmpdir) / "test.jpg"
        result = driver.capture_image(save_path)
        assert isinstance(result, CaptureResult)
        assert result.path == save_path
        assert save_path.exists()
        assert save_path.stat().st_size > 0
        assert result.format == ImageFormat.JPEG


def test_requires_connection_for_preview():
    driver = DummyDriver()
    with pytest.raises(CameraConnectionError):
        driver.capture_preview()


def test_requires_connection_for_capture():
    driver = DummyDriver()
    with tempfile.TemporaryDirectory() as tmpdir:
        with pytest.raises(CameraConnectionError):
            driver.capture_image(pathlib.Path(tmpdir) / "out.jpg")


def test_get_config():
    driver = DummyDriver()
    driver.connect(DUMMY_INFO)
    config = driver.get_config()
    assert isinstance(config, dict)
    assert "imgsettings.iso" in config
