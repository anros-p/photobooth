from __future__ import annotations
import datetime
import pathlib


class SessionStorage:
    """Manages organized photo storage with session-based folders."""

    def __init__(self, base_dir: pathlib.Path) -> None:
        self._base = base_dir
        self._session_dir: pathlib.Path | None = None
        self._photo_count = 0

    def new_session(self) -> pathlib.Path:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self._session_dir = self._base / ts
        self._session_dir.mkdir(parents=True, exist_ok=True)
        self._photo_count = 0
        return self._session_dir

    def next_photo_path(self, extension: str = ".jpg") -> pathlib.Path:
        if self._session_dir is None:
            self.new_session()
        self._photo_count += 1
        assert self._session_dir is not None
        return self._session_dir / f"photo_{self._photo_count:03d}{extension}"

    def next_collage_path(self) -> pathlib.Path:
        if self._session_dir is None:
            self.new_session()
        assert self._session_dir is not None
        return self._session_dir / "collage.jpg"

    @property
    def session_dir(self) -> pathlib.Path | None:
        return self._session_dir
