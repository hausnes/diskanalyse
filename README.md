# Diskanalyse

Finn ut kva som tek plass på ein disk eller i ei mappe. Skal fungere på macOS, Windows og Linux.
Programmet les berre; det slettar eller endrar aldri filene det analyserer.

## Status

- [x] Kjerne: diskliste, skanning, kategoriar og statistikk
- [x] Terminal-app (Textual)
- [x] Duplikatsøk
- [x] GUI (PySide6)
- [ ] Ferdige programfiler (PyInstaller)

## Bruk

### GUI

```sh
diskanalyse-gui                # vel disk eller mappe i vindauget
diskanalyse-gui ~/Downloads    # skann ei mappe med ein gong
```

Fana «Mapper» viser mappa som tabell og som treemap, der arealet svarar til plassbruken.
Dobbeltklikk for å opne ei mappe, i tabellen eller i treemapen.

### Terminal

```sh
diskanalyse                    # vel disk eller mappe i appen
diskanalyse ~/Downloads        # skann ei mappe med ein gong
diskanalyse --grense 0,5       # framhev filer på minst 0,5 GB (standard er 1)
```

| Tast | Handling |
|---|---|
| Enter | Vel disk, eller opne mappe |
| Backspace | Gå opp ei mappe |
| Tab, piltastar | Flytt mellom faner og rader |
| Esc | Avbryt skanninga |
| N | Ny analyse |
| Q | Avslutt |

Duplikatsøket startar du sjølv i fana «Duplikat». Det samanliknar først storleik, så litt av
innhaldet og til slutt heile innhaldet (SHA-256). Skyfiler som ikkje er lasta ned, blir hoppa over.
«Å spare» er plassen du frigjer ved å behalde éi fil i kvar gruppe. APFS-klonar deler alt plass, så
dei tel ikkje med der.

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
