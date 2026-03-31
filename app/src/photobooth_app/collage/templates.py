from __future__ import annotations
import dataclasses


@dataclasses.dataclass
class PhotoSlot:
    rect: tuple[int, int, int, int]  # x, y, width, height in canvas pixels
    rotation: float = 0.0
    border_width: int = 8
    border_color: str = "#ffffff"


@dataclasses.dataclass
class CollageTemplate:
    name: str
    canvas_size: tuple[int, int]  # width, height (e.g. 1800x1200 for 6x4 at 300 DPI)
    slots: list[PhotoSlot]
    background_color: str = "#1a1a2e"
    padding: int = 20


def _grid_2x2() -> CollageTemplate:
    w, h = 1800, 1200
    pad = 20
    sw = (w - pad * 3) // 2
    sh = (h - pad * 3) // 2
    return CollageTemplate(
        name="2x2 Grid",
        canvas_size=(w, h),
        slots=[
            PhotoSlot(rect=(pad, pad, sw, sh)),
            PhotoSlot(rect=(pad * 2 + sw, pad, sw, sh)),
            PhotoSlot(rect=(pad, pad * 2 + sh, sw, sh)),
            PhotoSlot(rect=(pad * 2 + sw, pad * 2 + sh, sw, sh)),
        ],
    )


def _strip_3() -> CollageTemplate:
    w, h = 600, 1800
    pad = 20
    sh = (h - pad * 4) // 3
    return CollageTemplate(
        name="3-Strip",
        canvas_size=(w, h),
        slots=[
            PhotoSlot(rect=(pad, pad + i * (sh + pad), w - pad * 2, sh))
            for i in range(3)
        ],
    )


def _strip_4() -> CollageTemplate:
    w, h = 600, 2400
    pad = 20
    sh = (h - pad * 5) // 4
    return CollageTemplate(
        name="4-Strip",
        canvas_size=(w, h),
        slots=[
            PhotoSlot(rect=(pad, pad + i * (sh + pad), w - pad * 2, sh))
            for i in range(4)
        ],
    )


BUILTIN_TEMPLATES: dict[str, CollageTemplate] = {
    "2x2": _grid_2x2(),
    "3-strip": _strip_3(),
    "4-strip": _strip_4(),
}
