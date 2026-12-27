"""MusicXML to ABC, with Wim Vree's xml2abc (vendor/xml2abc, standard library only)."""

import re
import subprocess
import sys
from pathlib import Path

from book_extraction.batch import Result, convert_all
from book_extraction.book import Book, BookError

VOICE_MARKER = re.compile(r"V:\S+$")


def reflow(text: str) -> str:
    """Break voice bodies at the $ system marks instead of xml2abc's
    character-count wrapping, so lines align between voices.

    xml2abc wraps each voice independently at ~100 chars (with %N measure
    comments), which puts newlines at musically unrelated spots. With
    "I:linebreak $" in the header, physical newlines are ignored by
    renderers, so this is purely cosmetic. Idempotent.
    """
    lines = text.splitlines()
    body = next((i for i, ln in enumerate(lines) if VOICE_MARKER.fullmatch(ln.strip())), None)
    if body is None:
        return text

    out = lines[:body]
    i = body
    while i < len(lines):
        out.append(lines[i].strip())
        i += 1
        music = []
        while i < len(lines) and not VOICE_MARKER.fullmatch(lines[i].strip()):
            music.append(re.sub(r"\s*%\d+\s*$", "", lines[i]).strip())
            i += 1
        joined = re.sub(r"\s+", " ", " ".join(filter(None, music)))
        bars = 0
        for seg in (s.strip() for s in re.split(r"(?<=\$)", joined) if s.strip()):
            bars += len(re.findall(r"\|[|\]:]*", seg))
            out.append(f" {seg} %{bars}")
    return "\n".join(out) + "\n"


def to_abc(root: Path, xml: Path, dst: Path) -> None:
    # not with --fin 3, which writes the printed signs only: a sharp printed in the other voice of
    # the staff does not count for this one in ABC, and its note would lose the pitch
    res = subprocess.run([sys.executable, root / "vendor/xml2abc/xml2abc.py", "-o", dst.parent, xml],
                         capture_output=True, text=True, timeout=60, check=False)
    # xml2abc leaves an empty file for a score without notes
    if not dst.exists() or dst.stat().st_size == 0:
        tail = res.stderr.strip().splitlines()
        raise ValueError(tail[-1] if res.returncode and tail else "no notes (empty score)")
    dst.write_text(reflow(dst.read_text(encoding="utf-8")), encoding="utf-8")


def convert_folder(book: Book, src: str) -> Result:
    """output/<book>/mxl… to the abc… folder of the same name."""
    if not src.startswith("mxl"):
        raise BookError(f"not a MusicXML folder: {src}")
    scores = sorted((book.out / src).glob("*.musicxml"))
    if not scores:
        raise BookError(f"no .musicxml files in {book.out / src}")
    return convert_all(scores, book.out / src.replace("mxl", "abc", 1), ".abc",
                       lambda xml, dst: to_abc(book.root, xml, dst))
