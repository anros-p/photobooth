from __future__ import annotations
import pathlib
from abc import ABC, abstractmethod


class PrintManager(ABC):
    @abstractmethod
    def list_printers(self) -> list[str]:
        """Return available printer names."""

    @abstractmethod
    def print_image(
        self,
        image_path: pathlib.Path,
        printer_name: str | None = None,
        copies: int = 1,
    ) -> None:
        """Send image_path to the printer."""
