"""Pictures whose frame the OCR set wrongly: cut again from the scan, with a frame set by hand.

In configs/<slug>-corrections.toml, beside the corrections of the text:

    [[recut]]
    figure = "_page_70_Figure_4"     # its page is the number in the name: the page's index in the PDF
    box = [92, 211, 830, 1260]       # left, top, right, bottom, in pixels of the page at 192 dpi

    new = true                       # a picture marker did not make; a `[[correct]]` puts it into the text

192 dpi is what marker cuts its own pictures at. A picture that should not be there at all is taken out
of the text with a `[[correct]]`.
"""

import re
from pathlib import Path

from book_extraction.book import Book, BookError

DPI = 192
QUALITY = 95
PAGE = re.compile(r"^_page_(\d+)_")


def recut(book: Book, images: Path) -> int:
    """Replace the pictures named in the corrections file by new cuts. Returns how many."""
    entries = book.corrections.get("recut", [])
    if not entries:
        return 0
    if book.source is None or book.source.suffix.lower() != ".pdf" or not book.source.exists():
        raise BookError(f"[[recut]] in {book.corrections_path} needs the PDF as `source` in {book.config_path}")
    import pypdfium2

    doc = pypdfium2.PdfDocument(book.source)
    try:
        for entry in entries:
            name, box = entry.get("figure", ""), entry.get("box", [])
            page = PAGE.match(name)
            image = next(iter(sorted(images.glob(f"{name}.*"))), None) if page else None
            if page and entry.get("new"):
                image = images / f"{name}.jpeg"
            if image is None:
                raise BookError(f"{book.corrections_path}: no picture {name!r} in {images}")
            scan = doc[int(page.group(1))].render(scale=DPI / 72).to_pil().convert("RGB")
            if len(box) != 4 or not (0 <= box[0] < box[2] <= scan.width and 0 <= box[1] < box[3] <= scan.height):
                raise BookError(f"{book.corrections_path}: {name}: box {box} does not fit in {scan.size}")
            scan.crop(tuple(box)).save(image, quality=QUALITY)
    finally:
        doc.close()
    return len(entries)
