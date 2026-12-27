"""bookx: scanned and digital music-theory books to chapters and scores."""

import argparse
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

from book_extraction import __version__
from book_extraction.book import Book, BookError


def cmd_text(book: Book, a: argparse.Namespace) -> int:
    from book_extraction.text import pipeline, split
    pipeline.extract(book, a.source and a.source.resolve(), a.margin_numbers)
    if book.config.get("chapters"):
        split.split(book)
        return 0
    print(f"==> split: skipped, no boundary table in {book.config_path} yet.\n"
          f"    `bookx headings {book.slug}` lists the headings; compare them with the book's own\n"
          f"    table of contents (chapter titles are sometimes OCR'd as plain text), write the table\n"
          f"    (configs/dubois.toml is a good model), then `bookx split {book.slug}`")
    return 0


def cmd_headings(book: Book, a: argparse.Namespace) -> int:
    from book_extraction.text import pipeline
    for n, line in pipeline.headings(book):
        print(f"{n:6d}  {line}")
    return 0


def cmd_split(book: Book, a: argparse.Namespace) -> int:
    from book_extraction.text import split
    split.split(book, a.out)
    return 0


def _report(result, folder: Path) -> int:
    print(f"{folder.name}: {result}")
    for line in result.failures[:10]:
        print(f"  {line}")
    if len(result.failures) > 10:
        print(f"  … all of them: {folder / 'failures.txt'}")
    return 1 if result.failures else 0


def cmd_mxl(book: Book, a: argparse.Namespace) -> int:
    from book_extraction.scores import abc, publisher
    bad = _report(publisher.import_mxl(book, a.folder), book.out / "mxl")
    return bad | _report(abc.convert_folder(book, "mxl"), book.out / "abc")


def cmd_midi(book: Book, a: argparse.Namespace) -> int:
    from book_extraction.scores import abc, publisher
    bad = _report(publisher.import_midi(book, a.folder), book.out / "mxl-midi")
    return bad | _report(abc.convert_folder(book, "mxl-midi"), book.out / "abc-midi")


def cmd_prepare(book: Book, a: argparse.Namespace) -> int:
    from book_extraction.scores import album, figures
    known = figures.figures(book)
    album.create(book)
    cut, enlarged = figures.cut_crops(book, known, a.workers)
    print(f"{len(known)} figures; {cut} crops cut into {book.album / 'crops'}")
    if enlarged:
        print(f"  {len(enlarged)} only enlarged from the image in img/ (no scan, or not found on its page)")
    return cmd_status(book, a)


def cmd_status(book: Book, a: argparse.Namespace) -> int:
    from book_extraction.scores import album
    found = album.entries(book)
    counts = Counter(e.state for e in found)
    print(f"{book.slug}: {len(found)} figures: " + ", ".join(f"{counts[s]} {s}" for s in album.STATES))
    if getattr(a, "list", None):
        for e in found:
            if e.state == a.list:
                print(f"  {e.figure.stem}  ({e.figure.chapter})")
    return 0


def cmd_brief(book: Book, a: argparse.Namespace) -> int:
    from book_extraction.scores import brief
    print(brief.brief(book, a.figures, a.count, a.offset))
    return 0


def cmd_type(book: Book, a: argparse.Namespace) -> int:
    from book_extraction.scores import album
    return album.type_specs(book, a.figures, a.jobs)


def cmd_proof(book: Book, a: argparse.Namespace) -> int:
    from book_extraction.scores import album
    return album.proof(book, a.figures)


def cmd_export(book: Book, a: argparse.Namespace) -> int:
    from book_extraction.scores import export
    xml, abc = export.export(book, a.unchecked)
    folder = book.out / export.MUSICXML
    bad = _report(xml, folder)
    return bad | _report(abc, folder.with_name(folder.name.replace("mxl", "abc")))


