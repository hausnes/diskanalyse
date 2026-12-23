"""Treemap: kvart rektangel er ei fil eller mappe, og arealet er plassen ho tek."""

from enum import Enum

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QToolTip, QWidget

from diskanalyse.core import Category, DirNode, categorize
from diskanalyse.core.categories import extension_of
from diskanalyse.formatting import clean, format_count, format_percent, format_size
from diskanalyse.presentation import ResultView

from .treemap_layout import HEADER, Rect, Tile, layout


class ColorGroup(Enum):
    """I ein treemap kan alle fargar bli naboar. Då er berre tre trygge for fargesvake."""

    MEDIA = "Video, lyd og bilete"
    PROGRAMS = "Program, spel og kode"
    DOCUMENTS = "Dokument, data og arkiv"
    OTHER = "Anna og småfiler"


_GROUPS = {
    Category.VIDEO: ColorGroup.MEDIA,
    Category.AUDIO: ColorGroup.MEDIA,
    Category.IMAGE: ColorGroup.MEDIA,
    Category.PROGRAM: ColorGroup.PROGRAMS,
    Category.GAME: ColorGroup.PROGRAMS,
    Category.CODE: ColorGroup.PROGRAMS,
    Category.FONT: ColorGroup.PROGRAMS,
    Category.DOCUMENT: ColorGroup.DOCUMENTS,
    Category.DATA: ColorGroup.DOCUMENTS,
    Category.ARCHIVE: ColorGroup.DOCUMENTS,
    Category.DISK_IMAGE: ColorGroup.DOCUMENTS,
    Category.OTHER: ColorGroup.OTHER,
}

# Fargane for lys og mørk modus er valde og kontrollerte kvar for seg.
_LIGHT = {
    ColorGroup.MEDIA: "#257de0",
    ColorGroup.PROGRAMS: "#f47230",
    ColorGroup.DOCUMENTS: "#00b894",
    ColorGroup.OTHER: "#c2c2c2",
    "surface": "#ffffff",
    "frame": "#e7e7e7",
    "text": "#191919",
}
_DARK = {
    ColorGroup.MEDIA: "#338ced",
    ColorGroup.PROGRAMS: "#e76624",
    ColorGroup.DOCUMENTS: "#00a888",
    ColorGroup.OTHER: "#474747",
    "surface": "#191919",
    "frame": "#303030",
    "text": "#efefef",
}


def theme_colors() -> dict:
    is_dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    return _DARK if is_dark else _LIGHT


def color_group(tile: Tile) -> ColorGroup:
    if tile.item.file is None:
        return ColorGroup.OTHER
    return _GROUPS[categorize(extension_of(tile.item.file.name))]


