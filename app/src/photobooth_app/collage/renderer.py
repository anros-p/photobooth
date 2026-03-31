from __future__ import annotations
import io
import pathlib

from PIL import Image, ImageDraw

from .templates import CollageTemplate


class CollageRenderer:
    """Pillow-based collage compositor. Produces print-quality output at 300 DPI."""

    def __init__(self, template: CollageTemplate) -> None:
        self._template = template
        self._photos: dict[int, pathlib.Path] = {}

    def add_photo(self, image_path: pathlib.Path, slot_index: int) -> None:
        self._photos[slot_index] = image_path

    @property
    def slots_filled(self) -> int:
        return len(self._photos)

    @property
    def total_slots(self) -> int:
        return len(self._template.slots)

    def render(self, output_path: pathlib.Path, dpi: int = 300) -> pathlib.Path:
        """Compose all photos into the final collage JPEG. Returns output_path."""
        canvas = self._make_canvas()
        self._place_photos(canvas)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(str(output_path), format="JPEG", quality=95, dpi=(dpi, dpi))
        return output_path

    def render_preview(self, max_size: tuple[int, int] = (1920, 1080)) -> bytes:
        """Render a lower-res preview as JPEG bytes for on-screen display."""
        canvas = self._make_canvas()
        self._place_photos(canvas)
        canvas.thumbnail(max_size, Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        canvas.save(buf, format="JPEG", quality=80)
        return buf.getvalue()

    def _make_canvas(self) -> Image.Image:
        w, h = self._template.canvas_size
        try:
            return Image.new("RGB", (w, h), self._template.background_color)
        except Exception:
            return Image.new("RGB", (w, h), "#1a1a2e")

    def _place_photos(self, canvas: Image.Image) -> None:
        draw = ImageDraw.Draw(canvas)
        for i, slot in enumerate(self._template.slots):
            photo_path = self._photos.get(i)
            x, y, sw, sh = slot.rect

            if photo_path is None or not photo_path.exists():
                draw.rectangle([x, y, x + sw, y + sh], fill="#333344")
                continue

            photo = Image.open(photo_path).convert("RGB")

            # Cover-fit: scale to fill slot, then center-crop
            photo_aspect = photo.width / photo.height
            slot_aspect = sw / sh
            if photo_aspect > slot_aspect:
                scale_h = sh
                scale_w = int(photo.width * sh / photo.height)
            else:
                scale_w = sw
                scale_h = int(photo.height * sw / photo.width)

            photo = photo.resize((scale_w, scale_h), Image.Resampling.LANCZOS)
            crop_x = (scale_w - sw) // 2
            crop_y = (scale_h - sh) // 2
            photo = photo.crop((crop_x, crop_y, crop_x + sw, crop_y + sh))

            if slot.rotation != 0:
                photo = photo.rotate(
                    -slot.rotation, expand=False, resample=Image.Resampling.BICUBIC
                )

            canvas.paste(photo, (x, y))

            if slot.border_width > 0:
                draw.rectangle(
                    [x, y, x + sw, y + sh],
                    outline=slot.border_color,
                    width=slot.border_width,
                )
