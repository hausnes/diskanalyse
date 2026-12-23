"""Byggjer programma for dette operativsystemet, prøver dei og pakkar dei.

Køyr frå kvar som helst: python distribution/make.py
Resultatet hamnar i dist/.
"""

import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import distribution
from pathlib import Path

from packaging.requirements import Requirement

from diskanalyse import __version__

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / "dist"
SYSTEM = {"darwin": "macos", "win32": "windows"}.get(sys.platform, "linux")
EXE = ".exe" if SYSTEM == "windows" else ""


def build(output: Path) -> None:
    """Byggjer dei to programma samtidig. Dei er uavhengige av kvarandre."""

    def run(name: str) -> None:
        # PyInstaller toler ikkje at to bygg deler mellomlagring samtidig.
        cache = ROOT / "build" / f"{name}-cache"
        subprocess.run(
            [sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level=WARN"]
            + ["--distpath", str(output), "--workpath", str(ROOT / "build" / name)]
            + [str(HERE / f"{name}.spec")],
            check=True,
            cwd=ROOT,
            env={**os.environ, "PYINSTALLER_CONFIG_DIR": str(cache)},
        )

    with ThreadPoolExecutor() as pool:
        list(pool.map(run, ["tui", "gui"]))


def self_test(output: Path) -> None:
    if SYSTEM == "macos":
        gui = output / "Diskanalyse.app" / "Contents" / "MacOS" / "Diskanalyse-GUI"
    else:
        gui = output / "Diskanalyse-GUI" / f"Diskanalyse-GUI{EXE}"
    programs = [output / f"diskanalyse{EXE}", gui]

    def run(program: Path) -> None:
        subprocess.run([program, "--self-test"], check=True, timeout=180)
        print(f"Sjølvtest OK: {program.name}", flush=True)

    with ThreadPoolExecutor() as pool:
        list(pool.map(run, programs))


def copy_licenses(target: Path) -> None:
    """Ta med lisensane til alle pakkane programma er avhengige av."""
    pending, seen = [("diskanalyse", "gui")], set()
    while pending:
        name, extra = pending.pop()
        if (name, extra) in seen:
            continue
        seen.add((name, extra))
        package = distribution(name)
        for text in package.requires or []:
            needed = Requirement(text)
            if needed.marker is None or needed.marker.evaluate({"extra": extra}):
                pending += [(needed.name.lower(), e) for e in {"", *needed.extras}]
        for file in package.files or []:
            if re.match(r"(licen[sc]e|copying|notice)", file.name, re.IGNORECASE):
                folder = target / name
                folder.mkdir(parents=True, exist_ok=True)
                shutil.copy(file.locate(), folder / file.name)

    # Pakkane til Qt har ikkje med sjølve lisensteksten.
    shutil.copytree(HERE / "qt-lisens", target / "qt-og-pyside6")
    candidates = [Path(sys.base_prefix), Path(shutil.__file__).parent]
    python_license = next(p / "LICENSE.txt" for p in candidates if (p / "LICENSE.txt").exists())
    (target / "python").mkdir()
    shutil.copy(python_license, target / "python")


def archive(output: Path) -> Path:
    if SYSTEM == "linux":
        result = DIST / f"{output.name}.tar.gz"
        with tarfile.open(result, "w:gz") as tar:
            tar.add(output, output.name)
    elif SYSTEM == "macos":
        # ditto tek vare på symlenkjer og signaturar i .app-pakken.
        result = DIST / f"{output.name}.zip"
        subprocess.run(["ditto", "-c", "-k", "--keepParent", output, result], check=True)
    else:
        result = Path(shutil.make_archive(str(output), "zip", DIST, output.name))
    return result


def main() -> None:
    machine = {"amd64": "x64", "x86_64": "x64"}.get(
        platform.machine().lower(), platform.machine().lower()
    )
    output = DIST / f"diskanalyse-{__version__}-{SYSTEM}-{machine}"
    shutil.rmtree(output, ignore_errors=True)
    build(output)
    self_test(output)
    if SYSTEM == "macos":
        # .app-pakken inneheld alt; mappa er berre eit mellomsteg.
        shutil.rmtree(output / "Diskanalyse-GUI")
    shutil.copy(HERE / "LES-MEG.txt", output)
    copy_licenses(output / "lisensar")
    result = archive(output)
    print(f"Ferdig: {result} ({result.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
