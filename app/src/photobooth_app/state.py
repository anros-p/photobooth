from __future__ import annotations
import enum
import pathlib
from typing import TYPE_CHECKING, Literal

from PySide6.QtCore import QObject, Signal

if TYPE_CHECKING:
    from .config import AppConfig
    from photobooth_camera import CameraManager


class SessionState(enum.Enum):
    IDLE = "idle"
    PREVIEW = "preview"
    COUNTDOWN = "countdown"
    CAPTURING = "capturing"
    REVIEW = "review"
    COLLAGE_PROGRESS = "collage_progress"
    COLLAGE_REVIEW = "collage_review"
    PRINTING = "printing"
    GALLERY = "gallery"
    ERROR = "error"


class SessionController(QObject):
    """Central coordinator for photobooth session workflow.

    All state transitions go through this class. UI screens are passive
    observers that react to state_changed signals.
    """

    state_changed = Signal(object, object)  # (old: SessionState, new: SessionState)
    error_occurred = Signal(str)
    photo_captured = Signal(str)            # path to saved photo
    collage_ready = Signal(str)             # path to finished collage

    def __init__(self, config: "AppConfig", camera_manager: "CameraManager") -> None:
        super().__init__()
        self._config = config
        self._camera = camera_manager
        self._state = SessionState.IDLE
        self._mode: Literal["single", "collage"] = "single"
        self._collage_template: str = config.collage_template
        self._current_photos: list[pathlib.Path] = []
        self._collage_path: pathlib.Path | None = None
        self._session_dir: pathlib.Path | None = None

    @property
    def state(self) -> SessionState:
        return self._state

    @property
    def current_photos(self) -> list[pathlib.Path]:
        return list(self._current_photos)

    @property
    def collage_path(self) -> pathlib.Path | None:
        return self._collage_path

    @property
    def mode(self) -> Literal["single", "collage"]:
        return self._mode

    @property
    def session_dir(self) -> pathlib.Path | None:
        return self._session_dir

    @property
    def collage_template_name(self) -> str:
        return self._collage_template

    def set_collage_path(self, path: pathlib.Path) -> None:
        """Called by app layer after collage rendering completes."""
        self._collage_path = path
        self.collage_ready.emit(str(path))

    def start_session(
        self,
        mode: Literal["single", "collage"] = "single",
        template: str | None = None,
    ) -> None:
        self._require_state(SessionState.IDLE)
        self._mode = mode
        self._collage_template = template or self._config.collage_template
        self._current_photos = []
        self._collage_path = None
        self._session_dir = self._make_session_dir()
        self._transition(SessionState.PREVIEW)

    def start_countdown(self) -> None:
        self._require_state(SessionState.PREVIEW)
        self._transition(SessionState.COUNTDOWN)

    def on_capture_triggered(self) -> None:
        """Called when the countdown finishes."""
        self._require_state(SessionState.COUNTDOWN)
        self._transition(SessionState.CAPTURING)

    def on_capture_complete(self, photo_path: pathlib.Path) -> None:
        """Called after a photo has been saved to disk."""
        self._require_state(SessionState.CAPTURING)
        self._current_photos.append(photo_path)
        self.photo_captured.emit(str(photo_path))

        if self._mode == "single":
            self._transition(SessionState.REVIEW)
        else:
            from .collage.templates import BUILTIN_TEMPLATES
            template = BUILTIN_TEMPLATES.get(self._collage_template)
            num_slots = len(template.slots) if template else 4
            if len(self._current_photos) >= num_slots:
                self._transition(SessionState.COLLAGE_REVIEW)
            else:
                self._transition(SessionState.COLLAGE_PROGRESS)

    def resume_collage(self) -> None:
        self._require_state(SessionState.COLLAGE_PROGRESS)
        self._transition(SessionState.PREVIEW)

    def accept(self) -> None:
        if self._state not in (SessionState.REVIEW, SessionState.COLLAGE_REVIEW):
            return
        self._transition(SessionState.IDLE)

    def retake(self) -> None:
        if self._state == SessionState.REVIEW:
            if self._current_photos:
                self._current_photos.pop()
            self._transition(SessionState.PREVIEW)
        elif self._state == SessionState.COLLAGE_REVIEW:
            if self._current_photos:
                self._current_photos.pop()
            self._transition(SessionState.COLLAGE_PROGRESS)

    def print_current(self) -> None:
        if self._state not in (SessionState.REVIEW, SessionState.COLLAGE_REVIEW):
            return
        self._transition(SessionState.PRINTING)

    def on_print_complete(self) -> None:
        self._require_state(SessionState.PRINTING)
        self._transition(SessionState.IDLE)

    def open_gallery(self) -> None:
        self._require_state(SessionState.IDLE)
        self._transition(SessionState.GALLERY)

    def close_gallery(self) -> None:
        self._require_state(SessionState.GALLERY)
        self._transition(SessionState.IDLE)

    def set_error(self, message: str) -> None:
        self.error_occurred.emit(message)
        self._transition(SessionState.ERROR)

    def recover(self) -> None:
        if self._state == SessionState.ERROR:
            self._transition(SessionState.IDLE)

    def cancel(self) -> None:
        self._current_photos = []
        self._collage_path = None
        self._transition(SessionState.IDLE)

    def _transition(self, new_state: SessionState) -> None:
        old = self._state
        self._state = new_state
        self.state_changed.emit(old, new_state)

    def _require_state(self, *states: SessionState) -> None:
        if self._state not in states:
            raise RuntimeError(
                f"Invalid transition: current={self._state.value}, "
                f"required one of {[s.value for s in states]}"
            )

    def _make_session_dir(self) -> pathlib.Path:
        import datetime
        base = self._config.storage_path
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        session_dir = base / ts
        session_dir.mkdir(parents=True, exist_ok=True)
        return session_dir
