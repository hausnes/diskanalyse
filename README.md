# Diskanalyse

Finn ut kva som tek plass på ein disk eller i ei mappe. Skal fungere på macOS, Windows og Linux.
Programmet les berre; det slettar eller endrar aldri filene det analyserer.

## Status

- [x] Kjerne: diskliste, skanning, kategoriar og statistikk
- [ ] Terminal-app (Textual)
- [ ] Duplikatsøk
- [ ] GUI (PySide6)
- [ ] Ferdige programfiler (PyInstaller)

## Utvikling

Krev Python 3.12 eller nyare.

```sh
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
ruff check .
```

Bruk av kjernen:

```python
from diskanalyse.core import list_disks, scan

for disk in list_disks():
    print(disk.mountpoint, disk.used, disk.total)

result = scan("/ei/mappe")
for f in result.largest_files(10):
    print(f.allocated, f.path)
```

## Slik blir storleik rekna

- `size` er den logiske storleiken, `allocated` er plassen fila faktisk tek på disken.
- Symlenkjer blir ikkje følgde, og skanninga held seg på den valde disken.
- Harde lenkjer blir rekna éin gong på macOS og Linux. På Windows blir dei rekna fleire gonger.
- APFS-klonar deler data, men blir rekna fullt ut kvar for seg.
- Skymapper som ikkje er lasta ned, blir hoppa over, slik at skanninga ikkje startar nedlasting.
- På macOS treng terminalen «Full disktilgang» for å sjå alt. Det som ikkje kan lesast, hamnar i
  `result.errors`.
