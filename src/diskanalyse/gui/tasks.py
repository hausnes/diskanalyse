"""Køyrer kjernefunksjonane i ein eigen tråd, så vindauget ikkje frys."""

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from diskanalyse.core import ScanCancelled


class Task(QObject):
    """Kallar `function(*args, on_progress=…, cancel=…, **kwargs)` i bakgrunnen.

    Nøyaktig eitt av signala blir sendt når arbeidet er ferdig. Framdrifta ligg i `latest`, som
    vindauget les med jamne mellomrom.
    """

    finished = Signal(object)
    cancelled = Signal()
    failed = Signal(str)

    def __init__(self, function: Callable, *args, **kwargs) -> None:
        super().__init__()
        self.latest = None
        self._cancel = threading.Event()
        self._call = (function, args, kwargs)
        # Daemon: eit kall som heng i operativsystemet, skal ikkje hindre avslutting.
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def cancel(self) -> None:
        self._cancel.set()

    def wait(self, seconds: float) -> None:
        self._thread.join(seconds)

    def _set_latest(self, progress) -> None:
        self.latest = progress

    def _run(self) -> None:
        function, args, kwargs = self._call
        try:
            result = function(*args, on_progress=self._set_latest, cancel=self._cancel, **kwargs)
        except ScanCancelled:
            self.cancelled.emit()
        except OSError as error:
            self.failed.emit(error.strerror or str(error))
        except Exception as error:
            self.failed.emit(f"Uventa feil: {error!r}")
        else:
            self.finished.emit(result)
