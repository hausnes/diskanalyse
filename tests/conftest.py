import os

# GUI-testane skal ikkje opne vindauge på skjermen.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
