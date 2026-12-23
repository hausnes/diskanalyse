"""Sorterer filtypar i kategoriar."""

import os
from enum import Enum


class Category(Enum):
    VIDEO = "Video"
    AUDIO = "Lyd"
    IMAGE = "Bilete"
    DOCUMENT = "Dokument"
    CODE = "Kode"
    ARCHIVE = "Arkiv"
    DISK_IMAGE = "Diskbilete"
    PROGRAM = "Program og bibliotek"
    GAME = "Speldata"
    DATA = "Data og databasar"
    FONT = "Skrifttypar"
    OTHER = "Anna"


_EXTENSIONS = {
    Category.VIDEO: "mp4 m4v mov avi mkv webm wmv flv mpg mpeg m2ts mts 3gp vob ogv",
    Category.AUDIO: "mp3 m4a m4b aac wav flac ogg oga opus wma aif aiff caf mid midi",
    Category.IMAGE: (
        "jpg jpeg png gif bmp tif tiff webp heic heif avif svg ico icns psd ai raw cr2 cr3 nef arw "
        "dng orf rw2 raf xcf"
    ),
    Category.DOCUMENT: (
        "pdf doc docx dotx odt rtf txt md tex xls xlsx xlsm ods csv ppt pptx odp key numbers pages "
        "epub mobi azw3 eml msg"
    ),
    # .ts kan òg vere video (MPEG-TS), men er langt oftare TypeScript.
    Category.CODE: (
        "py pyc pyi ipynb js mjs cjs jsx ts tsx html htm css scss less java kt kts c h cc cpp cxx "
        "hpp cs go rs rb php swift m mm sh zsh bash ps1 bat cmd sql r lua pl dart vue svelte map "
        "json yaml yml toml xml ini"
    ),
    Category.ARCHIVE: "zip rar 7z tar gz tgz bz2 tbz2 xz txz zst lz4 cab jar war whl",
    Category.DISK_IMAGE: "iso img dmg vhd vhdx vmdk vdi qcow2 sparseimage",
    Category.PROGRAM: (
        "exe dll msi msix sys so dylib a o lib obj apk aab ipa pkg deb rpm appimage node wasm"
    ),
    # Generelle endingar som .archive er med fordi store filer med dei nesten alltid er spel.
    Category.GAME: (
        "pak archive bif vpk bsa ba2 ucas utoc uasset umap assets ress bank wad pck rpf forge gcf"
    ),
    Category.DATA: (
        "db sqlite sqlite3 mdb accdb parquet feather arrow h5 hdf5 npy npz pkl dat bin log bak "
        "safetensors gguf onnx pt pth"
    ),
    Category.FONT: "ttf otf ttc woff woff2",
}

_BY_EXTENSION = {
    f".{ext}": category for category, exts in _EXTENSIONS.items() for ext in exts.split()
}

_MAX_EXTENSION_LENGTH = 16


def extension_of(name: str) -> str:
    """Filendinga med små bokstavar og punktum, eller "" om fila ikkje har noka."""
    ext = os.path.splitext(name)[1].lower()
    # "Rapport nr. 4 endeleg" og liknande er ikkje ei ekte filending.
    if len(ext) < 2 or len(ext) > _MAX_EXTENSION_LENGTH or " " in ext:
        return ""
    return ext


def categorize(extension: str) -> Category:
    return _BY_EXTENSION.get(extension, Category.OTHER)
