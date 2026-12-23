# Oppskrift for GUI-en: ei mappe med program, og på macOS ein .app. Blir køyrd av make.py.
import sys

from diskanalyse import __version__

gui = Analysis(["entry_gui.py"], excludes=["tkinter", "textual", "rich"])
exe = EXE(PYZ(gui.pure), gui.scripts, exclude_binaries=True, name="Diskanalyse-GUI", console=False)
files = COLLECT(exe, gui.binaries, gui.datas, name="Diskanalyse-GUI")

if sys.platform == "darwin":
    reason = "Diskanalyse treng tilgang for å rekne ut kor mykje plass filene tek."
    BUNDLE(
        files,
        name="Diskanalyse.app",
        bundle_identifier="io.github.hausnes.diskanalyse",
        version=__version__,
        info_plist={
            "CFBundleDisplayName": "Diskanalyse",
            "NSHighResolutionCapable": True,
            "NSDesktopFolderUsageDescription": reason,
            "NSDocumentsFolderUsageDescription": reason,
            "NSDownloadsFolderUsageDescription": reason,
            "NSRemovableVolumesUsageDescription": reason,
            "NSNetworkVolumesUsageDescription": reason,
        },
    )
