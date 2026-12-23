"""Dei tre sidene i vindauget: val av mål, skanning og resultat."""

import html

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from diskanalyse.core import (
    DirNode,
    Disk,
    DuplicateResult,
    ScanResult,
    categorize,
    find_duplicates,
    list_disks,
    scan,
)
from diskanalyse.core.categories import extension_of
from diskanalyse.formatting import GB, MB, clean, format_count, format_size
from diskanalyse.presentation import (
    DUPLICATE_HINT,
    MAX_ROWS,
    ResultView,
    duplicate_progress_text,
    duplicate_summary,
)

from .tables import Column, Row, Table
from .tasks import Task
from .treemap import Legend, Treemap

_POLL_MS = 100
_BAR_STEPS = 1000  # QProgressBar toler berre 32-bits tal, så byte må skalerast.


def plain_label(text: str = "", *, wrap: bool = False) -> QLabel:
    """Etikett som aldri tolkar filnamn som HTML."""
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(wrap)
    return label


def title_label(text: str) -> QLabel:
    label = plain_label(text)
    font = QFont(label.font())
    font.setPointSizeF(font.pointSizeF() * 1.4)
    font.setBold(True)
    label.setFont(font)
    return label


class PathLabel(QLabel):
    """Viser ein lang sti på éi linje utan å gjere vindauget breiare."""

    def __init__(self) -> None:
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def set_path(self, path: str) -> None:
        self.setText(
            self.fontMetrics().elidedText(
                clean(path), Qt.TextElideMode.ElideMiddle, max(self.width(), 100)
            )
        )


class StartPage(QWidget):
    # Sti, og disken om heile disken er vald.
    chosen = Signal(str, object)

    def __init__(self) -> None:
        super().__init__()
        self.table = Table(
            [
                Column("Disk"),
                Column("Brukt", "size"),
                Column("Ledig", "size"),
                Column("Totalt", "size"),
                Column("Del brukt", "share"),
                Column("Filsystem"),
            ],
            stretch=0,
        )
        self.table.opened.connect(self._open_disk)
        self.disk_button = QPushButton("Analyser disken")
        self.disk_button.setDefault(True)
        self.disk_button.clicked.connect(lambda: self._open_disk(self.table.selected_target()))
        folder_button = QPushButton("Vel mappe …")
        folder_button.clicked.connect(self._choose_folder)
        refresh_button = QPushButton("Oppdater")
        refresh_button.clicked.connect(self.refresh)

        buttons = QHBoxLayout()
        buttons.addWidget(self.disk_button)
        buttons.addWidget(folder_button)
        buttons.addStretch()
        buttons.addWidget(refresh_button)
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 24, 24, 24)
        box.setSpacing(12)
        box.addWidget(title_label("Kva vil du analysere?"))
        box.addWidget(self.table)
        box.addLayout(buttons)
        box.addWidget(plain_label("Programmet les berre. Ingen filer blir endra eller sletta."))
        self.refresh()

    def refresh(self) -> None:
        disks = list_disks()
        self.table.set_rows(
            [
                Row(
                    (
                        clean(disk.mountpoint),
                        disk.used,
                        disk.free,
                        disk.total,
                        disk.used / disk.total,
                        disk.filesystem,
                    ),
                    disk,
                )
                for disk in disks
            ]
        )
        self.disk_button.setEnabled(bool(disks))

    def _open_disk(self, disk: Disk | None) -> None:
        if disk is not None:
            self.chosen.emit(disk.mountpoint, disk)

    def _choose_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Vel mappe")
        if path:
            self.chosen.emit(path, None)


class ScanPage(QWidget):
    finished = Signal(object)
    cancelled = Signal()
    failed = Signal(str)

    def __init__(self, path: str, disk: Disk | None) -> None:
        super().__init__()
        self.disk = disk
        self.bar = QProgressBar()
        # Utan ein disk veit me ikkje kor mykje som står att. 0 gjev ei rullande søyle.
        self.bar.setRange(0, _BAR_STEPS if disk else 0)
        self.bar.setTextVisible(disk is not None)
        self.counts = plain_label("Startar …")
        self.current = PathLabel()
        self.cancel_button = QPushButton("Avbryt")
        self.cancel_button.clicked.connect(self.cancel)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.cancel)

        box = QVBoxLayout(self)
        box.setContentsMargins(48, 24, 48, 24)
        box.setSpacing(12)
        box.addStretch()
        box.addWidget(title_label(f"Skannar {clean(path)}"))
        box.addWidget(self.bar)
        box.addWidget(self.counts)
        box.addWidget(self.current)
        box.addWidget(self.cancel_button, alignment=Qt.AlignmentFlag.AlignLeft)
        box.addStretch()

        self.task = Task(scan, path)
        self.task.finished.connect(self.finished)
        self.task.cancelled.connect(self.cancelled)
        self.task.failed.connect(self.failed)
        self.timer = QTimer(self, interval=_POLL_MS)
        self.timer.timeout.connect(self._show_progress)

    def start(self) -> None:
        self.timer.start()
        self.task.start()

    def cancel(self) -> None:
        self.cancel_button.setEnabled(False)
        self.task.cancel()

    def stop(self) -> None:
        self.timer.stop()
        self.task.cancel()

    def _show_progress(self) -> None:
        progress = self.task.latest
        if progress is None:
            return
        self.counts.setText(
            f"{format_count(progress.files)} filer, {format_size(progress.allocated)}"
        )
        self.current.set_path(progress.current_path)
        if self.disk and self.disk.used:
            share = min(progress.allocated / self.disk.used, 1)
            self.bar.setValue(int(_BAR_STEPS * share))


