import os

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QMessageBox

from diskanalyse.core import Category, ScanCancelled
from diskanalyse.gui import pages
from diskanalyse.gui.main_window import MainWindow
from diskanalyse.gui.pages import ResultPage, ScanPage
from diskanalyse.gui.treemap import _GROUPS


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "&amp;musikk" / "album").mkdir(parents=True)
    (tmp_path / "&amp;musikk" / "album" / "a.mp3").write_bytes(os.urandom(2_000_000))
    data = os.urandom(3_000_000)
    (tmp_path / "film.mp4").write_bytes(data)
    (tmp_path / "kopi.mp4").write_bytes(data)
    (tmp_path / "liten.txt").write_bytes(b"hei")
    return tmp_path


@pytest.fixture
def window(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.show()
    return window


@pytest.fixture
def page(window, tree, qtbot):
    window.scan(str(tree))
    qtbot.waitUntil(lambda: isinstance(window.stack.currentWidget(), ResultPage))
    return window.stack.currentWidget()


def column(table, number=0):
    model = table.model()
    return [model.index(row, number).data() for row in range(model.rowCount())]


def test_browse_folders(page, qtbot):
    folder = f"&amp;musikk{os.sep}"
    assert column(page.folders) == ["film.mp4", "kopi.mp4", folder, "(mindre filer)"]
    page.folders.selectRow(0)
    qtbot.keyClick(page.folders, Qt.Key.Key_Return)  # Ei fil kan ikkje opnast.
    assert page.current is page.result.root

    page.folders.selectRow(2)
    qtbot.keyClick(page.folders, Qt.Key.Key_Return)
    assert page.current.name == "&amp;musikk"
    assert "&amp;amp;musikk" in page.breadcrumb.text()
    assert page.treemap.node is page.current

    page.go_up()
    assert page.current is page.result.root
    assert page.folders.selected_target().name == "&amp;musikk"
    assert not page.up_button.isEnabled()


def test_treemap_opens_folder_on_double_click(page, qtbot):
    page.treemap.grab()
    tile = next(t for t in page.treemap.tiles if t.item.label == "a.mp3")
    assert "Lyd" in page.treemap.tooltip(tile)
    center = QPoint(int(tile.rect.x + tile.rect.width / 2), int(tile.rect.y + tile.rect.height / 2))
    assert page.treemap.tile_at(center.x(), center.y()) is tile
    qtbot.mouseDClick(page.treemap, Qt.MouseButton.LeftButton, pos=center)
    assert page.current.name == "album"


def test_every_category_has_a_color():
    assert set(_GROUPS) == set(Category)


def test_sorting(page):
    page.folders.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    assert column(page.folders)[-1] == "kopi.mp4"
    page.folders.sortByColumn(1, Qt.SortOrder.DescendingOrder)
    assert column(page.folders)[-1] == "(mindre filer)"


def test_large_file_limit(page):
    def highlighted():
        return [row.highlight for row in page.files.rows.rows]

    assert not any(highlighted())
    page.limit_input.setText("0,0025")
    page.limit_input.editingFinished.emit()
    assert highlighted() == [True, True, False, False]
    page.limit_input.setText("tull")
    page.limit_input.editingFinished.emit()
    assert "minst" in page.limit_info.text()
    assert page.large_limit == 2_500_000

    # Å forlate feltet utan å endre grensa skal ikkje nullstille sorteringa.
    page.limit_input.setText("0,0025")
    page.files.sortByColumn(1, Qt.SortOrder.AscendingOrder)
    page.limit_input.editingFinished.emit()
    assert highlighted() == [False, False, True, True]


def test_limit_is_kept_for_next_scan(window, page):
    page.large_limit = 5_000_000
    page.new_scan.emit()
    assert window.large_limit == 5_000_000


def test_duplicates(page, qtbot):
    page.duplicate_button.click()
    qtbot.waitUntil(lambda: page.duplicate_task is None)
    assert page.duplicates.topLevelItemCount() == 1
    group = page.duplicates.topLevelItem(0)
    assert group.childCount() == 2
    assert group.child(0).text(0).endswith("film.mp4")
    assert page.duplicate_button.text() == "Start søk"


def slow(*args, on_progress, cancel, **kwargs):
    assert cancel.wait(10)
    raise ScanCancelled


def test_cancel_duplicates_and_leave_during_search(window, page, qtbot, monkeypatch):
    monkeypatch.setattr(pages, "find_duplicates", slow)
    page.duplicate_button.click()
    assert page.duplicate_button.text() == "Avbryt"
    page.duplicate_button.click()
    qtbot.waitUntil(lambda: page.duplicate_task is None)
    assert "avbrote" in page.duplicate_status.text()

    page.duplicate_button.click()
    task = page.duplicate_task
    page.new_scan.emit()
    task.wait(5)
    assert not task._thread.is_alive()
    qtbot.wait(20)  # Signal frå tråden må tole at sida er borte.
    assert window.stack.currentWidget() is window.start_page


def test_cancel_scan(window, tree, qtbot, monkeypatch):
    monkeypatch.setattr(pages, "scan", slow)
    window.scan(str(tree))
    scan_page = window.stack.currentWidget()
    assert isinstance(scan_page, ScanPage)
    scan_page.cancel_button.click()
    qtbot.waitUntil(lambda: window.stack.currentWidget() is window.start_page)


def test_closing_window_stops_scan(window, tree, monkeypatch):
    monkeypatch.setattr(pages, "scan", slow)
    window.scan(str(tree))
    task = window.stack.currentWidget().task
    window.close()
    assert not task._thread.is_alive()


def test_missing_folder_shows_error(window, tree, qtbot):
    window.scan(str(tree / "finst-ikkje"))
    qtbot.waitUntil(lambda: bool(window.findChildren(QMessageBox)))
    assert "finst-ikkje" in window.findChildren(QMessageBox)[0].text()
    assert window.stack.currentWidget() is window.start_page
