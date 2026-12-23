"""Kommandolinja, som er lik for terminal-appen og GUI-en."""

import argparse
import os

from . import __version__
from .formatting import GB, parse_size


def _limit(text: str) -> int:
    try:
        return parse_size(text, GB)
    except ValueError:
        raise argparse.ArgumentTypeError(f"ugyldig grense: {text!r}") from None


def parse_arguments(program: str) -> argparse.Namespace:
    """Gjev `path` (str eller None), `limit` (byte) og `self_test`."""
    parser = argparse.ArgumentParser(
        prog=program, description="Finn ut kva som tek plass på ein disk eller i ei mappe."
    )
    parser.add_argument(
        "path", nargs="?", metavar="mappe", help="mappe eller disk som skal skannast med ein gong"
    )
    parser.add_argument(
        "--grense",
        dest="limit",
        type=_limit,
        default=GB,
        metavar="GB",
        help="framhev filer på minst så mange GB (standard: 1)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    # Brukt av distribution/make.py for å prøve dei ferdigbygde programma.
    parser.add_argument("--self-test", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.path is not None:
        path = os.path.expanduser(args.path)
        if not os.path.isdir(path):
            parser.error(f"finn ikkje mappa: {args.path}")
        args.path = path
    return args
