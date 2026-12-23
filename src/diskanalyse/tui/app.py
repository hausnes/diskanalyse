"""Oppstart av terminal-appen."""

from textual.app import App

from diskanalyse.arguments import parse_arguments
from diskanalyse.formatting import GB

from .screens import ScanScreen, StartScreen


class DiskanalyseApp(App[None]):
    TITLE = "Diskanalyse"
    CSS_PATH = "app.tcss"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [("q", "quit", "Avslutt")]

    def __init__(self, path: str | None = None, large_limit: int = GB) -> None:
        super().__init__()
        self.start_path = path
        self.large_limit = large_limit

    def on_mount(self) -> None:
        self.push_screen(StartScreen())
        if self.start_path is not None:
            self.push_screen(ScanScreen(self.start_path))


def main() -> None:
    args = parse_arguments("diskanalyse")
    if args.self_test:
        from .selftest import run

        run()
        return
    DiskanalyseApp(args.path, args.limit).run()
