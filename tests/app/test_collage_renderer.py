"""Tests for CollageRenderer (Pillow-based image compositor)."""
from __future__ import annotations
import io
import pathlib

import pytest
from PIL import Image

from photobooth_app.collage.renderer import CollageRenderer
from photobooth_app.collage.templates import BUILTIN_TEMPLATES


def make_test_image(path: pathlib.Path, color: tuple[int, int, int] = (255, 0, 0)) -> pathlib.Path:
    """Create a small solid-color JPEG test image."""
    img = Image.new("RGB", (640, 480), color=color)
    img.save(str(path), format="JPEG", quality=85)
    return path


def test_2x2_collage_renders(tmp_path: pathlib.Path) -> None:
    template = BUILTIN_TEMPLATES["2x2"]
    renderer = CollageRenderer(template)

    colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)]
    for i, color in enumerate(colors):
        p = tmp_path / f"photo_{i}.jpg"
        make_test_image(p, color)
        renderer.add_photo(p, i)

    output = tmp_path / "collage.jpg"
    result = renderer.render(output)

    assert result == output
    assert output.exists()
    assert output.stat().st_size > 0

    # Verify output dimensions
    img = Image.open(output)
    assert img.size == template.canvas_size


def test_render_preview_returns_jpeg_bytes(tmp_path: pathlib.Path) -> None:
    template = BUILTIN_TEMPLATES["2x2"]
    renderer = CollageRenderer(template)
    for i in range(4):
        p = tmp_path / f"photo_{i}.jpg"
        make_test_image(p, (i * 60, 100, 200))
        renderer.add_photo(p, i)

    preview = renderer.render_preview(max_size=(800, 600))
    assert isinstance(preview, bytes)
    assert preview[:2] == b"\xff\xd8"  # JPEG SOI

    img = Image.open(io.BytesIO(preview))
    assert img.width <= 800
    assert img.height <= 600


def test_missing_photo_renders_placeholder(tmp_path: pathlib.Path) -> None:
    template = BUILTIN_TEMPLATES["2x2"]
    renderer = CollageRenderer(template)
    # Only fill 2 of 4 slots
    for i in range(2):
        p = tmp_path / f"photo_{i}.jpg"
        make_test_image(p)
        renderer.add_photo(p, i)

    output = tmp_path / "partial.jpg"
    renderer.render(output)
    assert output.exists()


def test_3strip_template(tmp_path: pathlib.Path) -> None:
    template = BUILTIN_TEMPLATES["3-strip"]
    assert len(template.slots) == 3
    renderer = CollageRenderer(template)
    for i in range(3):
        p = tmp_path / f"photo_{i}.jpg"
        make_test_image(p)
        renderer.add_photo(p, i)
    output = tmp_path / "strip.jpg"
    renderer.render(output)
    img = Image.open(output)
    assert img.size == template.canvas_size


def test_slots_filled_count(tmp_path: pathlib.Path) -> None:
    template = BUILTIN_TEMPLATES["4-strip"]
    renderer = CollageRenderer(template)
    assert renderer.slots_filled == 0
    assert renderer.total_slots == 4
    p = tmp_path / "photo.jpg"
    make_test_image(p)
    renderer.add_photo(p, 0)
    assert renderer.slots_filled == 1