class Treemap(QWidget):
    opened = Signal(object)

    def __init__(self, view: ResultView, parent=None) -> None:
        super().__init__(parent)
        self.view = view
        self.node: DirNode = view.result.root
        self.tiles: list[Tile] = []
        self._pixmap: QPixmap | None = None
        self._hovered: Tile | None = None
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName("Treemap over plassbruk. Tabellen ved sida av viser det same.")
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._invalidate)

    def minimumSizeHint(self) -> QSize:
        return QSize(240, 200)

    def sizeHint(self) -> QSize:
        return QSize(560, 480)

    def set_folder(self, node: DirNode) -> None:
        self.node = node
        self._invalidate()

    def _invalidate(self) -> None:
        self._pixmap = None
        self._hovered = None
        self.update()

    def tile_at(self, x: float, y: float) -> Tile | None:
        # Innhaldet ligg etter ramma si, så det inste treffet kjem først baklengs.
        return next((tile for tile in reversed(self.tiles) if tile.rect.contains(x, y)), None)

    def resizeEvent(self, event) -> None:
        self._invalidate()

    def paintEvent(self, event) -> None:
        if self._pixmap is None or self._pixmap.devicePixelRatio() != self.devicePixelRatioF():
            self._pixmap = self._render()
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._pixmap)
        if self._hovered is not None:
            painter.setPen(QPen(QColor(theme_colors()["text"]), 2))
            painter.drawRect(_to_qrect(self._hovered.rect).adjusted(1, 1, -1, -1))

    def _render(self) -> QPixmap:
        colors = theme_colors()
        ratio = self.devicePixelRatioF()
        pixmap = QPixmap(self.size() * ratio)
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(QColor(colors["surface"]))
        self.tiles = layout(self.view, self.node, self.width(), self.height())
        painter = QPainter(pixmap)
        if not self.tiles:
            painter.setPen(QColor(colors["text"]))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Mappa er tom")
        for tile in self.tiles:
            self._draw(painter, tile, colors)
        painter.end()
        return pixmap

    def _draw(self, painter: QPainter, tile: Tile, colors: dict) -> None:
        rect = _to_qrect(tile.rect)
        gap = 1 if min(rect.width(), rect.height()) > 8 else 0.5
        rect.adjust(gap, gap, -gap, -gap)
        if tile.is_frame:
            painter.fillRect(rect, QColor(colors["frame"]))
            painter.setPen(QColor(colors["text"]))
            title = QRectF(rect.x() + 4, rect.y(), rect.width() - 8, HEADER - 1)
            text = f"{tile.item.label}  {format_size(tile.item.allocated)}"
            self._text(painter, title, text)
            return

        group = color_group(tile)
        painter.fillRect(rect, QColor(colors[group]))
        line = painter.fontMetrics().height()
        if rect.width() < 48 or rect.height() < line + 4:
            return
        painter.setPen(QColor(colors["text"] if group is ColorGroup.OTHER else "#ffffff"))
        label = QRectF(rect.x() + 5, rect.y() + 2, rect.width() - 10, line)
        self._text(painter, label, tile.item.label)
        if rect.height() >= 2 * line + 4:
            self._text(painter, label.translated(0, line), format_size(tile.item.allocated))

    @staticmethod
    def _text(painter: QPainter, rect: QRectF, text: str) -> None:
        elided = painter.fontMetrics().elidedText(
            text, Qt.TextElideMode.ElideRight, int(rect.width())
        )
        painter.drawText(
            rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine,
            elided,
        )

    def tooltip(self, tile: Tile) -> str:
        item = tile.item
        share = format_percent(item.allocated, self.node.allocated)
        lines = [item.label, f"{format_size(item.allocated)} ({share})"]
        if item.file is not None:
            lines.append(categorize(extension_of(item.file.name)).value)
        else:
            lines.append(f"{format_count(item.file_count)} filer")
        if tile.parent is not self.node:
            lines.append(f"I {clean(tile.parent.path)}")
        return "\n".join(lines)

    def mouseMoveEvent(self, event) -> None:
        position: QPointF = event.position()
        tile = self.tile_at(position.x(), position.y())
        if tile is not self._hovered:
            self._hovered = tile
            self.update()
        if tile is None:
            QToolTip.hideText()
        else:
            QToolTip.showText(event.globalPosition().toPoint(), self.tooltip(tile), self)

    def leaveEvent(self, event: QEvent) -> None:
        self._hovered = None
        self.update()

    def mouseDoubleClickEvent(self, event) -> None:
        tile = self.tile_at(event.position().x(), event.position().y())
        if tile is not None and tile.folder is not self.node:
            self.opened.emit(tile.folder)


class _Swatch(QWidget):
    def __init__(self, group: ColorGroup) -> None:
        super().__init__()
        self.group = group
        self.setFixedSize(12, 12)

    def paintEvent(self, event) -> None:
        QPainter(self).fillRect(self.rect(), QColor(theme_colors()[self.group]))


class Legend(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        for group in ColorGroup:
            row.addWidget(_Swatch(group))
            row.addWidget(QLabel(group.value))
            row.addSpacing(8)
        row.addStretch()


def _to_qrect(rect: Rect) -> QRectF:
    return QRectF(rect.x, rect.y, rect.width, rect.height)
