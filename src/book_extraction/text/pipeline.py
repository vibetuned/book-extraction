"""From the source file to the clean markdown: OCR or conversion, then the cleanup."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

from book_extraction.book import Book, BookError
from book_extraction.text import corrections, postprocess

HTML = {".htm", ".html"}


def marker_output(book: Book) -> Path | None:
    """The markdown marker wrote for this book, if it ran."""
    return next(iter(sorted((book.work / "marker").glob("*/*.md"))), None)


def run_marker(source: Path, book: Book) -> Path:
    exe = Path(sys.executable).with_name("marker_single")
    if not exe.exists():
        found = shutil.which("marker_single")
        if not found:
            raise BookError("marker_single not found: run `uv sync`")
        exe = Path(found)
    subprocess.run([exe, source, "--output_dir", book.work / "marker",
                    "--output_format", "markdown", "--force_ocr"], check=True)
    raw = marker_output(book)
    if raw is None:
        raise BookError(f"marker wrote no markdown under {book.work / 'marker'}")
    return raw


def extract(book: Book, source: Path | None = None, margin_numbers: bool = False) -> None:
    """Make work/<slug>/<slug>-clean.md. Finished OCR and conversions are not repeated."""
    source = source or book.source
    kind = source.suffix.lower() if source else ""
    if kind in HTML or kind == ".epub":
        if book.clean_md.exists():
            print(f"==> text: skipped (found {book.clean_md})")
            return
        _need(source)
        from book_extraction.text import epub, html
        print(f"==> text: converting {source}")
        (epub if kind == ".epub" else html).convert(source, book)
        return

    raw = marker_output(book)
    if raw:
        print(f"==> OCR: skipped (found {raw})")
    else:
        if source is None:
            raise BookError(f"no source file: name it, or set `source` in {book.config_path}")
        _need(source)
        print(f"==> OCR: marker on {source}")
        raw = run_marker(source, book)
    clean_up(book, raw, margin_numbers or book.config.get("margin_numbers", False))


def clean_up(book: Book, raw: Path, margin_numbers: bool) -> None:
    fixups = book.fixups_path if book.fixups_path.exists() else None
    text, audit = postprocess.clean(raw.read_text(encoding="utf-8"), margin_numbers, fixups)
    text, corrected = corrections.apply(text, book)
    book.clean_md.write_text(text, encoding="utf-8")
    audit_path = book.work / "audit.txt"
    audit_path.write_text(f"wrote {book.clean_md.relative_to(book.root)}\n{audit.report()}\n", encoding="utf-8")
    counts = ", ".join(f"{len(rows)} {name}" for name, rows in audit.sections())
    print(f"==> cleanup: {counts}{f', {corrected} corrected by hand' if corrected else ''}")
    if audit.kept:
        print(f"    review 'kept as genuine text' in {audit_path};\n"
              f"    margin numbers among them go, copied verbatim, into {book.fixups_path}")


def headings(book: Book) -> list[tuple[int, str]]:
    """Line number and text of every heading of the clean markdown, for the boundary table."""
    src = book.root / book.config.get("src", book.clean_md)
    _need(src)
    lines = src.read_text(encoding="utf-8").splitlines()
    return [(i, ln) for i, ln in enumerate(lines, 1) if re.match(r"^#{1,6} ", ln)]


def _need(path: Path) -> None:
    if not path.exists():
        raise BookError(f"no such file: {path}")
