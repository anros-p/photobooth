"""Shared image-related utilities for camera drivers."""
from __future__ import annotations


def jpeg_dimensions(data: bytes) -> tuple[int, int]:
    """Extract (width, height) from a JPEG SOF marker. Returns (0, 0) on failure."""
    try:
        i = 2  # skip SOI marker
        while i < len(data) - 8:
            if data[i] != 0xFF:
                break
            marker = data[i + 1]
            length = int.from_bytes(data[i + 2: i + 4], "big")
            if marker in (0xC0, 0xC1, 0xC2):  # SOF0, SOF1, SOF2
                height = int.from_bytes(data[i + 5: i + 7], "big")
                width  = int.from_bytes(data[i + 7: i + 9], "big")
                return width, height
            i += 2 + length
    except Exception:
        pass
    return 0, 0
