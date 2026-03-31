from __future__ import annotations
import threading
import time
from collections.abc import Callable

from ._abc import CameraDriver
from ._errors import PreviewError
from ._types import PreviewFrame


class PreviewStream:
    """Threaded preview loop that calls driver.capture_preview() and delivers frames via callback.

    The camera library has no Qt dependency — the caller is responsible for
    marshalling the on_frame callback to the UI thread if needed.
    """

    def __init__(self, driver: CameraDriver, target_fps: float = 15.0) -> None:
        self._driver = driver
        self._target_fps = target_fps
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._frame_count = 0
        self._actual_fps = 0.0
        self._lock = threading.Lock()

    def start(
        self,
        on_frame: Callable[[PreviewFrame], None],
        on_error: Callable[[Exception], None] | None = None,
    ) -> None:
        """Start the preview loop in a background thread."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._frame_count = 0
        self._thread = threading.Thread(
            target=self._loop,
            args=(on_frame, on_error),
            daemon=True,
            name="preview-stream",
        )
        self._thread.start()

    def stop(self) -> None:
        """Signal the loop to stop and wait for the thread to finish."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def actual_fps(self) -> float:
        with self._lock:
            return self._actual_fps

    def _loop(
        self,
        on_frame: Callable[[PreviewFrame], None],
        on_error: Callable[[Exception], None] | None,
    ) -> None:
        frame_interval = 1.0 / self._target_fps
        fps_window_start = time.monotonic()
        fps_frames = 0

        while not self._stop_event.is_set():
            loop_start = time.monotonic()
            try:
                frame = self._driver.capture_preview()
                on_frame(frame)
                self._frame_count += 1
                fps_frames += 1
            except Exception as exc:
                if on_error is not None:
                    on_error(exc)
                else:
                    # Brief pause to avoid busy-looping on persistent errors
                    time.sleep(0.1)
                continue

            # Update actual FPS every second
            now = time.monotonic()
            elapsed = now - fps_window_start
            if elapsed >= 1.0:
                with self._lock:
                    self._actual_fps = fps_frames / elapsed
                fps_frames = 0
                fps_window_start = now

            # Rate-limit to target FPS
            elapsed_this_frame = time.monotonic() - loop_start
            sleep_time = frame_interval - elapsed_this_frame
            if sleep_time > 0:
                self._stop_event.wait(timeout=sleep_time)
