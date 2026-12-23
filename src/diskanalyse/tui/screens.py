"""Skjermane i terminal-appen: val av mål, skanning og resultat."""

import asyncio
import os
import threading

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    ProgressBar,
    Static,
    TabbedContent,
    TabPane,
)

from diskanalyse.core import (
    DirNode,
    Disk,
    DuplicateProgress,
    DuplicateResult,
    Progress,
    ScanCancelled,
    ScanResult,
    categorize,
    find_duplicates,
    list_disks,
    scan,
)
from diskanalyse.core.categories import extension_of
from diskanalyse.formatting import (
    GB,
    MB,
    clean,
    format_bar,
    format_count,
    format_percent,
    format_size,
)
from diskanalyse.presentation import (
    DUPLICATE_HINT,
    MAX_ROWS,
    ResultView,
    duplicate_progress_text,
    duplicate_summary,
)


def right(text: str) -> Text:
    return Text(text, justify="right")


def add_columns(table: DataTable, *names: str) -> None:
    table.cursor_type = "row"
    table.zebra_stripes = True
    table.add_columns(*names)


class StartScreen(Screen[None]):
    BINDINGS = [("r", "refresh_disks", "Oppdater")]

    def compose(self) -> ComposeResult:
        yield Header()
        yield Label("Vel ein disk", classes="title")
        yield DataTable(id="disks")
        yield Label("… eller skriv stien til ei mappe", classes="title")
        yield Input(placeholder="~/Downloads", id="path")
        yield Label("Programmet les berre. Ingen filer blir endra eller sletta.", classes="hint")
        yield Footer()

    def on_mount(self) -> None:
        add_columns(self.query_one(DataTable), "Disk", "Brukt", "Ledig", "Totalt", "", "Filsystem")
        self.action_refresh_disks()
        self.query_one(DataTable).focus()

    def action_refresh_disks(self) -> None:
        self.disks = list_disks()
        table = self.query_one(DataTable)
        table.clear()
        for disk in self.disks:
            table.add_row(
                Text(clean(disk.mountpoint)),
                right(format_size(disk.used)),
                right(format_size(disk.free)),
                right(format_size(disk.total)),
                f"{format_bar(disk.used, disk.total)} {format_percent(disk.used, disk.total)}",
                disk.filesystem,
            )

    @on(DataTable.RowSelected, "#disks")
    def disk_selected(self, event: DataTable.RowSelected) -> None:
        disk = self.disks[event.cursor_row]
        self.app.push_screen(ScanScreen(disk.mountpoint, disk))

    @on(Input.Submitted, "#path")
    def path_submitted(self, event: Input.Submitted) -> None:
        path = os.path.expanduser(event.value.strip())
        if not path:
            return
        if not os.path.isdir(path):
            self.notify(f"Finn ikkje mappa: {clean(path)}", severity="error", markup=False)
            return
        self.app.push_screen(ScanScreen(path))


class ScanScreen(Screen[None]):
    BINDINGS = [("escape", "cancel", "Avbryt")]

    def __init__(self, path: str, disk: Disk | None = None) -> None:
        super().__init__()
        self.path = path
        self.disk = disk
        self.cancel_event = threading.Event()
        # Skannetråden skriv, og skjermen les med jamne mellomrom.
        self.latest: Progress | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        with Vertical(id="scan-box"):
            yield Static(Text(f"Skannar {clean(self.path)}"))
            # Utan ein disk veit me ikkje kor mykje som står att.
            yield ProgressBar(
                total=self.disk.used if self.disk else None,
                show_eta=False,
                show_percentage=self.disk is not None,
            )
            yield Static("", id="counts")
            yield Static("", id="current")
            yield Button("Avbryt", id="cancel", variant="error")
        yield Footer()

    def on_mount(self) -> None:
        self.set_interval(0.2, self._show_progress)
        self._scan()

    def on_unmount(self) -> None:
        self.cancel_event.set()

    def _set_latest(self, progress: Progress) -> None:
        self.latest = progress

    def _show_progress(self) -> None:
        progress = self.latest
        if progress is None:
            return
        self.query_one("#counts", Static).update(
            f"{format_count(progress.files)} filer, {format_size(progress.allocated)}"
        )
        self.query_one("#current", Static).update(
            Text(clean(progress.current_path), overflow="ellipsis", no_wrap=True)
        )
        if self.disk:
            self.query_one(ProgressBar).update(progress=min(progress.allocated, self.disk.used))

    @work
    async def _scan(self) -> None:
        try:
            result = await asyncio.to_thread(
                scan, self.path, on_progress=self._set_latest, cancel=self.cancel_event
            )
        except ScanCancelled:
            self.app.pop_screen()
        except OSError as error:
            self.notify(
                f"Kan ikkje opne mappa: {error.strerror or error}", severity="error", markup=False
            )
            self.app.pop_screen()
        else:
            self.app.switch_screen(ResultScreen(result))

    @on(Button.Pressed, "#cancel")
    def action_cancel(self) -> None:
        self.cancel_event.set()


