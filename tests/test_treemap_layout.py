import os

import pytest

from diskanalyse.core import scan
from diskanalyse.gui.treemap_layout import Rect, layout, squarify
from diskanalyse.presentation import ResultView


def overlap(a, b):
    width = min(a.x + a.width, b.x + b.width) - max(a.x, b.x)
    height = min(a.y + a.height, b.y + b.height) - max(a.y, b.y)
    return max(width, 0) * max(height, 0)


@pytest.mark.parametrize("sizes", [[1], [6, 6, 4, 3, 2, 2, 1], [1000, 1, 1], [5] * 30])
@pytest.mark.parametrize("area", [Rect(0, 0, 600, 400), Rect(10, 20, 50, 900)])
def test_squarify_fills_area_without_overlap(sizes, area):
    rects = squarify(sizes, area)
    assert len(rects) == len(sizes)
    for size, rect in zip(sizes, rects, strict=True):
        assert rect.area == pytest.approx(area.area * size / sum(sizes))
        assert rect.x >= area.x - 1e-6 and rect.y >= area.y - 1e-6
        assert rect.x + rect.width <= area.x + area.width + 1e-6
        assert rect.y + rect.height <= area.y + area.height + 1e-6
    for i, a in enumerate(rects):
        assert all(overlap(a, b) < 1e-6 for b in rects[i + 1 :])


def test_squarify_without_content():
    assert squarify([], Rect(0, 0, 10, 10)) == []
    assert squarify([1], Rect(0, 0, 0, 10)) == []


def test_layout_nests_folders(tmp_path):
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "film.mp4").write_bytes(os.urandom(2_000_000))
    (tmp_path / "bilete.jpg").write_bytes(os.urandom(1_000_000))
    (tmp_path / "tom").mkdir()
    view = ResultView(scan(tmp_path))
    tiles = layout(view, view.result.root, 600, 400)
    labels = [tile.item.label for tile in tiles]
    assert labels.index(f"a{os.sep}") < labels.index(f"b{os.sep}") < labels.index("film.mp4")
    assert f"tom{os.sep}" not in labels
    film = tiles[labels.index("film.mp4")]
    assert film.folder.name == "b"


def test_many_files_do_not_give_unlimited_tiles(tmp_path):
    for number in range(500):
        (tmp_path / f"{number}").write_bytes(b"x" * 5000)
    view = ResultView(scan(tmp_path, record_min_size=1))
    tiles = layout(view, view.result.root, 40, 40)
    assert len(tiles) == 1
    assert tiles[0].item.file_count == 500
    assert layout(view, view.result.root, 0, 0) == []
