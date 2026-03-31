# Photobooth — Project Overview

## Purpose

A cross-platform photobooth application with Canon (and Nikon) camera support, designed to run on Windows, Linux, and Raspberry Pi. The software is split into two independent layers:

- **`photobooth-camera`** — a reusable camera control library with no UI dependency
- **`photobooth-app`** — a fullscreen kiosk application built with PySide6 (Qt)

## Tech Stack

| Layer | Technology | Rationale |
|---|---|---|
| Camera library | Python 3.10+ | Fast development, excellent libgphoto2 bindings |
| Camera backend (Linux/RPi) | libgphoto2 via `gphoto2` package | Supports 2000+ cameras via PTP/MTP |
| Camera backend (Windows) | Canon EDSDK via `ctypes` | Official Canon SDK, reliable on Windows |
| UI toolkit | PySide6 (Qt 6) | Cross-platform, ARM support, fullscreen kiosk mode |
| Image composition | Pillow | Headless, testable collage rendering at 300 DPI |
| Printing | QPrinter (PySide6) | Cross-platform, works with photo printers |
| Configuration | TOML | Human-readable, Python 3.11+ native support |
| Testing | pytest + pytest-qt | Unit, widget, and integration tests |

## Platform Support Matrix

| Platform | Camera Backend | Status |
|---|---|---|
| Linux x86_64 | gphoto2 | Supported |
| Raspberry Pi 4 (ARM) | gphoto2 | Supported |
| Windows 10/11 x64 | EDSDK (Canon) | Supported |
| Windows 10/11 x64 | gphoto2 | Supported (if libgphoto2 available) |
| Any platform | DummyDriver | Development / demo mode |

## Repository Layout

```
photobooth/
├── camera-lib/          # photobooth-camera Python package
│   ├── pyproject.toml
│   └── src/photobooth_camera/
├── app/                 # photobooth-app Python package
│   ├── pyproject.toml
│   └── src/photobooth_app/
├── tests/               # All tests (camera_lib/ and app/)
├── docs/                # This documentation
└── pyproject.toml       # Root: pytest config + shared tooling
```

## Quick Start

```bash
# Install both packages (DummyDriver for dev, no camera needed)
pip install -e "camera-lib/[dummy]"
pip install -e "app/"

# Run in windowed mode with synthetic camera
python -m photobooth_app --camera dummy --no-fullscreen

# Run in kiosk mode with auto-detected camera
python -m photobooth_app

# Run all tests
pytest
```

## Feature Set

| Feature | Description |
|---|---|
| Live preview | Real-time viewfinder at up to 15+ fps |
| Countdown timer | 3-2-1 overlay with white flash |
| Single photo | Capture, review, accept or retake |
| Collage mode | 2×2 grid, 3-strip, 4-strip templates |
| Gallery | Scrollable grid of past sessions |
| Printing | Send to any configured printer |
| Error recovery | Reconnect on camera USB disconnect |
| Inactivity timeout | Auto-return to idle after configurable period |
| Kiosk mode | Fullscreen, touch-friendly (80px+ touch targets) |
