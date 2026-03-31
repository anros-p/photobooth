import pytest
from photobooth_camera import CameraBackend, CameraInfo
from photobooth_camera.drivers._dummy import DummyDriver

DUMMY_INFO = CameraInfo(name="Dummy Camera", port="dummy:0", backend=CameraBackend.DUMMY)


@pytest.fixture
def dummy_driver() -> DummyDriver:
    driver = DummyDriver()
    driver.connect(DUMMY_INFO)
    yield driver
    driver.disconnect()
