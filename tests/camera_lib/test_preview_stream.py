import threading
import time

import pytest

from photobooth_camera import CameraBackend, CameraInfo
from photobooth_camera._errors import PreviewError
from photobooth_camera._preview import PreviewStream
from photobooth_camera._types import PreviewFrame
from photobooth_camera.drivers._dummy import DummyDriver

DUMMY_INFO = CameraInfo(name="Dummy Camera", port="dummy:0", backend=CameraBackend.DUMMY)


def make_connected_driver() -> DummyDriver:
    driver = DummyDriver()
    driver.connect(DUMMY_INFO)
    return driver


def test_stream_delivers_frames():
    driver = make_connected_driver()
    stream = PreviewStream(driver, target_fps=30.0)
    frames: list[PreviewFrame] = []
    event = threading.Event()

    def on_frame(frame: PreviewFrame) -> None:
        frames.append(frame)
        if len(frames) >= 5:
            event.set()

    stream.start(on_frame=on_frame)
    assert event.wait(timeout=3.0), "Did not receive 5 frames within 3 seconds"
    stream.stop()
    assert len(frames) >= 5
    assert not stream.is_running


def test_stream_stop_is_idempotent():
    driver = make_connected_driver()
    stream = PreviewStream(driver, target_fps=30.0)
    stream.start(on_frame=lambda f: None)
    stream.stop()
    stream.stop()  # Should not raise


def test_stream_error_callback():
    class FailingDriver(DummyDriver):
        def capture_preview(self) -> PreviewFrame:
            raise PreviewError("Simulated failure")

    driver = FailingDriver()
    driver.connect(DUMMY_INFO)
    stream = PreviewStream(driver, target_fps=30.0)
    errors: list[Exception] = []
    event = threading.Event()

    def on_error(exc: Exception) -> None:
        errors.append(exc)
        if len(errors) >= 2:
            event.set()

    stream.start(on_frame=lambda f: None, on_error=on_error)
    event.wait(timeout=3.0)
    stream.stop()
    assert len(errors) >= 2
    assert all(isinstance(e, PreviewError) for e in errors)


def test_stream_respects_fps_order_of_magnitude():
    """At 5 fps, 10 frames should take roughly 2 seconds."""
    driver = make_connected_driver()
    stream = PreviewStream(driver, target_fps=5.0)
    frames: list[float] = []
    done = threading.Event()

    def on_frame(frame: PreviewFrame) -> None:
        frames.append(time.monotonic())
        if len(frames) >= 6:
            done.set()

    start = time.monotonic()
    stream.start(on_frame=on_frame)
    done.wait(timeout=5.0)
    stream.stop()

    elapsed = (frames[-1] - start) if frames else 0
    # 6 frames at 5fps ≈ 1.0s minimum; allow generous upper bound for CI
    assert 0.8 <= elapsed <= 4.0, f"FPS timing unexpected: {elapsed:.2f}s for {len(frames)} frames"
