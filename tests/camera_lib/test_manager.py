import pytest

from photobooth_camera import CameraBackend, CameraManager
from photobooth_camera._errors import CameraNotFoundError


def test_open_dummy_camera():
    manager = CameraManager(preferred_backend=CameraBackend.DUMMY)
    driver = manager.open()
    assert driver.is_connected
    assert manager.driver is driver
    assert manager.preview is not None
    manager.close()
    assert manager.driver is None


def test_detect_dummy_cameras():
    manager = CameraManager(preferred_backend=CameraBackend.DUMMY)
    cameras = manager.detect_cameras()
    assert len(cameras) >= 1
    assert cameras[0].backend == CameraBackend.DUMMY


def test_close_without_open():
    manager = CameraManager()
    manager.close()  # Should not raise


def test_open_second_call_closes_previous():
    manager = CameraManager(preferred_backend=CameraBackend.DUMMY)
    driver1 = manager.open()
    assert driver1.is_connected
    driver2 = manager.open()
    assert driver2.is_connected
    assert not driver1.is_connected  # previous was disconnected
    manager.close()