class ResultScreen(Screen[None]):
    BINDINGS = [
        ("backspace", "go_up", "Opp ei mappe"),
        ("n", "new_scan", "Ny analyse"),
    ]

    def __init__(self, result: ScanResult) -> None:
        super().__init__()
        self.result = result
        self.current = result.root
        # Det kvar rad i mappetabellen peikar på. None er rader ein ikkje kan opne.
        self.targets: list[DirNode | None] = []
        self.view = ResultView(result)
        # Finst berre medan eit duplikatsøk er i gang.
        self.duplicate_cancel: threading.Event | None = None
        self.duplicate_progress: DuplicateProgress | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(Text(self.view.summary()), id="summary")
        notes = len(self.view.notes())
        with TabbedContent():
            with TabPane("Mapper", id="tab-dirs"):
                yield Static("", id="breadcrumb")
                yield DataTable(id="dirs")
            with TabPane("Største mapper", id="tab-top-dirs"):
                yield DataTable(id="top-dirs")
            with TabPane("Største filer", id="tab-files"):
                with Horizontal(id="limit-row"):
                    yield Label("Framhev filer frå (GB):")
                    limit = f"{self.app.large_limit / GB:g}".replace(".", ",")
                    yield Input(limit, id="limit")
                    yield Label("", id="limit-info")
                yield DataTable(id="files")
            with TabPane("Kategoriar", id="tab-categories"):
                yield DataTable(id="categories")
            with TabPane("Filtypar", id="tab-extensions"):
                yield DataTable(id="extensions")
            with TabPane("Duplikat", id="tab-duplicates"):
                with Horizontal(id="duplicate-row"):
                    yield Label("Minste filstorleik (MB):")
                    yield Input("1", id="duplicate-min")
                    yield Button("Start søk", id="duplicate-start", variant="primary")
                yield Static(DUPLICATE_HINT, id="duplicate-status")
                yield ProgressBar(show_eta=False, id="duplicate-bar")
                yield DataTable(id="duplicates")
            with TabPane(f"Merknader ({format_count(notes)})", id="tab-notes"):
                yield Static(self.view.notes_hint(), classes="hint")
                yield DataTable(id="notes")
        yield Footer()

    def on_mount(self) -> None:
        add_columns(self.query_one("#dirs", DataTable), "Namn", "Plass", "Del", "", "Filer")
        self._fill_top_dirs()
        add_columns(self.query_one("#files", DataTable), "Plass", "Kategori", "Fil")
        self._fill_files()
        self._fill_categories()
        self._fill_extensions()
        self._fill_notes()
        add_columns(self.query_one("#duplicates", DataTable), "Å spare", "Storleik", "Fil")
        self.query_one("#duplicate-bar").display = False
        self.set_interval(0.2, self._show_duplicate_progress)
        self._show_dir(self.result.root)
        self.query_one("#dirs").focus()

    # Mapper

    def _show_dir(self, node: DirNode, select: DirNode | None = None) -> None:
        self.current = node
        self.query_one("#breadcrumb", Static).update(Text(clean(node.path)))
        table = self.query_one("#dirs", DataTable)
        table.clear()
        self.targets = []

        if node.parent is not None:
            self.targets.append(node.parent)
            table.add_row("..", "", "", "", "")

        for item in self.view.folder_items(node):
            self.targets.append(item.folder)
            table.add_row(
                Text(item.label),
                right(format_size(item.allocated)),
                right(format_percent(item.allocated, node.allocated)),
                format_bar(item.allocated, node.allocated),
                right(format_count(item.file_count)),
            )

        if select is not None and select in self.targets:
            table.move_cursor(row=self.targets.index(select))

    @on(DataTable.RowSelected, "#dirs")
    def dir_selected(self, event: DataTable.RowSelected) -> None:
        target = self.targets[event.cursor_row]
        if target is not None and target is self.current.parent:
            self.action_go_up()
        elif target is not None:
            self._show_dir(target)

    def action_go_up(self) -> None:
        if self.current.parent is not None:
            self._show_dir(self.current.parent, select=self.current)

    @on(DataTable.RowSelected, "#top-dirs")
    def top_dir_selected(self, event: DataTable.RowSelected) -> None:
        self._show_dir(self.top_dirs[event.cursor_row])
        self.query_one(TabbedContent).active = "tab-dirs"
        self.query_one("#dirs").focus()

    def _fill_top_dirs(self) -> None:
        table = self.query_one("#top-dirs", DataTable)
        add_columns(table, "Plass", "Del", "Filer", "Mappe")
        self.top_dirs = self.result.largest_dirs(200)
        for node in self.top_dirs:
            table.add_row(
                right(format_size(node.allocated)),
                right(format_percent(node.allocated, self.result.root.allocated)),
                right(format_count(node.file_count)),
                Text(clean(node.path)),
            )

    # Filer

    def _fill_files(self) -> None:
        limit = self.app.large_limit
        table = self.query_one("#files", DataTable)
        table.clear()
        for record in self.result.largest_files(MAX_ROWS):
            style = "bold yellow" if record.allocated >= limit else ""
            table.add_row(
                Text(format_size(record.allocated), style=style, justify="right"),
                Text(categorize(extension_of(record.name)).value, style=style),
                Text(clean(record.path), style=style),
            )
        self.query_one("#limit-info", Label).update(self.view.large_files_summary(limit))

    @on(Input.Submitted, "#limit")
    def limit_changed(self, event: Input.Submitted) -> None:
        try:
            limit = self.view.parse_limit(event.value, GB, "GB")
        except ValueError as error:
            self.notify(str(error), severity="error")
            return
        self.app.large_limit = limit
        self._fill_files()
        self.query_one("#files").focus()

    # Duplikat

    def on_unmount(self) -> None:
        if self.duplicate_cancel is not None:
            self.duplicate_cancel.set()

    @on(Button.Pressed, "#duplicate-start")
    @on(Input.Submitted, "#duplicate-min")
    def toggle_duplicates(self, event: Button.Pressed | Input.Submitted) -> None:
        if self.duplicate_cancel is not None:
            if isinstance(event, Button.Pressed):
                self.duplicate_cancel.set()
            return
        try:
            text = self.query_one("#duplicate-min", Input).value
            min_size = self.view.parse_limit(text, MB, "MB")
        except ValueError as error:
            self.notify(str(error), severity="error")
            return
        self.duplicate_cancel = threading.Event()
        self._find_duplicates(min_size, self.duplicate_cancel)

    def _set_duplicate_progress(self, progress: DuplicateProgress) -> None:
        self.duplicate_progress = progress

    def _show_duplicate_progress(self) -> None:
        progress = self.duplicate_progress
        if self.duplicate_cancel is None or progress is None:
            return
        self.query_one("#duplicate-status", Static).update(
            Text(
                f"{duplicate_progress_text(progress)}  {clean(progress.current_path)}",
                overflow="ellipsis",
                no_wrap=True,
            )
        )
        self.query_one("#duplicate-bar", ProgressBar).update(
            total=progress.total or 1, progress=progress.done
        )

    @work
    async def _find_duplicates(self, min_size: int, cancel: threading.Event) -> None:
        button = self.query_one("#duplicate-start", Button)
        bar = self.query_one("#duplicate-bar", ProgressBar)
        status = self.query_one("#duplicate-status", Static)
        button.label = "Avbryt"
        button.variant = "error"
        bar.display = True
        status.update("Startar …")
        self.query_one("#duplicates", DataTable).clear()
        try:
            found = await asyncio.to_thread(
                find_duplicates,
                self.result.recorded_files,
                min_size=min_size,
                on_progress=self._set_duplicate_progress,
                cancel=cancel,
            )
        except ScanCancelled:
            status.update("Søket vart avbrote.")
        else:
            self._fill_duplicates(found)
        self.duplicate_cancel = None
        self.duplicate_progress = None
        button.label = "Start søk"
        button.variant = "primary"
        bar.display = False

    def _fill_duplicates(self, found: DuplicateResult) -> None:
        table = self.query_one("#duplicates", DataTable)
        shown = 0
        for group in found.groups:
            if table.row_count + len(group.files) + 1 > MAX_ROWS and shown:
                break
            table.add_row(
                Text(format_size(group.reclaimable), style="bold yellow", justify="right"),
                Text(format_size(group.size), style="bold", justify="right"),
                Text(f"{format_count(len(group.files))} like filer", style="bold"),
            )
            for record in group.files[:MAX_ROWS]:
                table.add_row("", "", Text(f"  {clean(record.path)}"))
            shown += 1

        self.query_one("#duplicate-status", Static).update(duplicate_summary(found, shown))

    # Statistikk

    def _fill_categories(self) -> None:
        table = self.query_one("#categories", DataTable)
        add_columns(table, "Kategori", "Plass", "Del", "", "Filer")
        total = self.result.root.allocated
        for category, stats in self.result.categories().items():
            table.add_row(
                category.value,
                right(format_size(stats.allocated)),
                right(format_percent(stats.allocated, total)),
                format_bar(stats.allocated, total),
                right(format_count(stats.count)),
            )

    def _fill_extensions(self) -> None:
        table = self.query_one("#extensions", DataTable)
        add_columns(table, "Filtype", "Kategori", "Plass", "Del", "Filer")
        items = sorted(
            self.result.extensions.items(), key=lambda item: item[1].allocated, reverse=True
        )
        for extension, stats in items[:MAX_ROWS]:
            table.add_row(
                Text(clean(extension) or "(inga ending)"),
                categorize(extension).value,
                right(format_size(stats.allocated)),
                right(format_percent(stats.allocated, self.result.root.allocated)),
                right(format_count(stats.count)),
            )

    def _fill_notes(self) -> None:
        table = self.query_one("#notes", DataTable)
        add_columns(table, "Årsak", "Sti")
        rows = self.view.notes()
        for reason, path in rows[:MAX_ROWS]:
            table.add_row(Text(reason), Text(clean(path)))
        if len(rows) > MAX_ROWS:
            table.add_row("…", f"og {format_count(len(rows) - MAX_ROWS)} til")

    def action_new_scan(self) -> None:
        self.app.pop_screen()
