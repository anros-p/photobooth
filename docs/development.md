# Development Guide

## Prerequisites

- Python 3.10 or later
- Git

For Linux / Raspberry Pi only:
```bash
sudo apt install libgphoto2-dev libgphoto2-6
```

For Windows (Canon EDSDK support):
- Download and install the Canon EOS SDK from the Canon developer portal.
- Place `EDSDK.dll` in `C:\Program Files\Canon\EOS SDK\DLL\` (default) or anywhere on `PATH`.

---

## Initial Setup

```bash
# Clone the repository
git clone <repo-url>
cd photobooth

# Create a virtual environment
python -m venv .venv

# Activate it
# Linux / macOS / Raspberry Pi:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate

# Install both packages in editable mode with all dev extras
pip install -e "camera-lib/[dummy,dev]"
pip install -e "app/"
```

### Linux / Raspberry Pi — with gphoto2

```bash
pip install -e "camera-lib/[gphoto2,dummy,dev]"
pip install -e "app/"
```

### Windows — with Canon EDSDK

```bash
pip install -e "camera-lib/[edsdk,dummy,dev]"
pip install -e "app/"
```

---

## Running the Application

### Development mode (no camera needed)

```bash
python -m photobooth_app --camera dummy --no-fullscreen
```

### With auto-detected camera

```bash
python -m photobooth_app
```

### With a specific config file

```bash
python -m photobooth_app --config config.toml
```

### Fullscreen kiosk on Raspberry Pi

```bash
python -m photobooth_app --config /etc/photobooth/config.toml
```

---

## Running Tests

```bash
# All tests
pytest

# Camera library tests only
pytest tests/camera_lib/

# App tests only
pytest tests/app/

# With coverage report
pytest --cov=photobooth_camera --cov=photobooth_app --cov-report=term-missing

# Run a single test file
pytest tests/camera_lib/test_edsdk_driver.py -v

# Stop on first failure
pytest -x
```

Tests run on any platform — no camera hardware is required. The EDSDK tests patch all `ctypes` DLL calls via `unittest.mock` and temporarily set `sys.platform = "win32"` so the module guard is satisfied on Linux/macOS CI.

---

## Project Structure

```
photobooth/
├── camera-lib/
│   ├── pyproject.toml          # Package definition + dependencies
│   └── src/photobooth_camera/  # Library source code
├── app/
│   ├── pyproject.toml          # Package definition + dependencies
│   └── src/photobooth_app/     # Application source code
├── tests/
│   ├── camera_lib/             # Unit tests for the camera library
│   └── app/                    # Unit and widget tests for the app
├── docs/                       # This documentation
├── config.toml                 # Example configuration file
└── pyproject.toml              # Root: pytest config + shared tool settings
```

---

## Linting and Type Checking

```bash
# Lint with ruff
ruff check camera-lib/src/ app/src/

# Auto-fix lint issues
ruff check --fix camera-lib/src/ app/src/

# Type checking with mypy
mypy camera-lib/src/
mypy app/src/
```

---

## Writing Tests

### Camera Library (no Qt)

Tests in `tests/camera_lib/` use plain `pytest`. No Qt event loop is needed.

For EDSDK tests, use the helpers in `test_edsdk_driver.py`:

```python
from tests.camera_lib.test_edsdk_driver import _make_fake_dll, _patch_load_dll

def test_my_feature(fake_dll):
    # Override specific functions
    fake_dll.EdsGetChildCount.side_effect = my_fake_fn
    with _patch_load_dll(fake_dll):
        drv = EdsdkDriver()
    # test...
    drv._thread.stop()
```

### App Tests (PySide6)

Tests in `tests/app/` use `pytest-qt`. Use the `qtbot` fixture:

```python
def test_idle_screen(qtbot):
    from photobooth_app.ui.idle_screen import IdleScreen
    screen = IdleScreen()
    qtbot.addWidget(screen)
    with qtbot.waitSignal(screen.start_requested, timeout=1000):
        qtbot.mouseClick(screen, Qt.LeftButton)
```

For full state machine tests, use `DummyDriver` and avoid real camera hardware:

```python
@pytest.fixture
def controller(qtbot):
    from photobooth_app.state import SessionController
    ctrl = SessionController(shots_per_session=1)
    return ctrl
```

---

## Adding a New Collage Template

1. Open `app/src/photobooth_app/collage/templates.py`.
2. Define a builder function returning a `CollageTemplate` instance.
3. Add it to `BUILTIN_TEMPLATES`:

```python
def _my_layout() -> CollageTemplate:
    return CollageTemplate(
        name="my-layout",
        canvas_w=1200,
        canvas_h=1800,
        slots=[
            PhotoSlot(x=10,  y=10,   w=1180, h=590),
            PhotoSlot(x=10,  y=610,  w=1180, h=590),
            PhotoSlot(x=10,  y=1210, w=1180, h=580),
        ],
    )

BUILTIN_TEMPLATES: dict[str, CollageTemplate] = {
    "2x2":      _grid_2x2(),
    "3-strip":  _strip_3(),
    "4-strip":  _strip_4(),
    "my-layout": _my_layout(),   # ← add here
}
```

4. Reference it in `config.toml`: `collage_template = "my-layout"`.

---

## Raspberry Pi Deployment

```bash
# Install system dependencies
sudo apt update
sudo apt install -y python3-pip python3-venv libgphoto2-dev libgphoto2-6

# Optional: disable USB autosuspend to prevent camera disconnects
echo 'ACTION=="add", SUBSYSTEM=="usb", TEST=="power/autosuspend" ATTR{power/autosuspend}="-1"' \
    | sudo tee /etc/udev/rules.d/50-usb-autosuspend.rules
sudo udevadm control --reload-rules

# Install the app
cd /opt/photobooth
python3 -m venv .venv
source .venv/bin/activate
pip install -e "camera-lib/[gphoto2]"
pip install -e "app/"

# Run on startup (add to /etc/rc.local or a systemd service)
python -m photobooth_app --config /etc/photobooth/config.toml
```

### Systemd Service

```ini
# /etc/systemd/system/photobooth.service
[Unit]
Description=Photobooth Kiosk
After=graphical-session.target

[Service]
User=pi
Environment=DISPLAY=:0
WorkingDirectory=/opt/photobooth
ExecStart=/opt/photobooth/.venv/bin/python -m photobooth_app
Restart=on-failure

[Install]
WantedBy=graphical-session.target
```

```bash
sudo systemctl enable photobooth
sudo systemctl start photobooth
```
