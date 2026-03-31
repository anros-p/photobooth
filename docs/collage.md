# Collage System

## Overview

The collage system composes multiple photos into a single high-resolution print-ready image using Pillow. It has three components:

- **`CollageTemplate`** — declares slot positions and canvas size.
- **`CollageRenderer`** — places photos into slots, crops to fit, composites.
- **`BUILTIN_TEMPLATES`** — three pre-defined layouts shipped with the app.

All files are in `app/src/photobooth_app/collage/`.

---

## `CollageTemplate` and `PhotoSlot`

**File:** `collage/templates.py`

```python
@dataclass(frozen=True)
class PhotoSlot:
    x: int        # left edge (pixels, at output_dpi)
    y: int        # top edge
    w: int        # width
    h: int        # height

@dataclass(frozen=True)
class CollageTemplate:
    name: str
    canvas_w: int          # total canvas width in pixels
    canvas_h: int          # total canvas height in pixels
    slots: list[PhotoSlot] # one entry per photo slot
    background: tuple[int, int, int] = (255, 255, 255)  # RGB
    output_dpi: int = 300
```

The `canvas_w` / `canvas_h` and all slot coordinates are expressed in **output pixels at `output_dpi`**. For 300 DPI:

- A 4×6" print → 1200×1800 px canvas.
- A 2×3" slot → 600×900 px.

---

## Built-in Templates

### 2×2 Grid (`"2x2"`)

```
┌─────────┬─────────┐
│  slot 0 │  slot 1 │
│         │         │
├─────────┼─────────┤
│  slot 2 │  slot 3 │
│         │         │
└─────────┴─────────┘
```

- Canvas: 1200×1800 px (4×6" at 300 DPI)
- Slots: 4 equal quadrants with 10 px gap
- Requires 4 photos

### 3-Strip (`"3-strip"`)

```
┌───────────────────┐
│      slot 0       │
├───────────────────┤
│      slot 1       │
├───────────────────┤
│      slot 2       │
└───────────────────┘
```

- Canvas: 1200×1800 px
- Slots: 3 equal horizontal strips with 10 px gaps
- Requires 3 photos

### 4-Strip (`"4-strip"`)

```
┌───────────────────┐
│      slot 0       │
├───────────────────┤
│      slot 1       │
├───────────────────┤
│      slot 2       │
├───────────────────┤
│      slot 3       │
└───────────────────┘
```

- Canvas: 1200×1800 px
- Slots: 4 equal horizontal strips with 8 px gaps
- Requires 4 photos

---

## `CollageRenderer`

**File:** `collage/renderer.py`

### Usage

```python
from photobooth_app.collage.templates import BUILTIN_TEMPLATES
from photobooth_app.collage.renderer import CollageRenderer

template = BUILTIN_TEMPLATES["4-strip"]
renderer = CollageRenderer(template)

renderer.add_photo(Path("photo_001.jpg"), slot_index=0)
renderer.add_photo(Path("photo_002.jpg"), slot_index=1)
renderer.add_photo(Path("photo_003.jpg"), slot_index=2)
renderer.add_photo(Path("photo_004.jpg"), slot_index=3)

# Full-resolution output (300 DPI JPEG)
renderer.render(Path("output/collage.jpg"), dpi=300)

# Preview thumbnail (for ReviewScreen)
preview: Image.Image = renderer.render_preview(max_size=(800, 600))
```

### Cover-Fit Cropping

Each photo is scaled and cropped to exactly fill its slot with no letterboxing:

1. Compute scale factors for both axes: `sx = slot_w / img_w`, `sy = slot_h / img_h`.
2. Use `scale = max(sx, sy)` — this ensures the image covers the slot in both dimensions.
3. Scale the image: `new_size = (int(img_w * scale), int(img_h * scale))`.
4. Center-crop to `(slot_w, slot_h)`.

```python
def _cover_fit(img: Image.Image, slot_w: int, slot_h: int) -> Image.Image:
    sx = slot_w / img.width
    sy = slot_h / img.height
    scale = max(sx, sy)
    new_w = int(img.width * scale)
    new_h = int(img.height * scale)
    img = img.resize((new_w, new_h), Image.LANCZOS)
    left = (new_w - slot_w) // 2
    top  = (new_h - slot_h) // 2
    return img.crop((left, top, left + slot_w, top + slot_h))
```

### `render(output_path, dpi=300)`

1. Create a blank `PIL.Image` of `(canvas_w, canvas_h)` filled with `template.background`.
2. For each slot that has a photo: open with Pillow, cover-fit crop, paste at `(slot.x, slot.y)`.
3. Save as JPEG with `quality=95`, `dpi=(dpi, dpi)`.

### `render_preview(max_size)`

Same as `render()` but instead of saving to disk, returns a downscaled `PIL.Image` for display in `ReviewScreen`. Uses thumbnail scaling (aspect-preserving) to fit within `max_size`.

---

## State Machine Integration

The collage workflow extends the normal single-shot flow:

```
SessionController.shots_per_session = 4   (from AppConfig)
SessionController._shots_captured   = []  (grows with each capture)

CAPTURING → on_capture_complete(path):
    _shots_captured.append(path)
    if len(_shots_captured) < shots_per_session:
        transition to COLLAGE_PROGRESS
        resume_collage() → PREVIEW  (next shot)
    else:
        transition to COLLAGE_REVIEW
        emit collage_ready (triggers render in background)
```

`PhotoboothApp._do_render_collage()` is triggered on entry to `COLLAGE_REVIEW`:

```python
def _do_render_collage(self) -> None:
    def _run():
        template = BUILTIN_TEMPLATES[self._config.collage_template]
        renderer = CollageRenderer(template)
        for i, path in enumerate(self._controller.shots):
            renderer.add_photo(path, slot_index=i)
        out = self._storage.next_collage_path()
        renderer.render(out)
        self._controller.set_collage_path(out)
        QMetaObject.invokeMethod(
            self._controller, "collage_ready",
            Qt.QueuedConnection, Q_ARG(str, str(out))
        )
    threading.Thread(target=_run, daemon=True).start()
```

The `ReviewScreen` updates its displayed image when `collage_ready` is emitted.
