from __future__ import annotations
import dataclasses
import pathlib
import sys


if sys.version_info >= (3, 11):
    import tomllib
else:
    try:
        import tomllib  # type: ignore[no-redef]
    except ImportError:
        try:
            import tomli as tomllib  # type: ignore[no-redef]
        except ImportError:
            tomllib = None  # type: ignore[assignment]


@dataclasses.dataclass
class AppConfig:
    # Camera
    camera_backend: str = "auto"
    preview_fps: float = 15.0

    # Session
    countdown_seconds: int = 3
    default_mode: str = "single"
    collage_template: str = "2x2"
    auto_print: bool = False

    # Printing
    printer_name: str = ""
    print_copies: int = 1

    # Storage
    storage_dir: str = "~/photobooth-photos"

    # Display
    fullscreen: bool = True
    screen_index: int = 0
    window_width: int = 1280
    window_height: int = 800

    # Behaviour
    inactivity_timeout: int = 60  # seconds; 0 = disabled

    @classmethod
    def from_file(cls, path: pathlib.Path) -> "AppConfig":
        if tomllib is None:
            raise ImportError("TOML support requires Python 3.11+ or: pip install tomli")
        with open(path, "rb") as f:
            data = tomllib.load(f)
        fields = {f.name for f in dataclasses.fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in fields})

    @classmethod
    def load(cls) -> "AppConfig":
        search_paths = [
            pathlib.Path("config.toml"),
            pathlib.Path.home() / ".config" / "photobooth" / "config.toml",
        ]
        for path in search_paths:
            if path.exists():
                try:
                    return cls.from_file(path)
                except Exception:
                    pass
        return cls()

    @property
    def storage_path(self) -> pathlib.Path:
        return pathlib.Path(self.storage_dir).expanduser()
