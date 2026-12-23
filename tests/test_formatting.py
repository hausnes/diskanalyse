import pytest

from diskanalyse.formatting import (
    GB,
    clean,
    format_bar,
    format_percent,
    format_size,
    parse_size,
)


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, "0 B"),
        (999, "999 B"),
        (1500, "1,5 kB"),
        (999_999, "1,0 MB"),
        (292_557_000_000, "292,6 GB"),
        (2 * 10**12, "2,0 TB"),
    ],
)
def test_format_size(size, expected):
    assert format_size(size) == expected


def test_empty_whole_does_not_divide_by_zero():
    assert format_percent(0, 0) == "0,0 %"
    assert format_bar(0, 0, 4) == "░░░░"


def test_clean_replaces_unprintable_characters():
    assert clean("å\x1b[31m\udcff\n") == "å\ufffd[31m\ufffd\ufffd"


def test_parse_size():
    assert parse_size("0,5", GB) == parse_size(" 0.5 ", GB) == 500_000_000
    for bad in ("", "abc", "0", "-1", "nan", "inf"):
        with pytest.raises(ValueError):
            parse_size(bad, GB)
