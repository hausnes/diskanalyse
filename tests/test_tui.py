import asyncio
import os

import pytest
from textual.widgets import Button, DataTable, Input, Static, TabbedContent

from diskanalyse.core import ScanCancelled
from diskanalyse.tui import screens
from diskanalyse.tui.app import DiskanalyseApp
from diskanalyse.tui.screens import ResultScreen, ScanScreen, StartScreen


@pytest.fixture
def tree(tmp_path):
    # Hakeparentesar er gyldige i filnamn, men er òg formatkodar i Textual.
    (tmp_path / "[bold]musikk" / "album").mkdir(parents=True)
    (tmp_path / "[bold]musikk" / "album" / "a.mp3").write_bytes(os.urandom(2_000_000))
    (tmp_path / "film[red].mp4").write_bytes(os.urandom(3_000_000))
    (tmp_path / "liten.txt").write_bytes(b"hei")
    return tmp_path


async def wait_for(pilot, screen_type):
    async with asyncio.timeout(10):
        while not (isinstance(pilot.app.screen, screen_type) and pilot.app.screen.is_mounted):
            await pilot.pause(0.02)
    await pilot.pause()
    return pilot.app.screen


def names(table):
    return [str(table.get_row_at(i)[0]) for i in range(table.row_count)]


async def test_browse_folders(tree):
    app = DiskanalyseApp(str(tree))
    async with app.run_test(size=(120, 40)) as pilot:
        screen = await wait_for(pilot, ResultScreen)
        table = screen.query_one("#dirs", DataTable)
        folder = f"[bold]musikk{os.sep}"
        assert names(table) == ["film[red].mp4", folder, "(mindre filer)"]

        assert table.cursor_row == 0
        assert screen.max_scroll_y == 0  # Berre tabellane skal skrolle, ikkje heile skjermen.

        await pilot.press("enter")  # Ei fil kan ikkje opnast.
        assert screen.current is screen.result.root
        await pilot.press("down", "enter")
        assert screen.current.name == "[bold]musikk"
        assert names(table) == ["..", f"album{os.sep}"]
        await pilot.press("backspace")
        assert screen.current is screen.result.root
        assert names(table)[table.cursor_row] == folder

        await pilot.press("n")
        await wait_for(pilot, StartScreen)


async def test_large_file_limit(tree):
    app = DiskanalyseApp(str(tree))
    async with app.run_test(size=(120, 40)) as pilot:
        screen = await wait_for(pilot, ResultScreen)
        screen.query_one(TabbedContent).active = "tab-files"
        await pilot.pause()
        limit = screen.query_one("#limit", Input)
        files = screen.query_one("#files", DataTable)
        assert not files.get_row_at(0)[0].style

        limit.focus()
        limit.value = "0,0025"
        await pilot.press("enter")
        assert app.large_limit == 2_500_000
        assert files.get_row_at(0)[0].style
        assert not files.get_row_at(1)[0].style

        limit.focus()
        limit.value = "tull"
        await pilot.press("enter")
        assert app.large_limit == 2_500_000


async def test_duplicates(tree):
    (tree / "kopi.mp4").write_bytes((tree / "film[red].mp4").read_bytes())
    app = DiskanalyseApp(str(tree))
    async with app.run_test(size=(120, 40)) as pilot:
        screen = await wait_for(pilot, ResultScreen)
        screen.query_one(TabbedContent).active = "tab-duplicates"
        await pilot.pause()
        await pilot.click("#duplicate-start")
        await pilot.app.workers.wait_for_complete()
        await pilot.pause()
        table = screen.query_one("#duplicates", DataTable)
        rows = [str(table.get_row_at(i)[2]) for i in range(table.row_count)]
        assert rows[0] == "2 like filer"
        assert rows[1].endswith("film[red].mp4") and rows[2].endswith("kopi.mp4")
        assert screen.duplicate_cancel is None


async def test_duplicate_search_can_be_cancelled(tree, monkeypatch):
    def slow_search(files, *, min_size, on_progress, cancel):
        assert cancel.wait(10)
        raise ScanCancelled

    monkeypatch.setattr(screens, "find_duplicates", slow_search)
    app = DiskanalyseApp(str(tree))
    async with app.run_test(size=(120, 40)) as pilot:
        screen = await wait_for(pilot, ResultScreen)
        screen.query_one(TabbedContent).active = "tab-duplicates"
        await pilot.pause()
        # Textual ignorerer klikk så lenge trykkanimasjonen varer.
        screen.query_one("#duplicate-start", Button).active_effect_duration = 0
        await pilot.click("#duplicate-start")
        await pilot.pause()
        assert screen.duplicate_cancel is not None
        await pilot.click("#duplicate-start")
        await pilot.app.workers.wait_for_complete()
        assert "avbrote" in str(screen.query_one("#duplicate-status", Static).content)

        # Å gå bort frå skjermen skal òg stoppe søket.
        await pilot.click("#duplicate-start")
        await pilot.pause()
        cancel = screen.duplicate_cancel
        await pilot.press("n")
        await wait_for(pilot, StartScreen)
        assert cancel.is_set()


async def test_start_from_typed_path(tree):
    app = DiskanalyseApp()
    async with app.run_test(size=(120, 40)) as pilot:
        screen = await wait_for(pilot, StartScreen)
        path = screen.query_one("#path", Input)
        path.focus()
        path.value = str(tree / "finst-ikkje")
        await pilot.press("enter")
        assert isinstance(app.screen, StartScreen)
        path.value = str(tree)
        await pilot.press("enter")
        result = await wait_for(pilot, ResultScreen)
        assert str(tree.name) in str(result.query_one("#summary", Static).content)


async def test_cancel_returns_to_start(tree, monkeypatch):
    def slow_scan(path, *, on_progress, cancel):
        assert cancel.wait(10)
        raise ScanCancelled

    monkeypatch.setattr(screens, "scan", slow_scan)
    app = DiskanalyseApp(str(tree))
    async with app.run_test() as pilot:
        await wait_for(pilot, ScanScreen)
        await pilot.press("escape")
        await wait_for(pilot, StartScreen)


async def test_scan_error_returns_to_start(tree, monkeypatch):
    def failing_scan(path, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(screens, "scan", failing_scan)
    app = DiskanalyseApp(str(tree))
    async with app.run_test() as pilot:
        await wait_for(pilot, StartScreen)
