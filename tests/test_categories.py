import pytest

from diskanalyse.core.categories import _EXTENSIONS, Category, categorize, extension_of


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Film.MP4", ".mp4"),
        ("arkiv.tar.gz", ".gz"),
        (".bashrc", ""),
        ("Makefile", ""),
        ("punktum.", ""),
        ("Rapport nr. 4 endeleg", ""),
        ("x." + "a" * 40, ""),
    ],
)
def test_extension_of(name, expected):
    assert extension_of(name) == expected


def test_categorize():
    assert categorize(".mp4") is Category.VIDEO
    assert categorize(".flac") is Category.AUDIO
    assert categorize(".pak") is Category.GAME
    assert categorize("") is Category.OTHER
    assert categorize(".ukjend") is Category.OTHER


def test_no_extension_in_two_categories():
    all_extensions = [ext for exts in _EXTENSIONS.values() for ext in exts.split()]
    assert len(all_extensions) == len(set(all_extensions))
