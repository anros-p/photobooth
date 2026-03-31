# Application Architecture (`photobooth-app`)

## Package Layout

```
app/src/photobooth_app/
├── __main__.py              # Entry point: parses CLI args, starts app
├── app.py                   # PhotoboothApp: top-level wiring
├── config.py                # AppConfig dataclass + TOML loader
├── state.py                 # SessionController (QObject, state machine)
├── ui/
│   ├── main_window.py       # MainWindow: QStackedWidget + inactivity timer
│   ├── idle_screen.py       # "Touch to Start" splash screen
│   ├── preview_widget.py    # Live viewfinder (QLabel + pixmap)
│   ├── countdown_overlay.py # 3-2-1 countdown drawn over preview
│   ├── review_screen.py     # Full-screen photo review: Accept / Retake
│   ├── collage_screen.py    # Collage progress: shot N of M
│   ├── gallery_screen.py    # Scrollable grid of past sessions
│   ├── print_screen.py      # Print status display
│   ├── error_screen.py      # Error display with Retry / Home buttons
│   └── styles.py            # Global QSS kiosk stylesheet
├── collage/
│   ├── templates.py         # CollageTemplate, PhotoSlot, BUILTIN_TEMPLATES
│   └── renderer.py          # CollageRenderer (Pillow composition)
├── printing/
│   ├── printer.py           # PrintManager abstract base
│   └── qt_printer.py        # QtPrintManager (QPrinter)
└── storage/
    └── session.py           # SessionStorage: timestamped directories
```

---

## `PhotoboothApp`

**File:** `app.py`

The central wiring class. Owns:
- `AppConfig` — loaded from TOML on startup.
- `CameraManager` — camera detection and driver lifecycle.
- `PreviewStream` — threaded frame loop.
- `SessionController` — state machine.
- `MainWindow` — Qt window.
- `SessionStorage` — disk I/O for session files.
- `QtPrintManager` — print dispatch.

### Startup Sequence

```
__main__.py
    │  parse CLI args
    ▼
PhotoboothApp.__init__()
    │  load AppConfig
    │  create CameraManager, SessionController, SessionStorage
    │  create MainWindow
    │  connect signals/slots
    ▼
PhotoboothApp.start()
    │  detect + connect camera in background thread
    │  start PreviewStream
    │  show MainWindow (fullscreen or windowed)
```

### Signal Wiring

```python
controller.state_changed.connect(self._on_state_changed)
controller.error_occurred.connect(main_window.show_error)
controller.collage_ready.connect(main_window.update_collage_preview)
stream.start(on_frame=self._on_preview_frame, on_error=self._on_preview_error)
```

### State Change Handler

`_on_state_changed(old, new)` dispatches side-effects when entering key states:

| New State | Action |
|---|---|
| `CAPTURING` | Launch `_do_capture()` in background thread |
| `COLLAGE_REVIEW` | Launch `_do_render_collage()` in background thread |
| `PRINTING` | Launch `_do_print()` in background thread |

All background operations marshal their results back to the Qt main thread via `QMetaObject.invokeMethod(..., Qt.QueuedConnection)`.

---

## `SessionController`

**File:** `state.py`

A `QObject` subclass that owns the session state machine and emits Qt Signals on transitions.

### Signals

```python
state_changed  = Signal(object, object)   # (old: SessionState, new: SessionState)
error_occurred = Signal(str)              # error message string
photo_captured = Signal(str)              # path to captured file
collage_ready  = Signal(str)              # path to rendered collage
```

### State Enum

```python
class SessionState(Enum):
    IDLE
    PREVIEW
    COUNTDOWN
    CAPTURING
    REVIEW
    COLLAGE_PROGRESS
    COLLAGE_REVIEW
    PRINTING
    GALLERY
    ERROR
```

### Public Methods

| Method | Transition |
|---|---|
| `start_session()` | IDLE → PREVIEW |
| `start_countdown()` | PREVIEW → COUNTDOWN |
| `on_capture_triggered()` | COUNTDOWN → CAPTURING |
| `on_capture_complete(path)` | CAPTURING → REVIEW or COLLAGE_PROGRESS/COLLAGE_REVIEW |
| `resume_collage()` | COLLAGE_PROGRESS → PREVIEW (next shot) |
| `accept()` | REVIEW/COLLAGE_REVIEW → PRINTING or IDLE |
| `retake()` | REVIEW → PREVIEW |
| `print_current()` | → PRINTING |
| `on_print_complete()` | PRINTING → IDLE |
| `open_gallery()` | IDLE → GALLERY |
| `close_gallery()` | GALLERY → IDLE |
| `set_error(message)` | any → ERROR |
| `recover()` | ERROR → IDLE |
| `cancel()` | any non-terminal → IDLE |

