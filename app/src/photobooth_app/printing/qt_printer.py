from __future__ import annotations
import pathlib

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo

from .printer import PrintManager


class QtPrintManager(PrintManager):
    """Cross-platform printing via QPrinter."""

    def list_printers(self) -> list[str]:
        return [info.printerName() for info in QPrinterInfo.availablePrinters()]

    def print_image(
        self,
        image_path: pathlib.Path,
        printer_name: str | None = None,
        copies: int = 1,
    ) -> None:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        if printer_name:
            printer.setPrinterName(printer_name)
        printer.setCopyCount(copies)
        printer.setFullPage(True)

        pixmap = QPixmap(str(image_path))
        if pixmap.isNull():
            raise ValueError(f"Cannot load image for printing: {image_path}")

        painter = QPainter()
        painter.begin(printer)
        rect = painter.viewport()
        scaled = pixmap.scaled(
            rect.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = (rect.width() - scaled.width()) // 2
        y = (rect.height() - scaled.height()) // 2
        painter.drawPixmap(x, y, scaled)
        painter.end()
