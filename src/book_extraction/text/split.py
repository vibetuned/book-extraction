"""Split a cleaned book markdown into one file per chapter + img/ folder.

Command: bookx split <book>

The config holds the book-specific boundary table (built by comparing the
OCR'd headings with the book's own table of contents):

    source = "books/foo.pdf"           # the PDF, EPUB or HTML the book is made from
    margin_numbers = true              # the edition prints line numbers in the margin

    src = "work/foo/foo-clean.md"      # cleaned markdown to split
    out = "output/foo"                 # destination folder
    img_src = "work/foo/marker/foo"    # where marker put the jpegs (default: src's dir)
    registers = ["18-index.md"]        # files whose fake headings become plain text

    [heading_fixes]                    # line-break hyphens OCR kept in headings
    "DARSTEL-LUNGEN" = "DARSTELLUNGEN"

    [[chapters]]
    start = 151                        # first line (1-based, inclusive)
    end = 192                          # optional; defaults to next start - 1 / EOF
    file = "01-title.md"
    title = "Chapter title"            # becomes the "# " heading; omit to keep
                                       # the chapter's first line as-is

Each chapter starts at `start`; its first non-empty line (the OCR'd heading
or a bare title line) is replaced by "# {title}". Other headings inside the
chapter are normalized to "##". Image refs are rewritten to img/ and the
jpegs copied there.
"""

import re
import shutil
from pathlib import Path

from book_extraction.book import Book, BookError
from book_extraction.text.recut import recut

HEADING = re.compile(r"^#{1,6}\s+")


def normalize(body_lines, is_register, title, heading_fixes):
    out = []
    first_content = True
    for ln in body_lines:
        if HEADING.match(ln) or (first_content and ln.strip()):
            for a, b in heading_fixes.items():
                ln = ln.replace(a, b)
        if first_content and ln.strip():
            out.append(f"# {title}" if title else ln)
            first_content = False
            continue
        if HEADING.match(ln):
            text = HEADING.sub("", ln).strip().strip("*").strip()
            ln = text if is_register else f"## {text}"
        # point local image refs into img/ (leave URLs and already-prefixed alone)
        out.append(re.sub(r"!\[([^\]]*)\]\((?!img/|https?://|/)([^)]+)\)",
                          r"![\1](img/\2)", ln))
    return "\n".join(out).strip() + "\n"


def split(book: Book, out: Path | None = None) -> None:
    """Write the chapters, images and media of a book (into `out` instead of its own folder)."""
    cfg = book.config
    if "chapters" not in cfg:
        raise BookError(f"no boundary table: {book.config_path}")
    src = book.root / cfg.get("src", book.clean_md)
    out = out or book.out
    img_src = book.root / cfg["img_src"] if "img_src" in cfg else src.parent
    registers = set(cfg.get("registers", []))
    heading_fixes = cfg.get("heading_fixes", {})
    chapters = cfg["chapters"]

    lines = src.read_text(encoding="utf-8").splitlines()
    out.mkdir(parents=True, exist_ok=True)
    (out / "img").mkdir(exist_ok=True)

    covered = 0
    for i, ch in enumerate(chapters):
        start = ch["start"]
        end = ch.get("end") or (chapters[i + 1]["start"] - 1 if i + 1 < len(chapters) else len(lines))
        body = lines[start - 1 : end]
        covered += len(body)
        if ch.get("skip"):
            # deliberately discarded range (e.g. pages the scan duplicates)
            print(f'{"(skipped: " + ch.get("note", "?") + ")":60s} {len(body):5d} lines')
            continue
        text = normalize(body, ch["file"] in registers, ch.get("title"), heading_fixes)
        (out / ch["file"]).write_text(text, encoding="utf-8")
        n_img = len(re.findall(r"!\[[^\]]*\]\(img/", text))
        print(f'{ch["file"]:60s} {len(body):5d} lines {n_img:4d} images')

    if covered != len(lines):
        raise BookError(f"covered {covered} of {len(lines)} lines: the ranges have a gap or overlap")

    imgs = sorted(p for pat in ("*.jpeg", "*.jpg", "*.png", "*.gif")
                  for p in img_src.glob(pat))
    for p in imgs:
        shutil.copy2(p, out / "img" / p.name)
    print(f"\ncopied {len(imgs)} images to {out / 'img'}")
    if n := recut(book, out / "img"):
        print(f"cut {n} of them again from the scan")

    # optional media folders (midi/, mp3/, ...) copied wholesale into out/
    if "media_src" in cfg:
        for sub in sorted((book.root / cfg["media_src"]).iterdir()):
            if sub.is_dir():
                shutil.copytree(sub, out / sub.name, dirs_exist_ok=True)
                print(f"copied {sum(1 for _ in sub.iterdir())} files to {out / sub.name}")