class ResultPage(QWidget):
    new_scan = Signal()

    def __init__(self, result: ScanResult, large_limit: int = GB) -> None:
        super().__init__()
        self.result = result
        self.view = ResultView(result)
        self.large_limit = large_limit
        self.current: DirNode = result.root
        self.duplicate_task: Task | None = None

        new_button = QPushButton("Ny analyse")
        new_button.clicked.connect(self.new_scan)
        top = QHBoxLayout()
        top.addWidget(plain_label(self.view.summary(), wrap=True), 1)
        top.addWidget(new_button)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._folder_tab(), "Mapper")
        self.tabs.addTab(self._top_dirs_tab(), "Største mapper")
        self.tabs.addTab(self._files_tab(), "Største filer")
        self.tabs.addTab(self._categories_tab(), "Kategoriar")
        self.tabs.addTab(self._extensions_tab(), "Filtypar")
        self.duplicates_tab = self._duplicates_tab()
        self.tabs.addTab(self.duplicates_tab, "Duplikat")
        notes = self.view.notes()
        self.tabs.addTab(self._notes_tab(notes), f"Merknader ({format_count(len(notes))})")

        box = QVBoxLayout(self)
        box.addLayout(top)
        box.addWidget(self.tabs)
        self.show_folder(result.root)

    def stop(self) -> None:
        if self.duplicate_task is not None:
            self.duplicate_task.cancel()

    def _share(self, allocated: int) -> float:
        total = self.result.root.allocated
        return allocated / total if total else 0

    # Mapper

    def _folder_tab(self) -> QWidget:
        self.up_button = QPushButton("Opp")
        self.up_button.clicked.connect(self.go_up)
        # Stien er HTML med lenkjer. Alle namn må difor gjennom html.escape.
        self.breadcrumb = QLabel()
        self.breadcrumb.setTextFormat(Qt.TextFormat.RichText)
        self.breadcrumb.setWordWrap(True)
        self.breadcrumb.linkActivated.connect(self._open_breadcrumb)
        path_row = QHBoxLayout()
        path_row.addWidget(self.up_button)
        path_row.addWidget(self.breadcrumb, 1)

        self.folders = Table(
            [Column("Namn"), Column("Plass", "size"), Column("Del", "share")]
            + [Column("Filer", "count")],
            stretch=0,
        )
        self.folders.opened.connect(self.show_folder)
        self.treemap = Treemap(self.view)
        self.treemap.opened.connect(self.show_folder)
        right = QWidget()
        right_box = QVBoxLayout(right)
        right_box.setContentsMargins(0, 0, 0, 0)
        right_box.addWidget(self.treemap, 1)
        right_box.addWidget(Legend())
        splitter = QSplitter()
        splitter.addWidget(self.folders)
        splitter.addWidget(right)
        splitter.setSizes([520, 640])
        splitter.setChildrenCollapsible(False)

        page = QWidget()
        box = QVBoxLayout(page)
        box.addLayout(path_row)
        box.addWidget(splitter, 1)
        for key in (Qt.Key.Key_Backspace, "Alt+Up", "Ctrl+Up"):
            shortcut = QShortcut(QKeySequence(key), page, activated=self.go_up)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        return page

    def show_folder(self, node: DirNode, select: DirNode | None = None) -> None:
        self.current = node
        self.up_button.setEnabled(node.parent is not None)
        self._breadcrumb_nodes = []
        step: DirNode | None = node
        while step is not None:
            self._breadcrumb_nodes.insert(0, step)
            step = step.parent
        names = [html.escape(clean(step.name)) for step in self._breadcrumb_nodes]
        links = [f'<a href="{i}">{name}</a>' for i, name in enumerate(names[:-1])]
        self.breadcrumb.setText(" › ".join([*links, f"<b>{names[-1]}</b>"]))

        total = node.allocated
        self.folders.set_rows(
            [
                Row(
                    (
                        item.label,
                        item.allocated,
                        item.allocated / total if total else 0,
                        item.file_count,
                    ),
                    item.folder,
                )
                for item in self.view.folder_items(node)
            ],
            select,
        )
        self.treemap.set_folder(node)

    def go_up(self) -> None:
        if self.current.parent is not None:
            self.show_folder(self.current.parent, select=self.current)

    def _open_breadcrumb(self, link: str) -> None:
        self.show_folder(self._breadcrumb_nodes[int(link)])

    def _top_dirs_tab(self) -> QWidget:
        self.top_dirs = Table(
            [Column("Mappe"), Column("Plass", "size"), Column("Del", "share")]
            + [Column("Filer", "count")],
            stretch=0,
        )
        self.top_dirs.set_rows(
            [
                Row(
                    (clean(d.path), d.allocated, self._share(d.allocated), d.file_count),
                    d,
                )
                for d in self.result.largest_dirs(200)
            ]
        )
        self.top_dirs.opened.connect(self._open_top_dir)
        return self.top_dirs

    def _open_top_dir(self, node: DirNode) -> None:
        self.show_folder(node)
        self.tabs.setCurrentIndex(0)

    # Filer

    def _files_tab(self) -> QWidget:
        self.limit_input = QLineEdit(f"{self.large_limit / GB:g}".replace(".", ","))
        self.limit_input.setFixedWidth(90)
        self.limit_input.editingFinished.connect(self._limit_changed)
        self.limit_info = plain_label()
        row = QHBoxLayout()
        row.addWidget(plain_label("Framhev filer frå (GB):"))
        row.addWidget(self.limit_input)
        row.addWidget(self.limit_info, 1)
        self.files = Table([Column("Fil"), Column("Plass", "size"), Column("Kategori")], stretch=0)
        self._fill_files()
        page = QWidget()
        box = QVBoxLayout(page)
        box.addLayout(row)
        box.addWidget(self.files)
        return page

    def _fill_files(self) -> None:
        self.files.set_rows(
            [
                Row(
                    (clean(f.path), f.allocated, categorize(extension_of(f.name)).value),
                    highlight=f.allocated >= self.large_limit,
                )
                for f in self.result.largest_files(MAX_ROWS)
            ]
        )
        self.limit_info.setText(self.view.large_files_summary(self.large_limit))

    def _limit_changed(self) -> None:
        try:
            limit = self.view.parse_limit(self.limit_input.text(), GB, "GB")
        except ValueError as error:
            self.limit_info.setText(str(error))
            return
        if limit == self.large_limit:
            # Ikkje fyll tabellen på nytt, for då mistar brukaren sorteringa.
            self.limit_info.setText(self.view.large_files_summary(limit))
            return
        self.large_limit = limit
        self._fill_files()

    # Statistikk

    def _categories_tab(self) -> QWidget:
        self.categories = Table(
            [Column("Kategori"), Column("Plass", "size"), Column("Del", "share")]
            + [Column("Filer", "count")],
            stretch=0,
        )
        self.categories.set_rows(
            [
                Row((category.value, s.allocated, self._share(s.allocated), s.count))
                for category, s in self.result.categories().items()
            ]
        )
        return self.categories

    def _extensions_tab(self) -> QWidget:
        table = Table(
            [Column("Filtype"), Column("Kategori"), Column("Plass", "size")]
            + [Column("Del", "share"), Column("Filer", "count")],
            stretch=0,
        )
        items = sorted(
            self.result.extensions.items(), key=lambda item: item[1].allocated, reverse=True
        )
        table.set_rows(
            [
                Row(
                    (
                        clean(extension) or "(inga ending)",
                        categorize(extension).value,
                        s.allocated,
                        self._share(s.allocated),
                        s.count,
                    )
                )
                for extension, s in items[:MAX_ROWS]
            ]
        )
        return table

    def _notes_tab(self, notes: list[tuple[str, str]]) -> QWidget:
        table = Table([Column("Sti"), Column("Årsak")], stretch=0)
        table.set_rows([Row((clean(path), reason)) for reason, path in notes])
        page = QWidget()
        box = QVBoxLayout(page)
        box.addWidget(plain_label(self.view.notes_hint(), wrap=True))
        box.addWidget(table)
        return page

    # Duplikat

    def _duplicates_tab(self) -> QWidget:
        self.duplicate_min = QLineEdit("1")
        self.duplicate_min.setFixedWidth(90)
        self.duplicate_min.returnPressed.connect(self._start_duplicates)
        self.duplicate_button = QPushButton("Start søk")
        self.duplicate_button.clicked.connect(self._toggle_duplicates)
        row = QHBoxLayout()
        row.addWidget(plain_label("Minste filstorleik (MB):"))
        row.addWidget(self.duplicate_min)
        row.addWidget(self.duplicate_button)
        row.addStretch()
        self.duplicate_status = plain_label(DUPLICATE_HINT, wrap=True)
        self.duplicate_path = PathLabel()
        self.duplicate_bar = QProgressBar()
        self.duplicate_bar.setRange(0, _BAR_STEPS)
        self.duplicate_path.hide()
        self.duplicate_bar.hide()
        self.duplicates = QTreeWidget()
        self.duplicates.setHeaderLabels(["Filer", "Å spare", "Storleik per fil"])
        self.duplicates.setAlternatingRowColors(True)
        self.duplicates.setUniformRowHeights(True)
        self.duplicates.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.duplicates.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = self.duplicates.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.duplicate_timer = QTimer(self, interval=_POLL_MS)
        self.duplicate_timer.timeout.connect(self._show_duplicate_progress)

        page = QWidget()
        box = QVBoxLayout(page)
        box.addLayout(row)
        box.addWidget(self.duplicate_status)
        box.addWidget(self.duplicate_path)
        box.addWidget(self.duplicate_bar)
        box.addWidget(self.duplicates, 1)
        return page

    def _toggle_duplicates(self) -> None:
        if self.duplicate_task is None:
            self._start_duplicates()
        else:
            self.duplicate_button.setEnabled(False)
            self.duplicate_task.cancel()

    def _start_duplicates(self) -> None:
        if self.duplicate_task is not None:
            return
        try:
            min_size = self.view.parse_limit(self.duplicate_min.text(), MB, "MB")
        except ValueError as error:
            self.duplicate_status.setText(str(error))
            return
        self.duplicates.clear()
        self.duplicate_status.setText("Startar …")
        self.duplicate_bar.setValue(0)
        self.duplicate_path.setText("")
        self._set_searching(True)
        task = Task(find_duplicates, self.result.recorded_files, min_size=min_size)
        task.finished.connect(self._show_duplicates)
        task.cancelled.connect(self._duplicates_cancelled)
        task.failed.connect(self._duplicates_failed)
        self.duplicate_task = task
        self.duplicate_timer.start()
        task.start()

    def _set_searching(self, searching: bool) -> None:
        self.duplicate_button.setText("Avbryt" if searching else "Start søk")
        self.duplicate_button.setEnabled(True)
        self.duplicate_bar.setVisible(searching)
        self.duplicate_path.setVisible(searching)
        if not searching:
            self.duplicate_timer.stop()
            self.duplicate_task = None

    def _show_duplicate_progress(self) -> None:
        progress = self.duplicate_task.latest if self.duplicate_task else None
        if progress is None:
            return
        self.duplicate_status.setText(duplicate_progress_text(progress))
        self.duplicate_path.set_path(progress.current_path)
        if progress.total:
            self.duplicate_bar.setValue(int(_BAR_STEPS * progress.done / progress.total))

    def _duplicates_cancelled(self) -> None:
        self._set_searching(False)
        self.duplicate_status.setText("Søket vart avbrote.")

    def _duplicates_failed(self, message: str) -> None:
        self._set_searching(False)
        self.duplicate_status.setText(message)

    def _show_duplicates(self, found: DuplicateResult) -> None:
        self._set_searching(False)
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        shown = found.groups[:MAX_ROWS]
        items = []
        for group in shown:
            names = {clean(f.name) for f in group.files}
            name = min(names) + (" m.fl." if len(names) > 1 else "")
            item = QTreeWidgetItem(
                [
                    f"{format_count(len(group.files))} like: {name}",
                    format_size(group.reclaimable),
                    format_size(group.size),
                ]
            )
            item.setTextAlignment(1, right)
            item.setTextAlignment(2, right)
            for record in group.files:
                path = clean(record.path)
                child = QTreeWidgetItem([path])
                child.setToolTip(0, html.escape(path))
                item.addChild(child)
            items.append(item)
        self.duplicates.addTopLevelItems(items)
        for item in items[:20]:
            item.setExpanded(True)
        self.duplicate_status.setText(duplicate_summary(found, len(shown)))


def show_error(parent: QWidget, text: str) -> None:
    box = QMessageBox(QMessageBox.Icon.Warning, "Diskanalyse", text, parent=parent)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    box.open()
