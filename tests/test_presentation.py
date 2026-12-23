import os

import pytest

from diskanalyse.core import scan
from diskanalyse.formatting import MB
from diskanalyse.presentation import ResultView


@pytest.mark.parametrize("limit", [1, 3, 100])
def test_folder_items_always_add_up(tmp_path, limit):
    for number in range(4):
        (tmp_path / f"m{number}").mkdir()
        (tmp_path / f"m{number}" / "fil").write_bytes(os.urandom(50_000 * (number + 1)))
    (tmp_path / "stor.bin").write_bytes(os.urandom(1_500_000))
    (tmp_path / "liten.txt").write_bytes(b"hei")
    view = ResultView(scan(tmp_path))
    root = view.result.root
    items = view.folder_items(root, limit)
    assert items[0].label == "stor.bin"
    assert sum(item.allocated for item in items) == root.allocated
    assert sum(item.file_count for item in items) == root.file_count
    assert items[-1].label == ("(mindre filer)" if limit == 100 else "(resten)")


def test_parse_limit_explains_the_minimum(tmp_path):
    view = ResultView(scan(tmp_path))
    assert view.parse_limit("1", MB, "MB") == MB
    for bad in ("0,5", "tull", ""):
        with pytest.raises(ValueError, match="minst 1,0 MB"):
            view.parse_limit(bad, MB, "MB")
