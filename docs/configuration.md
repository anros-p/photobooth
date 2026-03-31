# Configuration Reference

## Config File Locations

The app searches for `config.toml` in this order (first match wins):

1. `./config.toml` — current working directory
2. `~/.config/photobooth/config.toml` — user config directory

If no file is found, all defaults are used.

Override the path with a CLI flag:

```bash
python -m photobooth_app --config /path/to/my-config.toml
```

---

## Full Reference

```toml
[camera]
# Which camera backend to use.
# Options: "auto", "gphoto2", "edsdk", "dummy"
# "auto" selects gphoto2 on Linux and edsdk on Windows.
backend = "auto"

# Camera model name to connect to (substring match, case-insensitive).
# If omitted, the first detected camera is used.
# Example: "Canon EOS R5"
preferred_camera = ""

# Seconds to wait between reconnect attempts on USB disconnect.
reconnect_delay = 2.0

# Number of reconnect attempts before giving up.
reconnect_retries = 5


[preview]
# Target frames per second for the live viewfinder.
# Actual FPS depends on camera model and USB bandwidth.
target_fps = 15.0


[capture]
# Directory where session photos are saved.
# Supports ~ expansion.
output_dir = "~/Pictures/photobooth"

# Number of photos in a collage session.
# 1 = single-shot mode (collage mode disabled).
# 2, 3, or 4 = collage mode with this many shots.
shots_per_session = 1

# Collage layout template name.
# Built-in options: "2x2", "3-strip", "4-strip"
# Only used when shots_per_session > 1.
collage_template = "2x2"

# Countdown duration in seconds before shutter fires.
countdown_seconds = 3


[ui]
# Run in fullscreen kiosk mode (no title bar or window controls).
fullscreen = true

# Display resolution (pixels). Used to size the window in windowed mode.
# In fullscreen mode the actual screen resolution is used instead.
width = 1920
height = 1080

# Seconds of inactivity before returning to the idle screen.
# Set to 0 to disable.
inactivity_timeout = 60

# Show a gallery button on the idle screen.
show_gallery = true


[print]
# Name of the printer to use. Empty string = system default printer.
printer_name = ""

# Number of copies to print.
copies = 1

# Paper size. Values: "4x6", "5x7", "letter", "a4"
paper_size = "4x6"
```

---

## Minimal Config Example

```toml
[capture]
output_dir = "/home/pi/photobooth-photos"
shots_per_session = 4
collage_template = "4-strip"
countdown_seconds = 3

[ui]
fullscreen = true
inactivity_timeout = 30

[print]
printer_name = "DNP_DS620"
paper_size = "4x6"
```

---

## CLI Arguments

CLI arguments override the config file:

```
usage: python -m photobooth_app [options]

  --config PATH         Path to config.toml
  --camera BACKEND      Override camera.backend ("auto", "gphoto2", "edsdk", "dummy")
  --no-fullscreen       Run in a window instead of fullscreen kiosk mode
  --width W             Window width in windowed mode (default: 1920)
  --height H            Window height in windowed mode (default: 1080)
  --output-dir PATH     Override capture.output_dir
  --debug               Enable verbose logging to stderr
```

---

## `AppConfig` Dataclass

Defined in `app/src/photobooth_app/config.py`:

```python
@dataclass
class AppConfig:
    # [camera]
    camera_backend: str = "auto"
    preferred_camera: str = ""
    reconnect_delay: float = 2.0
    reconnect_retries: int = 5

    # [preview]
    target_fps: float = 15.0

    # [capture]
    output_dir: pathlib.Path = pathlib.Path("~/Pictures/photobooth")
    shots_per_session: int = 1
    collage_template: str = "2x2"
    countdown_seconds: int = 3

    # [ui]
    fullscreen: bool = True
    width: int = 1920
    height: int = 1080
    inactivity_timeout: int = 60
    show_gallery: bool = True

    # [print]
    printer_name: str = ""
    copies: int = 1
    paper_size: str = "4x6"

    @classmethod
    def from_file(cls, path: pathlib.Path) -> "AppConfig": ...

    @classmethod
    def load(cls) -> "AppConfig": ...  # searches default locations
```
