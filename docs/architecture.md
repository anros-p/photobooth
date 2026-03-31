# Photobooth — Overall Architecture

## Two-Layer Design

The application is split into two independent packages with a clean boundary:

```
┌──────────────────────────────────────────────────────────────────┐
│  photobooth-app  (PySide6 kiosk)                                 │
│                                                                  │
│  AppConfig  ─→  PhotoboothApp  ─→  SessionController            │
│                      │                    │                      │
│               MainWindow (Qt)      state_changed Signal          │
│               └── screens              │                         │
│                                  CameraManager                   │
│                                  PreviewStream                   │
│                                  CollageRenderer                 │
│                                  QtPrintManager                  │
│                                  SessionStorage                  │
└──────────────────────────┬───────────────────────────────────────┘
                           │  Python import (no Qt)
┌──────────────────────────▼───────────────────────────────────────┐
│  photobooth-camera  (pure Python library)                        │
│                                                                  │
│  CameraManager  ─→  CameraDriver (ABC)                          │
│                          ├── GPhoto2Driver  (Linux/RPi)          │
│                          ├── EdsdkDriver    (Windows)            │
│                          └── DummyDriver    (dev/test)           │
│                                                                  │
│  PreviewStream  (threaded frame loop)                            │
└──────────────────────────────────────────────────────────────────┘
```

### Why Two Packages?

- **`photobooth-camera`** can be installed and used in headless scripts, CI jobs, or alternative UIs without pulling in Qt.
- **`photobooth-app`** owns all display logic, theming, printing, and collage rendering.
- The boundary is enforced: `photobooth-camera` has no PySide6 dependency in its `pyproject.toml`.

---

## Component Responsibilities

| Component | Package | Responsibility |
|---|---|---|
| `CameraDriver` (ABC) | camera-lib | Contract that every backend implements |
| `GPhoto2Driver` | camera-lib | libgphoto2 backend (Linux/Raspberry Pi) |
| `EdsdkDriver` | camera-lib | Canon EDSDK backend (Windows, ctypes) |
| `DummyDriver` | camera-lib | Synthetic frames for development |
| `PreviewStream` | camera-lib | Threaded JPEG frame loop (no Qt) |
| `CameraManager` | camera-lib | Backend selection, lifecycle, reconnect |
| `AppConfig` | app | TOML-based application configuration |
| `SessionController` | app | State machine driving all UI transitions |
| `MainWindow` | app | QStackedWidget hosting all screens |
| `CollageRenderer` | app | Pillow-based 300 DPI collage composition |
| `QtPrintManager` | app | QPrinter cross-platform print manager |
| `SessionStorage` | app | Timestamped on-disk session directories |

---

## Data Flow: Live Preview

```
EdsdkDriver / GPhoto2Driver
        │  capture_preview() → PreviewFrame(jpeg_bytes)
        ▼
   PreviewStream (worker thread)
        │  on_frame(frame) callback
        ▼
   PhotoboothApp._on_preview_frame()
        │  QMetaObject.invokeMethod(QueuedConnection)
        ▼
   PreviewWidget.update_frame(jpeg_bytes)   [Qt main thread]
        │  QPixmap::fromImage
        ▼
   Screen repaint
```

---

## Data Flow: Capture → Review

```
User taps screen
        │
   SessionController.start_countdown()
        │  state: PREVIEW → COUNTDOWN
        ▼
   CountdownOverlay (3…2…1 QTimer ticks)
        │  on_countdown_finished()
        ▼
   SessionController.on_capture_triggered()
        │  state: COUNTDOWN → CAPTURING
        ▼
   PhotoboothApp._do_capture()  [background thread]
        │  driver.capture_image(save_to)
        │  QMetaObject.invokeMethod → on_capture_complete(path)
        ▼
   SessionController.on_capture_complete(path)
        │  state: CAPTURING → REVIEW
        ▼
   ReviewScreen.set_photo(path)
        │  user: Accept or Retake
        ▼
   SessionController.accept() / retake()
```

---

## Data Flow: Collage Capture

```
Collage mode (N shots required)
        │
   (repeat N times)
   ─── PREVIEW → COUNTDOWN → CAPTURING → COLLAGE_PROGRESS ───
                                               │
                               (if more shots needed: back to PREVIEW)
                               (if last shot: → COLLAGE_REVIEW)
        │
   PhotoboothApp._do_render_collage()  [background thread]
        │  CollageRenderer.render(output_path)
        │  controller.set_collage_path(path)
        │  controller.collage_ready.emit(path)
        ▼
   ReviewScreen shows final collage
```

---

## Session State Machine

```
                      ┌──────────┐
           ┌──────────│   IDLE   │◄─────────────────────┐
           │          └──────────┘                      │
           │ start_session()                            cancel() / accept()
           ▼                                             │
      ┌─────────┐   start_countdown()   ┌─────────────┐ │
      │ PREVIEW │──────────────────────►│  COUNTDOWN  │ │
      └─────────┘                       └─────────────┘ │
           ▲                                   │         │
           │                      on_capture_triggered() │
           │                                   ▼         │
           │                           ┌──────────────┐  │
           │                           │  CAPTURING   │  │
           │                           └──────────────┘  │
           │                                   │         │
           │               on_capture_complete(path)     │
           │                    ┌──────┴──────┐          │
           │             single │             │ collage   │
           │                    ▼             ▼           │
           │              ┌────────┐  ┌──────────────┐   │
           │              │ REVIEW │  │   COLLAGE_   │   │
           │              └────────┘  │   PROGRESS   │   │
           │              accept() │  └──────────────┘   │
           │              retake() │         │            │
           │◄──────────────────────┘  (more shots needed)│
           │                           └──► PREVIEW       │
           │                    (all shots done)          │
           │                           ▼                  │
           │                  ┌─────────────────┐        │
           │                  │ COLLAGE_REVIEW  │        │
           │                  └─────────────────┘        │
           │                          │ accept()         │
           │                          ▼                  │
           │                    ┌──────────┐             │
           └────────────────────│ PRINTING │─────────────┘
                                └──────────┘
```

---

## Error Handling Strategy

| Layer | Error Type | Response |
|---|---|---|
| Camera lib | `BackendNotAvailableError` | Driver cannot be loaded (DLL missing, package not installed) |
| Camera lib | `CameraConnectionError` | Camera not found, USB disconnect |
| Camera lib | `CaptureError` | Shutter failure, storage full on camera |
| Camera lib | `PreviewError` | EVF stream dropped |
| Camera lib | `ConfigError` | Unknown property key, invalid value |
| App layer | Capture failure | `SessionController.set_error()` → ERROR state |
| App layer | Camera disconnect | `CameraManager.reconnect()` in background, recovery to IDLE |
| App layer | Print failure | ERROR screen with retry option |

All camera errors bubble up through `PhotoboothApp._on_state_changed()` exception handlers and are routed to `SessionController.set_error(message)`, which transitions to the ERROR state and shows `ErrorScreen`.
