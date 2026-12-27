"""From the album to output/<slug>/: MEI as battuta saved it, MusicXML and ABC made from it.

    mei/<figure>.mei                 the result
    mxl-arrenger/<figure>.musicxml   a copy with less in it (scores/mei.py)
    abc-arrenger/<figure>.abc        from that MusicXML

Only figures whose files agree with their specs go out: arrenger's checks run first.

The folders mxl/ and abc/ are other sources: the publisher's MusicXML, or what homr
recognised before arrenger took its place. They are never written here.
"""

import shutil
from pathlib import Path

from book_extraction.batch import Result, convert_all
from book_extraction.book import Book, BookError
from book_extraction.scores import abc, album, mei

MUSICXML = "mxl-arrenger"


def export(book: Book, unchecked: bool = False) -> tuple[Result, Result]:
    typed = album.select(book, [], "typed")
    if typed and not unchecked and album.check(book, typed):
        raise BookError("nothing exported: the checks above are not clean. Correct the specs and type them again; "
                        "for a difference that is known and stays, `--unchecked`")
    out = book.out / "mei"
    out.mkdir(parents=True, exist_ok=True)
    keep = set(typed)
    for folder, suffix in ((out, ".mei"), (book.out / MUSICXML, ".musicxml"),
                           (book.out / MUSICXML.replace("mxl", "abc"), ".abc")):
        for old in folder.glob(f"*{suffix}"):  # a figure since corrected or skipped
            if old.stem not in keep:
                old.unlink()

    def to_musicxml(src: Path, dst: Path) -> None:
        spec = (book.album / f"specs/{src.stem}.txt").read_text(encoding="utf-8")
        if left_out := mei.convert(src, dst, keep_meter=not mei.shows_no_meter(spec), halved=mei.is_halved(spec)):
            print(f"  {src.stem}: only in the MEI: {', '.join(left_out)}")

    for name in typed:
        shutil.copy2(book.album / f"mei/{name}.mei", out / f"{name}.mei")
    if not typed:
        return Result(), Result()
    xml = convert_all([out / f"{n}.mei" for n in typed], book.out / MUSICXML, ".musicxml", to_musicxml)
    scores = {p.stem for p in (book.out / MUSICXML).glob("*.musicxml")}
    for old in (book.out / MUSICXML.replace("mxl", "abc")).glob("*.abc"):
        if old.stem not in scores:  # its new MusicXML was refused: the ABC would be of the old reading
            old.unlink()
    return xml, abc.convert_folder(book, MUSICXML) if scores else Result()
