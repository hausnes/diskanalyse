"""Oppstart av GUI-en."""

import sys

from diskanalyse.arguments import parse_arguments


def main() -> None:
    args = parse_arguments("diskanalyse-gui")
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        sys.exit('GUI-en treng PySide6. Installer med: pip install "diskanalyse[gui]"')

    from .main_window import MainWindow

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Diskanalyse")
    if args.self_test:
        from .selftest import run

        run(app)
        return
    window = MainWindow(args.limit)
    window.show()
    if args.path is not None:
        window.scan(args.path)
    sys.exit(app.exec())
