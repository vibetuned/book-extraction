"""Corrections of the OCR by hand, kept apart from its output so that a new run does not lose them.

The same file holds new frames for badly cut pictures: see recut.py.

configs/<slug>-corrections.toml, applied to the cleaned text:

    [[correct]]
    page = 21                 # index of the page in the PDF, for whoever checks it
    was = "IIIa, IIIb, [IIIa" # as the OCR has it: stands exactly once in the text (\\n for a line break)
    now = "IIa, IIb, [IIIa"   # as it is printed; "" takes it out

Compare with the scan, not with what the sentence should say: the books have misprints of their own.
"""

from book_extraction.book import Book, BookError


def apply(text: str, book: Book) -> tuple[str, int]:
    """The corrected text and the number of corrections. One that does not fit exactly once is an error."""
    entries = book.corrections.get("correct", [])
    problems = []
    for n, entry in enumerate(entries, 1):
        was, now = entry.get("was"), entry.get("now")
        if not was or now is None:
            problems.append(f"no. {n}: needs `was` and `now`")
        elif (found := text.count(was)) != 1:
            problems.append(f"no. {n}: stands {found} times in the text: {was[:70]!r}")
        else:
            text = text.replace(was, now)
    if problems:
        raise BookError(f"{book.corrections_path}:\n  " + "\n  ".join(problems))
    return text, len(entries)
