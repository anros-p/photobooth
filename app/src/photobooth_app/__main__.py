from __future__ import annotations
import argparse
import pathlib
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description="Photobooth application")
    parser.add_argument(
        "--camera",
        choices=["auto", "gphoto2", "edsdk", "dummy"],
        default=None,
        help="Camera backend (overrides config file)",
    )
    parser.add_argument(
        "--no-fullscreen",
        action="store_true",
        help="Run in windowed mode instead of fullscreen kiosk",
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Path to config.toml",
    )
    args = parser.parse_args()

    from .config import AppConfig

    if args.config:
        config = AppConfig.from_file(pathlib.Path(args.config))
    else:
        config = AppConfig.load()

    if args.camera:
        config.camera_backend = args.camera
    if args.no_fullscreen:
        config.fullscreen = False

    from .app import PhotoboothApp
    app = PhotoboothApp(config)
    sys.exit(app.run())


if __name__ == "__main__":
    main()
