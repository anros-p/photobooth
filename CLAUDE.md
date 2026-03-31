# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A cross-platform photobooth kiosk application split into two independent Python packages:
- **`camera-lib/`** — Pure Python camera control library (`photobooth-camera`), no Qt dependency
- **`app/`** — PySide6 kiosk application (`photobooth-app`)

## Commands

### Installation

```bash
# Development (DummyDriver, no real camera needed)
pip install -e "camera-lib/[dummy,dev]"
pip install -e "app/"

# Linux/Raspberry Pi
pip install -e "camera-lib/[gphoto2,dummy,dev]"
pip install -e "app/"

# Windows with Canon EDSDK
pip install -e "camera-lib/[edsdk,dummy,dev]"
pip install -e "app/"
```

### Running

```bash
# Development mode (no camera needed)
python -m photobooth_app --camera dummy --no-fullscreen

# Auto-detect camera
python -m photobooth_app

# With custom config
python -m photobooth_app --config config.toml
```

### Testing

```bash
pytest                               # All tests
pytest tests/camera_lib/             # Camera library only
pytest tests/app/                    # App layer only
pytest -x                            # Stop on first failure
pytest --cov=photobooth_camera --cov=photobooth_app --cov-report=term-missing
```

### Linting

```bash
ruff check camera-lib/src/ app/src/          # Check
ruff check --fix camera-lib/src/ app/src/    # Auto-fix
mypy camera-lib/src/                         # Type-check camera lib
mypy app/src/                                # Type-check app
```

Root `pyproject.toml` sets `target-version = "py310"` and `line-length = 100`.

## Architecture

### Two-Layer Design

The hard boundary: **`camera-lib/` must never import Qt**. The app layer depends on the camera library, not vice versa.

```
photobooth-app  (PySide6, Pillow, QPrinter)
      │
      │  Python import only
      ▼
photobooth-camera  (pure Python, no Qt)
      │
      ├── GPhoto2Driver   (Linux/RPi via libgphoto2)
      ├── EdsdkDriver     (Windows via Canon EDSDK ctypes)
      └── DummyDriver     (development/testing, generates synthetic frames)
```

### Camera Library (`camera-lib/src/photobooth_camera/`)

- `_abc.py` — `CameraDriver` abstract base class (interface all drivers implement)
- `_manager.py` — `CameraManager`: auto-detection, backend selection, lifecycle
- `_preview.py` — `PreviewStream`: background thread producing JPEG frames at ~15 FPS
- `_errors.py` — Exception hierarchy rooted at `CameraError`
- `_types.py` — `CameraInfo`, `PreviewFrame`, `CaptureResult` dataclasses
- `drivers/` — Driver implementations

### Application Layer (`app/src/photobooth_app/`)

- `app.py` — `PhotoboothApp`: central wiring hub that owns all managers
- `config.py` — `AppConfig` dataclass loaded from TOML (searched: `./config.toml`, `~/.config/photobooth/config.toml`)
- `state.py` — `SessionController`: QObject state machine emitting `state_changed` signals
- `ui/main_window.py` — `MainWindow`: `QStackedWidget` switching between 7 screens
- `collage/renderer.py` — `CollageRenderer`: Pillow-based 300 DPI composition
- `printing/qt_printer.py` — `QtPrintManager`: QPrinter implementation
- `storage/session.py` — `SessionStorage`: timestamped session directories

### Session State Machine

States: `IDLE → PREVIEW → COUNTDOWN → CAPTURING → REVIEW → COLLAGE_PROGRESS → COLLAGE_REVIEW → PRINTING → IDLE`

Also: `GALLERY` (accessible from IDLE) and `ERROR` (recoverable from any state).

For collage sessions, the `PREVIEW → COUNTDOWN → CAPTURING` cycle repeats N times before moving to `COLLAGE_REVIEW`.

### Threading Model

Four threads with strict rules:

| Thread | Owner | Rule |
|--------|-------|------|
| Qt main thread | PySide6 event loop | Only thread that may touch Qt widgets |
| Preview worker | `PreviewStream` | Daemon thread running `capture_preview()` loop |
| EDSDK thread | `_EdsdkThread` | Canon SDK requires fixed thread affinity |
| Capture/render thread | Ad hoc | Used for blocking: capture, collage render, print |

**Critical pattern:** Worker threads marshal results back to Qt via `QMetaObject.invokeMethod(..., Qt.QueuedConnection)`. Never call Qt widget methods directly from a non-main thread.

### Error Handling

Exceptions from camera drivers bubble through `SessionController.set_error(message)` → `ERROR` state → `ErrorScreen` with Retry/Home buttons. The exception hierarchy:

```
CameraError
├── BackendNotAvailableError
├── CameraConnectionError
├── CaptureError
├── PreviewError
└── ConfigError
```

## Documentation

Detailed docs live in `docs/`:
- `architecture.md` — Component diagram, data flows, design decisions
- `threading.md` — Thread model and marshalling patterns
- `collage.md` — Template system and `CollageRenderer` internals
- `configuration.md` — Full `config.toml` reference
- `drivers.md` — GPhoto2, EDSDK, and Dummy driver internals
- `development.md` — Setup, Raspberry Pi deployment
