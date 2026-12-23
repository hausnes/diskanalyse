"""Reknar ut kvar rektangla i treemapen skal liggje. Uavhengig av Qt."""

from collections.abc import Sequence
from dataclasses import dataclass

from diskanalyse.core import DirNode
from diskanalyse.presentation import FolderItem, ResultView

HEADER = 18
_PADDING = 2
_MIN_HEADER_WIDTH = 60
_MIN_HEADER_HEIGHT = 44
_MIN_TILE_AREA = 12  # Kvadratpikslar. Mindre ting blir slått saman.
_MIN_FOLDER_AREA = 80  # Mindre mapper blir ikkje delte opp.


@dataclass(slots=True, frozen=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    @property
    def area(self) -> float:
        return self.width * self.height

    def contains(self, x: float, y: float) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


@dataclass(slots=True, frozen=True)
class Tile:
    rect: Rect
    item: FolderItem
    parent: DirNode
    # Ei ramme har tittel og inneheld andre fliser.
    is_frame: bool = False

    @property
    def folder(self) -> DirNode:
        """Mappa som blir opna når ein klikkar på flisa."""
        return self.item.folder or self.parent


def squarify(sizes: Sequence[float], rect: Rect) -> list[Rect]:
    """Del `rect` etter `sizes` (positive tal, størst først) i mest mogleg kvadratiske bitar."""
    total = sum(sizes)
    if total <= 0 or rect.area <= 0:
        return []
    scale = rect.area / total
    areas = [size * scale for size in sizes]
    result: list[Rect] = []
    x, y, width, height = rect.x, rect.y, rect.width, rect.height
    start = 0
    while start < len(areas):
        side = min(width, height)
        if side <= 0:
            result.extend(Rect(x, y, 0, 0) for _ in areas[start:])
            break
        # Utvid rada så lenge den mest avlange biten blir mindre avlang.
        end = start + 1
        row = areas[start]
        largest = smallest = areas[start]
        worst = _worst(largest, smallest, row, side)
        while end < len(areas):
            area = areas[end]
            candidate = _worst(max(largest, area), min(smallest, area), row + area, side)
            if candidate > worst:
                break
            largest, smallest = max(largest, area), min(smallest, area)
            row += area
            worst = candidate
            end += 1

        thickness = row / side
        offset = 0.0
        for area in areas[start:end]:
            length = area / thickness
            if width >= height:
                result.append(Rect(x, y + offset, thickness, length))
            else:
                result.append(Rect(x + offset, y, length, thickness))
            offset += length
        if width >= height:
            x += thickness
            width -= thickness
        else:
            y += thickness
            height -= thickness
        start = end
    return result


def _worst(largest: float, smallest: float, row: float, side: float) -> float:
    return max(side * side * largest / (row * row), row * row / (side * side * smallest))


def layout(view: ResultView, node: DirNode, width: float, height: float) -> list[Tile]:
    """Flisene for `node`. Ei ramme kjem alltid før flisene ho inneheld."""
    tiles: list[Tile] = []
    stack = [(node, Rect(0, 0, width, height))]
    while stack:
        folder, area = stack.pop()
        items = _merge_tiny(view.folder_items(folder), area)
        rects = squarify([item.allocated for item in items], area)
        for item, rect in zip(items, rects, strict=False):
            child = item.folder
            if child is None or rect.area < _MIN_FOLDER_AREA:
                tiles.append(Tile(rect, item, folder))
            elif rect.width >= _MIN_HEADER_WIDTH and rect.height >= _MIN_HEADER_HEIGHT:
                tiles.append(Tile(rect, item, folder, is_frame=True))
                inner = Rect(
                    rect.x + _PADDING,
                    rect.y + HEADER,
                    rect.width - 2 * _PADDING,
                    rect.height - HEADER - _PADDING,
                )
                stack.append((child, inner))
            else:
                # For smal til tittel, men innhaldet gjev framleis rett farge.
                stack.append((child, rect))
    return tiles


def _merge_tiny(items: list[FolderItem], area: Rect) -> list[FolderItem]:
    total = sum(item.allocated for item in items)
    if total <= 0:
        return []
    limit = total * _MIN_TILE_AREA / area.area if area.area > 0 else total
    large = [item for item in items if item.allocated >= limit and item.allocated > 0]
    size = total - sum(item.allocated for item in large)
    if size > 0:
        count = sum(item.file_count for item in items) - sum(item.file_count for item in large)
        large.append(FolderItem("(mindre filer og mapper)", size, count))
    return sorted(large, key=lambda item: item.allocated, reverse=True)
