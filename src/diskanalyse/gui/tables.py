"""Ein enkel, sorterbar tabell med søyler for prosentdelar."""

from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeyEvent, QPainter, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
)

from diskanalyse.formatting import format_count, format_percent, format_size

SHARE_WIDTH = 170
_HIGHLIGHT = QColor(251, 179, 21, 60)


@dataclass(slots=True, frozen=True)
class Column:
    title: str
    # "text", "size", "count" eller "share" (tal mellom 0 og 1).
    kind: str = "text"


@dataclass(slots=True, frozen=True)
class Row:
    values: tuple
    target: object = None
    highlight: bool = False


def _format(value, kind: str) -> str:
    if value is None:
        return ""
    if kind == "size":
        return format_size(value)
    if kind == "count":
        return format_count(value)
    if kind == "share":
        return format_percent(value, 1)
    return value


class RowModel(QAbstractTableModel):
    def __init__(self, columns: Sequence[Column], parent=None) -> None:
        super().__init__(parent)
        self.columns = columns
        self.rows: list[Row] = []

    def set_rows(self, rows: list[Row]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self.rows)

    def columnCount(self, parent=None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self.columns)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal or not 0 <= section < len(self.columns):
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return self.columns[section].title
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return self._alignment(section)
        return None

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        value = row.values[index.column()]
        column = self.columns[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            return _format(value, column.kind)
        if role == Qt.ItemDataRole.ToolTipRole and column.kind == "text":
            return value if len(value) > 40 else None
        if role == Qt.ItemDataRole.UserRole:
            return value
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return self._alignment(index.column())
        if row.highlight and role == Qt.ItemDataRole.BackgroundRole:
            return _HIGHLIGHT
        if row.highlight and role == Qt.ItemDataRole.FontRole:
            font = QFont()
            font.setBold(True)
            return font
        return None

    def sort(self, column: int, order=Qt.SortOrder.AscendingOrder) -> None:
        if not 0 <= column < len(self.columns):
            return

        def key(row: Row):
            value = row.values[column]
            return value.casefold() if isinstance(value, str) else (value or 0)

        self.set_rows(sorted(self.rows, key=key, reverse=order == Qt.SortOrder.DescendingOrder))

    def _alignment(self, column: int):
        is_text = self.columns[column].kind == "text"
        side = Qt.AlignmentFlag.AlignLeft if is_text else Qt.AlignmentFlag.AlignRight
        return side | Qt.AlignmentFlag.AlignVCenter


class ShareDelegate(QStyledItemDelegate):
    """Teiknar ei søyle til venstre for prosenten."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        super().paint(painter, option, index)
        share = index.data(Qt.ItemDataRole.UserRole)
        if share is None:
            return
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        role = QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Highlight
        # Utvald rad har ein annan bakgrunn når vindauget ikkje er aktivt.
        is_active = bool(option.state & QStyle.StateFlag.State_Active)
        group = QPalette.ColorGroup.Active if is_active else QPalette.ColorGroup.Inactive
        color = QColor(
            option.palette.color(group if selected else QPalette.ColorGroup.Active, role)
        )
        text_width = option.fontMetrics.horizontalAdvance("100,0 %") + 16
        track = QRectF(option.rect).adjusted(8, 0, -text_width, 0)
        track.setHeight(8)
        track.moveCenter(QRectF(option.rect).center())
        track.moveLeft(option.rect.left() + 8)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        faded = QColor(color)
        faded.setAlpha(45)
        painter.setBrush(faded)
        painter.drawRoundedRect(track, 3, 3)
        track.setWidth(track.width() * min(max(share, 0), 1))
        painter.setBrush(color)
        painter.drawRoundedRect(track, 3, 3)
        painter.restore()


class Table(QTableView):
    """Tabell der Enter og dobbeltklikk sender `opened` med målet til rada."""

    opened = Signal(object)

    def __init__(self, columns: Sequence[Column], stretch: int, parent=None) -> None:
        super().__init__(parent)
        self.rows = RowModel(columns, self)
        self.setModel(self.rows)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTabKeyNavigation(False)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(self.fontMetrics().height() + 10)
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setSortIndicator(-1, Qt.SortOrder.DescendingOrder)
        self.setSortingEnabled(True)
        self._stretch = stretch
        header.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
        for number, column in enumerate(columns):
            if column.kind == "share":
                self.setItemDelegateForColumn(number, ShareDelegate(self))
        self.doubleClicked.connect(lambda index: self._open(index.row()))

    def set_rows(self, rows: list[Row], select: object = None) -> None:
        """Byt innhald. `rows` skal alt liggje i standardrekkjefølgja."""
        self.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.DescendingOrder)
        self.rows.set_rows(rows)
        for number, column in enumerate(self.rows.columns):
            if number == self._stretch:
                continue
            if column.kind == "share":
                self.setColumnWidth(number, SHARE_WIDTH)
            else:
                self.resizeColumnToContents(number)
                self.setColumnWidth(number, min(self.columnWidth(number) + 12, 360))
        if rows:
            selected = 0
            if select is not None:
                selected = next((i for i, row in enumerate(rows) if row.target is select), 0)
            self.selectRow(selected)
            self.scrollTo(self.rows.index(selected, 0))

    def selected_target(self) -> object:
        index = self.currentIndex()
        return self.rows.rows[index.row()].target if index.isValid() else None

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.currentIndex().isValid():
            self._open(self.currentIndex().row())
            return
        super().keyPressEvent(event)

    def _open(self, row: int) -> None:
        target = self.rows.rows[row].target
        if target is not None:
            self.opened.emit(target)
