# Threading Model

## Thread Overview

The application uses four threads:

| Thread | Owner | Purpose |
|---|---|---|
| **Qt main thread** | PySide6 | All UI painting, signal/slot dispatch, event loop |
| **Preview worker** | `PreviewStream` | Calls `driver.capture_preview()` in a loop |
| **EDSDK thread** | `_EdsdkThread` | All Canon EDSDK SDK calls (thread affinity requirement) |
| **Capture / render thread** | `PhotoboothApp` (ad hoc) | `capture_image`, collage rendering, printing — one-shot `threading.Thread` |

---

## Preview Frame Pipeline

```
Preview worker thread                Qt main thread
─────────────────────                ──────────────
PreviewStream._loop():
  frame = driver.capture_preview()
  self._on_frame(frame)
        │
        │  QMetaObject.invokeMethod(
        │      preview_widget,
        │      "update_frame",
        │      Qt.QueuedConnection,
        │      Q_ARG(bytes, frame.data)
        │  )
        │                           ▼
        │               PreviewWidget.update_frame(data)
        │                   QImage.fromData(data)
        └──────────────────► widget.setPixmap(...)
                                repaint()
```

`QMetaObject.invokeMethod(..., Qt.QueuedConnection)` posts a call to the Qt event queue. The slot runs on the Qt main thread when the event loop next processes events. This is thread-safe and the correct way to update Qt widgets from a worker thread.

---

## EDSDK Thread Affinity

Canon's EDSDK requires that `EdsInitializeSDK()` and all subsequent SDK calls are made from the **same OS thread**. `_EdsdkThread` enforces this:

```
Caller (any thread)              _EdsdkThread
────────────────────             ─────────────
driver.capture_preview()         while running:
  future = Future()                EdsGetEvent()   # 10 ms pump
  queue.put((fn, future))          item = queue.get_nowait()
  future.result(timeout=15.0)      result = item.fn()
      ◄────────────────────────    item.future.set_result(result)
```

If `fn()` raises, `future.set_exception(exc)` is called instead, re-raising in the caller.

The event pump (`EdsGetEvent()`) runs every 10 ms between task dispatches. This is necessary because EDSDK fires callbacks synchronously during `EdsGetEvent()` — if you never call it, no events (such as `DirItemCreated` after a capture) are delivered.

---

## Capture / Render Threads

For operations that would block the UI (capture, collage rendering, printing), `PhotoboothApp` spawns a short-lived `threading.Thread`:

```python
def _do_capture(self) -> None:
    def _run():
        try:
            result = self._driver.capture_image(self._storage.next_photo_path())
            QMetaObject.invokeMethod(
                self._controller,
                "on_capture_complete",
                Qt.QueuedConnection,
                Q_ARG(str, str(result.path)),
            )
        except Exception as exc:
            QMetaObject.invokeMethod(
                self._controller,
                "set_error",
                Qt.QueuedConnection,
                Q_ARG(str, str(exc)),
            )
    threading.Thread(target=_run, daemon=True).start()
```

Errors are marshalled back to the main thread via the same `invokeMethod` pattern and handled by `SessionController.set_error()`.

---

## Thread Safety Rules

1. **Never call Qt widget methods from a non-Qt thread.** Always use `QMetaObject.invokeMethod` with `Qt.QueuedConnection`.
2. **Never call EDSDK functions outside `_EdsdkThread`.** Use `_EdsdkThread.submit(fn)` instead.
3. **`CameraDriver` methods are not thread-safe** unless the driver's implementation explicitly guards them (EDSDK does; gphoto2 does not). Callers must serialise access.
4. **`PreviewStream.stop()`** sets a stop event and joins the thread — safe to call from any thread.
5. **`SessionController` state transitions** must be triggered from the Qt main thread (they are QObject slots connected to signals).

---

## GPhoto2 Driver Threading

`GPhoto2Driver` makes no special threading accommodations. All calls block the caller thread. When used via `PreviewStream`, all `capture_preview()` calls happen on the preview worker thread. `capture_image()` is called from the ad-hoc capture thread.

Both threads never run gphoto2 calls **concurrently** because:
- `PreviewStream` is stopped before `capture_image()` is invoked (the app transitions to CAPTURING state first, which tears down the preview stream).
- `reconnect()` is only called when the camera is disconnected (no other calls in flight).

---

## EDSDK Capture Event Sequence

```
capture_image() [capture thread]    _EdsdkThread          EDSDK callbacks
──────────────────────────────────  ─────────────         ────────────────
  _dl_event.clear()
  submit(_do_capture_image)
  _dl_event.wait(timeout=30)
                                    EdsSendCommand(TakePicture)
                                    EdsGetEvent() ...
                                                          _on_object_event(
                                                            DirItemCreated)
                                    _download_dir_item()
                                    EdsDownload()
                                    EdsDownloadComplete()
                                    _dl_event.set()
  ◄── returns
  path = _dl_path
```

The `_dl_event` is a `threading.Event` shared between the capture thread and the EDSDK thread's callback. The capture thread blocks on `wait(timeout=30)` — if the event is never set (e.g., shutter fails silently), `CaptureError("Capture timed out")` is raised.
