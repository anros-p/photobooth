"""Tests for SessionController state machine (no Qt event loop required)."""
from __future__ import annotations
import pathlib
import sys

import pytest

# Minimal Qt app required for QObject
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from photobooth_camera import CameraBackend, CameraManager
from photobooth_app.config import AppConfig
from photobooth_app.state import SessionController, SessionState


@pytest.fixture
def controller(tmp_path: pathlib.Path) -> SessionController:
    config = AppConfig(storage_dir=str(tmp_path), countdown_seconds=1)
    camera = CameraManager(preferred_backend=CameraBackend.DUMMY)
    return SessionController(config, camera)


def test_initial_state(controller: SessionController) -> None:
    assert controller.state == SessionState.IDLE


def test_start_single_session(controller: SessionController) -> None:
    controller.start_session("single")
    assert controller.state == SessionState.PREVIEW
    assert controller.mode == "single"
    assert controller.session_dir is not None
    assert controller.session_dir.exists()


def test_start_collage_session(controller: SessionController) -> None:
    controller.start_session("collage", template="2x2")
    assert controller.state == SessionState.PREVIEW
    assert controller.mode == "collage"
    assert controller.collage_template_name == "2x2"


def test_full_single_workflow(controller: SessionController, tmp_path: pathlib.Path) -> None:
    states: list[SessionState] = []
    controller.state_changed.connect(lambda old, new: states.append(new))

    controller.start_session("single")
    controller.start_countdown()
    controller.on_capture_triggered()

    photo = tmp_path / "session" / "photo_001.jpg"
    photo.parent.mkdir(parents=True, exist_ok=True)
    photo.write_bytes(b"fake-jpeg")
    controller.on_capture_complete(photo)

    assert controller.state == SessionState.REVIEW
    assert controller.current_photos == [photo]

    controller.accept()
    assert controller.state == SessionState.IDLE


def test_retake_single(controller: SessionController, tmp_path: pathlib.Path) -> None:
    controller.start_session("single")
    controller.start_countdown()
    controller.on_capture_triggered()

    photo = tmp_path / "photo.jpg"
    photo.write_bytes(b"x")
    controller.on_capture_complete(photo)
    assert controller.state == SessionState.REVIEW

    controller.retake()
    assert controller.state == SessionState.PREVIEW
    assert controller.current_photos == []


def test_print_workflow(controller: SessionController, tmp_path: pathlib.Path) -> None:
    controller.start_session("single")
    controller.start_countdown()
    controller.on_capture_triggered()

    photo = tmp_path / "photo.jpg"
    photo.write_bytes(b"x")
    controller.on_capture_complete(photo)

    controller.print_current()
    assert controller.state == SessionState.PRINTING

    controller.on_print_complete()
    assert controller.state == SessionState.IDLE


def test_cancel_from_preview(controller: SessionController) -> None:
    controller.start_session("single")
    assert controller.state == SessionState.PREVIEW
    controller.cancel()
    assert controller.state == SessionState.IDLE


def test_error_and_recover(controller: SessionController) -> None:
    controller.start_session("single")
    controller.set_error("Camera disconnected")
    assert controller.state == SessionState.ERROR
    controller.recover()
    assert controller.state == SessionState.IDLE


def test_gallery_workflow(controller: SessionController) -> None:
    controller.open_gallery()
    assert controller.state == SessionState.GALLERY
    controller.close_gallery()
    assert controller.state == SessionState.IDLE


def test_collage_progress_flow(controller: SessionController, tmp_path: pathlib.Path) -> None:
    """Walk through a full 3-strip collage: 3 shots with progress screens between."""
    controller.start_session("collage", template="3-strip")

    for i in range(3):
        controller.start_countdown()
        controller.on_capture_triggered()
        photo = tmp_path / f"photo_{i}.jpg"
        photo.write_bytes(b"x")
        controller.on_capture_complete(photo)

        if i < 2:
            assert controller.state == SessionState.COLLAGE_PROGRESS
            controller.resume_collage()
        else:
            # After 3rd photo, all slots are filled → COLLAGE_REVIEW
            assert controller.state == SessionState.COLLAGE_REVIEW

    assert len(controller.current_photos) == 3


def test_invalid_transition_raises(controller: SessionController) -> None:
    with pytest.raises(RuntimeError):
        controller.start_countdown()  # can't countdown from IDLE


def test_set_collage_path(controller: SessionController, tmp_path: pathlib.Path) -> None:
    path = tmp_path / "collage.jpg"
    path.write_bytes(b"x")
    controller.set_collage_path(path)
    assert controller.collage_path == path
