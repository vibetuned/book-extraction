"""The notation examples of a book: which ones there are, and pictures good enough to read from.

marker cuts its figures at 192 dpi. Most scans hold more (400-600 dpi), and pitch reading needs it:
on the small crops two ledger lines look like three. So every figure is found again on its page
of the PDF, by matching marker's crop against the page, and cut out at twice the size.
"""

import re
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from book_extraction.batch import fresh
from book_extraction.book import Book, BookError

MARKER_DPI = 192
ZOOM = 2
MIN_MATCH = 0.9  # correct places score above 0.99; below this the crop is not from that page

IMAGE_REF = re.compile(r"!\[[^\]]*\]\(img/([^)\s]+)")
MARKER_NAME = re.compile(r"^_page_(\d+)_")  # the page's index in the PDF, from 0


@dataclass(frozen=True)
class Figure:
    image: Path
    chapter: str

    @property
    def stem(self) -> str:
        return self.image.stem

    @property
    def page(self) -> int | None:
        m = MARKER_NAME.match(self.stem)
        return int(m.group(1)) if m else None


def figures(book: Book) -> list[Figure]:
    """Every image the chapters show, in reading order. Images no chapter refers to are left out."""
    seen: dict[str, Figure] = {}
    for md in sorted(book.out.glob("*.md")):
        for name in IMAGE_REF.findall(md.read_text(encoding="utf-8")):
            image = book.out / "img" / name
            if name not in seen and image.exists():
                seen[name] = Figure(image, md.name)
    if not seen:
        raise BookError(f"no chapters with images in {book.out}: run `bookx split {book.slug}` first")
    stems = [f.stem for f in seen.values()]
    if twice := {s for s in stems if stems.count(s) > 1}:
        raise BookError(f"images that differ only in their suffix: {', '.join(sorted(twice))}")
    return list(seen.values())


def locate(page: np.ndarray, crop: np.ndarray) -> tuple[int, int, float]:
    """Where a crop sits on its page: x, y and how well it matches (1 = exactly)."""
    if crop.shape[0] > page.shape[0] or crop.shape[1] > page.shape[1]:
        return 0, 0, 0.0
    _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(page, crop, cv2.TM_CCOEFF_NORMED))
    return x, y, float(score)


def _cut_page(pdf: Path, page_index: int, jobs: list[tuple[Path, Path]]) -> list[str]:
    """Cut all figures of one page. Returns the names of those that were not found on it."""
    import pypdfium2

    doc = pypdfium2.PdfDocument(pdf)
    try:
        page = doc[page_index]
        small = np.array(page.render(scale=MARKER_DPI / 72).to_pil().convert("L"))
        large = page.render(scale=MARKER_DPI * ZOOM / 72).to_pil().convert("L")
    finally:
        doc.close()
    lost = []
    for image, dst in jobs:
        crop = np.array(Image.open(image).convert("L"))
        x, y, score = locate(small, crop)
        if score < MIN_MATCH:
            lost.append(image.stem)
            _enlarge(image, dst)
            continue
        h, w = crop.shape
        large.crop((x * ZOOM, y * ZOOM, (x + w) * ZOOM, (y + h) * ZOOM)).save(dst)
    return lost


def _enlarge(image: Path, dst: Path) -> None:
    im = Image.open(image).convert("L")
    im.resize((im.width * ZOOM, im.height * ZOOM), Image.LANCZOS).save(dst)


def cut_crops(book: Book, wanted: list[Figure], workers: int = 4) -> tuple[int, list[str]]:
    """Write albums/<slug>/crops/<stem>.png for every figure without one.

    Returns how many were cut and the names of those only enlarged from marker's crop.
    """
    crops = book.album / "crops"
    crops.mkdir(parents=True, exist_ok=True)
    todo = [f for f in wanted if not fresh(crops / f"{f.stem}.png", f.image)]
    pdf = book.source if book.source and book.source.suffix.lower() == ".pdf" else None
    if pdf and not pdf.exists():
        raise BookError(f"the scan is missing: {pdf}")

    pages: dict[int, list[tuple[Path, Path]]] = defaultdict(list)
    enlarged = []
    for f in todo:
        dst = crops / f"{f.stem}.png"
        if pdf and f.page is not None:
            pages[f.page].append((f.image, dst))
        else:
            _enlarge(f.image, dst)
            enlarged.append(f.stem)
    if pages:
        # pdfium is not thread-safe: one process per worker, one page per job
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for job in [pool.submit(_cut_page, pdf, i, jobs) for i, jobs in pages.items()]:
                enlarged += job.result()
    return len(todo), enlarged
