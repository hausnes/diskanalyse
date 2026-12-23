"""Hovudvindauget, som byter mellom sidene."""

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QMainWindow, QStackedWidget, QWidget

from diskanalyse.core import Disk, ScanResult
from diskanalyse.formatting import GB, clean

from .pages import ResultPage, ScanPage, StartPage, show_error


class MainWindow(QMainWindow):
    def __init__(self, large_limit: int = GB) -> None:
        super().__init__()
        self.large_limit = large_limit
        self.setWindowTitle("Diskanalyse")
        self.resize(1200, 760)
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.start_page = StartPage()
        self.start_page.chosen.connect(self.scan)
        self.stack.addWidget(self.start_page)

    def scan(self, path: str, disk: Disk | None = None) -> None:
        self._remove_current()
        self._path = path
        page = ScanPage(path, disk)
        page.finished.connect(self._show_result)
        page.cancelled.connect(self.show_start)
        page.failed.connect(self._scan_failed)
        self._show(page)
        page.start()

    def show_start(self) -> None:
        self._remove_current()
        self.start_page.refresh()

    def _show_result(self, result: ScanResult) -> None:
        self._remove_current()
        page = ResultPage(result, self.large_limit)
        page.new_scan.connect(self.show_start)
        self._show(page)

    def _scan_failed(self, message: str) -> None:
        self.show_start()
        show_error(self, f"Kan ikkje skanne {clean(self._path)}: {message}")

    def _show(self, page: QWidget) -> None:
        self.stack.addWidget(page)
        self.stack.setCurrentWidget(page)

    def _remove_current(self) -> None:
        """Gå tilbake til startsida, og rydd bort sida som var open."""
        page = self.stack.currentWidget()
        if page is self.start_page:
            return
        page.stop()
        if isinstance(page, ResultPage):
            self.large_limit = page.large_limit
        self.stack.setCurrentWidget(self.start_page)
        self.stack.removeWidget(page)
        page.deleteLater()

    def closeEvent(self, event: QCloseEvent) -> None:
        page = self.stack.currentWidget()
        if page is not self.start_page:
            page.stop()
            task = page.task if isinstance(page, ScanPage) else page.duplicate_task
            if task is not None:
                task.wait(2)
        super().closeEvent(event)
