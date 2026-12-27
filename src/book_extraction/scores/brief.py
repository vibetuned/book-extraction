"""The brief a reader gets: which figures, where the pictures are, how these books are written down.

The text is brief.md beside this file. arrenger has a brief of its own, for whole albums of
pieces; harmony examples need other rules (no time signature, chords in a row without
barlines, figured bass, several examples in one picture), and those are in ours.

What was settled for one book alone stands in its album, notes/conventions.md, and goes into its brief.
"""

from importlib.resources import files

from book_extraction.book import Book, BookError
from book_extraction.scores import album
from book_extraction.scores.mei import HALVED, NO_METER


def brief(book: Book, names: list[str], count: int = 4, offset: int = 0) -> str:
    by_name = {e.figure.stem: e.figure for e in album.entries(book)}
    chosen = names or album.select(book, [], "unread")[offset:offset + count]
    if unknown := [n for n in chosen if n not in by_name]:
        raise BookError(f"no such figure: {', '.join(unknown)}")
    if not chosen:
        raise BookError("no unread figure is left")
    if missing := [n for n in chosen if not (book.album / f"crops/{n}.png").exists()]:
        raise BookError(f"no crop of {missing[0]}: run `bookx scores prepare {book.slug}`")
    rows = "\n".join(f"| `{n}` | `{book.album / 'crops' / n}.png` | `{book.out / by_name[n].chapter}` |"
                     for n in chosen)
    text = files("book_extraction.scores").joinpath("brief.md").read_text(encoding="utf-8")
    conventions = book.album / "notes/conventions.md"
    rules = (f"\n## Rules for `{book.slug}` alone\n\n{conventions.read_text(encoding='utf-8')}"
             if conventions.exists() else "")
    values = {"SLUG": book.slug, "ALBUM": str(book.album), "ROOT": str(book.root), "FIGURES": rows,
              "NAMES": " ".join(chosen), "ARRENGER": str(album.arrenger_program(book.root)),
              "NO_METER": NO_METER, "HALVED": HALVED, "BOOK_RULES": rules}
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text
