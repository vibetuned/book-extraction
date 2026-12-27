"""Scores the publisher supplies with the text: .mxl files and MIDI files."""

import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from book_extraction.batch import Result, convert_all
from book_extraction.book import Book, BookError


def unpack_mxl(mxl: Path, dst: Path) -> None:
    """.mxl is a zip; META-INF/container.xml names the score in it. Lossless."""
    with zipfile.ZipFile(mxl) as zf:
        rootfile = ET.fromstring(zf.read("META-INF/container.xml")).find(".//{*}rootfile")
        dst.write_bytes(zf.read(rootfile.get("full-path")))


def midi_to_musicxml(mid: Path, dst: Path) -> None:
    """MIDI carries a performance, not engraving: music21 quantizes it, so enharmonics
    (F# or Gb), voices and tuplets are best effort."""
    from music21 import converter, metadata, tempo  # deferred: import is slow

    score = converter.parse(mid, quantizePost=True)
    # PG MIDIs carry continuous tempo automation (ritardandos as dozens of events);
    # keep only the opening tempo so the notation stays clean
    for m in list(score.recurse().getElementsByClass(tempo.MetronomeMark))[1:]:
        m.activeSite.remove(m)
    score.metadata = metadata.Metadata(title=mid.stem)
    score.write("musicxml", fp=dst)


def import_mxl(book: Book, folder: Path) -> Result:
    return convert_all(_files(folder, ".mxl"), book.out / "mxl", ".musicxml", unpack_mxl)


def import_midi(book: Book, folder: Path) -> Result:
    return convert_all(_files(folder, ".mid", ".midi"), book.out / "mxl-midi", ".musicxml", midi_to_musicxml)


def _files(folder: Path, *suffixes: str) -> list[Path]:
    if not folder.is_dir():
        raise BookError(f"no such folder: {folder}")
    found = sorted(p for p in folder.iterdir() if p.suffix.lower() in suffixes)
    if not found:
        raise BookError(f"no {' or '.join(suffixes)} files in {folder}")
    return found
