"""Køyrer terminal-appen utan skjerm, for å sjå at eit ferdigbygd program er komplett."""

import asyncio
import tempfile
from pathlib import Path

from textual.widgets import TabbedContent, TabPane

from .app import DiskanalyseApp
from .screens import ResultScreen


def run() -> None:
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "film.mp4").write_bytes(b"x" * 2_000_000)
        asyncio.run(_run(folder))
    print("OK")


async def _run(folder: str) -> None:
    app = DiskanalyseApp(folder)
    async with asyncio.timeout(60), app.run_test(size=(120, 40)) as pilot:
        while not isinstance(app.screen, ResultScreen):
            await pilot.pause(0.05)
        await pilot.pause()
        if app.screen.result.root.file_count != 1:
            raise RuntimeError("Skanninga fann ikkje testfila")
        for pane in app.screen.query(TabPane):
            app.screen.query_one(TabbedContent).active = pane.id
            await pilot.pause()