---

## `MainWindow`

**File:** `ui/main_window.py`

A `QMainWindow` containing a `QStackedWidget` with 7 screen slots:

| Index | Constant | Screen |
|---|---|---|
| 0 | `_SCREEN_IDLE` | `IdleScreen` |
| 1 | `_SCREEN_PREVIEW` | `PreviewWidget` |
| 2 | `_SCREEN_REVIEW` | `ReviewScreen` |
| 3 | `_SCREEN_COLLAGE` | `CollageScreen` |
| 4 | `_SCREEN_GALLERY` | `GalleryScreen` |
| 5 | `_SCREEN_PRINT` | `PrintScreen` |
| 6 | `_SCREEN_ERROR` | `ErrorScreen` |

`CountdownOverlay` is a child widget of `PreviewWidget` (not a separate stack slot) and is shown/hidden over the viewfinder.

### Inactivity Timeout

A `QTimer(singleShot=True)` fires after `config.inactivity_timeout` seconds without input. `mousePressEvent` and `keyPressEvent` reset the timer. On timeout, `_on_inactivity()` calls `controller.cancel()` to return to IDLE (unless already idle or in gallery).

### State → Screen Mapping

`_on_state_changed(old, new)` switches the visible stack page based on `new`:

```python
IDLE             → IdleScreen
PREVIEW          → PreviewWidget  (starts/stops CountdownOverlay)
COUNTDOWN        → PreviewWidget  (CountdownOverlay shown)
CAPTURING        → PreviewWidget  (flash animation)
REVIEW           → ReviewScreen
COLLAGE_PROGRESS → CollageScreen
COLLAGE_REVIEW   → ReviewScreen   (with collage image)
PRINTING         → PrintScreen
GALLERY          → GalleryScreen
ERROR            → ErrorScreen
```

---

## UI Screens

### `IdleScreen`

Full-screen "Touch to Start" splash. Emits `start_requested` signal on tap/click, connected to `controller.start_session()`.

### `PreviewWidget`

Displays live JPEG frames from `PreviewStream`. `update_frame(jpeg_bytes)` decodes with `QImage::fromData` and scales to fill the widget while preserving aspect ratio.

### `CountdownOverlay`

Transparent child widget drawn over `PreviewWidget`. Uses a `QTimer` triggered every 1 second to decrement the count. Renders the number with a semi-transparent background. Emits `finished` when the count reaches 0.

### `ReviewScreen`

Shows the captured photo at full size. Provides **Retake** and **Accept** buttons. In collage mode also shows the collage after `update_collage_image(path)` is called.

### `CollageScreen`

Shows progress text ("Shot 2 of 4") and thumbnails of captured shots so far. Transitions back to preview for the next shot automatically.

### `GalleryScreen`

A scrollable `QScrollArea` with a `QGridLayout` of photo thumbnails. Thumbnails are loaded lazily with `QThreadPool` to avoid blocking the UI on large galleries. Tapping a thumbnail shows it full-screen.

### `PrintScreen`

Status-only screen (no user action needed while printing). Shows "Printing…" and then "Done" or an error message. Has a **Cancel** button (disabled while printing is in progress).

### `ErrorScreen`

Displays the error message from `controller.error_occurred`. Provides:
- **Retry** → `controller.recover()` → IDLE
- **Home** → `controller.cancel()` → IDLE

---

## `SessionStorage`

**File:** `storage/session.py`

Creates timestamped session directories under the configured output path:

```
photos/
└── 2026-03-15_142305/
    ├── photo_001.jpg
    ├── photo_002.jpg
    └── collage.jpg
```

```python
storage = SessionStorage(base_path=Path("photos"))
storage.new_session()                          # creates timestamped directory
path = storage.next_photo_path()               # photos/2026-.../photo_001.jpg
collage = storage.next_collage_path()          # photos/2026-.../collage.jpg
```
