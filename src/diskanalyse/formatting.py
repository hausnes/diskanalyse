"""Tekstformat som terminal-appen og GUI-en deler."""

MB = 1000**2
GB = 1000**3


def format_size(size: int) -> str:
    """Storleik i tierpotensar, slik macOS viser det: 1500000 -> "1,5 MB"."""
    if size < 1000:
        return f"{size} B"
    value = float(size)
    for unit in ("kB", "MB", "GB", "TB", "PB"):
        value /= 1000
        if value < 999.95 or unit == "PB":
            break
    return f"{value:.1f} {unit}".replace(".", ",")


def format_count(count: int) -> str:
    return f"{count:,}".replace(",", "\N{NO-BREAK SPACE}")


def format_percent(part: int, whole: int) -> str:
    return f"{100 * part / whole if whole else 0:.1f} %".replace(".", ",")


def format_bar(part: int, whole: int, width: int = 20) -> str:
    filled = round(width * min(part / whole, 1)) if whole else 0
    return "█" * filled + "░" * (width - filled)


def clean(text: str) -> str:
    """Gjer filnamn trygge å vise: kontrollteikn og ugyldig Unicode blir bytte ut."""
    return "".join(c if c.isprintable() else "\N{REPLACEMENT CHARACTER}" for c in text)


def parse_size(text: str, unit: int) -> int:
    """Tolkar "1,5" eller "1.5" i eininga `unit`. Kastar ValueError om talet er ugyldig."""
    value = float(text.strip().replace(",", "."))
    if not 0 < value < 1_000_000:
        raise ValueError("Storleiken må vere eit positivt tal")
    return round(value * unit)