def cmd_doctor(a: argparse.Namespace) -> int:
    from book_extraction.book import project_root
    from book_extraction.scores import album
    ok = True
    marker = Path(sys.executable).with_name("marker_single")
    for name, found in (("marker", marker if marker.exists() else shutil.which("marker_single")),
                        ("xml2abc", project_root() / "vendor/xml2abc/xml2abc.py")):
        there = bool(found) and Path(found).exists()
        ok &= there
        print(f"{'ok' if there else 'MISSING':8}{name:12}{found or ''}")
    try:
        program = album.arrenger_program(project_root())
    except BookError as e:
        print(f"{'MISSING':8}{'arrenger':12}{e}")
        return 1
    print(f"{'ok':8}{'arrenger':12}{program}\n\narrenger doctor:", flush=True)
    return max(subprocess.run([program, "doctor"], check=False).returncode, int(not ok))


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="bookx", description=__doc__)
    top.add_argument("--version", action="version", version=__version__)
    sub = top.add_subparsers(dest="command", required=True, metavar="command")

    def add(to, name, run, text):
        p = to.add_parser(name, help=text, description=text)
        p.set_defaults(run=run)
        p.add_argument("slug", help="the book's short name: configs/<slug>.toml, output/<slug>/")
        return p

    p = add(sub, "text", cmd_text, "Source file to chapters: OCR or conversion, cleanup, split")
    p.add_argument("source", type=Path, nargs="?", help="PDF, EPUB or HTML (default: `source` in the config)")
    p.add_argument("--margin-numbers", action="store_true",
                   help="the edition prints line numbers in its margins (also `margin_numbers = true`)")
    add(sub, "headings", cmd_headings, "List the headings of the clean text, to write the boundary table from")
    p = add(sub, "split", cmd_split, "Split the clean text into chapters by the boundary table")
    p.add_argument("--out", type=Path, help="write there instead of output/<slug>")
    p = add(sub, "mxl", cmd_mxl, "Take over the publisher's .mxl files: mxl/ and abc/")
    p.add_argument("folder", type=Path)
    p = add(sub, "midi", cmd_midi, "Take over the publisher's MIDI files: mxl-midi/ and abc-midi/")
    p.add_argument("folder", type=Path)

    scores = sub.add_parser("scores", help="Notation examples to scores, read by a person or an agent",
                            description="Notation examples to scores, through arrenger. In this order.")
    steps = scores.add_subparsers(dest="step", required=True, metavar="step")
    p = add(steps, "prepare", cmd_prepare, "Make the album and cut every figure from the scan, large")
    p.add_argument("--workers", type=int, default=4)
    p = add(steps, "status", cmd_status, "How far the reading is")
    p.add_argument("--list", choices=("unread", "to type", "typed", "skipped"), help="name the figures in a state")
    p = add(steps, "brief", cmd_brief, "Print the brief for a reader, with the next unread figures")
    p.add_argument("figures", nargs="*", help="these figures instead of the next ones")
    p.add_argument("--count", type=int, default=4)
    p.add_argument("--offset", type=int, default=0, help="pass over so many (for a second reader at the same time)")
    p = add(steps, "type", cmd_type, "Type new and changed specs into battuta and check the files")
    p.add_argument("figures", nargs="*")
    p.add_argument("--jobs", type=int, default=2, help="editors at the same time, at most 6 (default 2)")
    p = add(steps, "proof", cmd_proof, "Pictures with the scan above the engraving")
    p.add_argument("figures", nargs="*")
    p = add(steps, "export", cmd_export, "Check the typed figures and write them to output/<slug>/")
    p.add_argument("--unchecked", action="store_true", help="also when the checks are not clean")

    p = sub.add_parser("doctor", help="Is everything there that the commands need?")
    p.set_defaults(run=None)
    return top


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    try:
        return cmd_doctor(a) if a.run is None else a.run(Book.named(a.slug), a)
    except BookError as e:
        print(f"bookx: {e}", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as e:
        print(f"bookx: {Path(str(e.cmd[0])).name} failed (exit {e.returncode})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
