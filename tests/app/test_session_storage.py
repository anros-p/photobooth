"""Tests for SessionStorage photo file management."""
from __future__ import annotations
import pathlib

import pytest

from photobooth_app.storage.session import SessionStorage


def test_new_session_creates_directory(tmp_path: pathlib.Path) -> None:
    storage = SessionStorage(tmp_path)
    session_dir = storage.new_session()
    assert session_dir.exists()
    assert session_dir.is_dir()
    assert str(tmp_path) in str(session_dir)


def test_next_photo_path_increments(tmp_path: pathlib.Path) -> None:
    storage = SessionStorage(tmp_path)
    storage.new_session()
    p1 = storage.next_photo_path()
    p2 = storage.next_photo_path()
    p3 = storage.next_photo_path()
    assert p1.name == "photo_001.jpg"
    assert p2.name == "photo_002.jpg"
    assert p3.name == "photo_003.jpg"
    assert p1.parent == p2.parent == p3.parent


def test_next_photo_path_auto_creates_session(tmp_path: pathlib.Path) -> None:
    storage = SessionStorage(tmp_path)
    path = storage.next_photo_path()
    assert storage.session_dir is not None
    assert path.parent == storage.session_dir


def test_next_collage_path(tmp_path: pathlib.Path) -> None:
    storage = SessionStorage(tmp_path)
    storage.new_session()
    collage = storage.next_collage_path()
    assert collage.name == "collage.jpg"
    assert collage.parent == storage.session_dir


def test_new_session_resets_counter(tmp_path: pathlib.Path) -> None:
    storage = SessionStorage(tmp_path)
    storage.new_session()
    storage.next_photo_path()
    storage.next_photo_path()
    storage.new_session()
    p = storage.next_photo_path()
    assert p.name == "photo_001.jpg"


def test_extension_parameter(tmp_path: pathlib.Path) -> None:
    storage = SessionStorage(tmp_path)
    storage.new_session()
    path = storage.next_photo_path(extension=".cr3")
    assert path.suffix == ".cr3"
