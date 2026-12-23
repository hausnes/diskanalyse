"""Køyrer GUI-en utan å vise vindauget, for å sjå at eit ferdigbygd program er komplett."""

import tempfile
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow
from .pages import ResultPage


def run(app: QApplication) -> None:
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "film.mp4").write_bytes(b"x" * 2_000_000)
        window = MainWindow()
        window.scan(folder)
        deadline = time.monotonic() + 60
        while not isinstance(window.stack.currentWidget(), ResultPage):
            if time.monotonic() > deadline:
                raise TimeoutError("Skanninga vart aldri ferdig")
            app.processEvents()
            time.sleep(0.01)
        page = window.stack.currentWidget()
        if page.result.root.file_count != 1:
            raise RuntimeError("Skanninga fann ikkje testfila")
        for number in range(page.tabs.count()):
            page.tabs.setCurrentIndex(number)
            if window.grab().isNull():
                raise RuntimeError("Vindauget vart ikkje teikna")
        window.close()
