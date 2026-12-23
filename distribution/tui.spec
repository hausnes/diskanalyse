# Oppskrift for terminal-programmet: éi sjølvstendig fil. Blir køyrd av make.py.
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

tui = Analysis(
    ["entry_tui.py"],
    datas=collect_data_files("diskanalyse", includes=["**/*.tcss"]),
    # Textual lastar widgetane sine dynamisk.
    hiddenimports=collect_submodules("textual.widgets"),
    excludes=["tkinter", "PySide6"],
)
EXE(PYZ(tui.pure), tui.scripts, tui.binaries, tui.datas, name="diskanalyse", console=True)
