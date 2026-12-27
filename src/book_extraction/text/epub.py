"""Convert an EPUB to the pipeline's single-markdown form (no OCR needed).

Writes work/<slug>/<slug>-clean.md (all spine documents concatenated in
reading order) and copies the EPUB's images to work/<slug>/images/ with the
publisher's random numeric prefixes stripped (2730..._fig01.jpg -> fig01.jpg).

From there the flow is the same as for scanned books:
  bookx headings <slug>       # compare with the book's table of contents
  write configs/<slug>.toml   # img_src = "work/<slug>/images"
  bookx split <slug>
"""

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from markdownify import markdownify

from book_extraction.book import Book

NS = {
    "c": "urn:oasis:names:tc:opendocument:xmlns:container",
    "opf": "http://www.idpf.org/2007/opf",
}


def spine_docs(zf: zipfile.ZipFile):
    """Yield spine document paths in reading order."""
    container = ET.fromstring(zf.read("META-INF/container.xml"))
    opf_path = container.find(".//c:rootfile", NS).get("full-path")
    opf = ET.fromstring(zf.read(opf_path))
    base = str(Path(opf_path).parent)
    items = {
        it.get("id"): it.get("href")
        for it in opf.findall(".//opf:manifest/opf:item", NS)
    }
    for ref in opf.findall(".//opf:spine/opf:itemref", NS):
        href = items[ref.get("idref")]
        yield f"{base}/{href}" if base != "." else href


def strip_prefix(name: str) -> str:
    """Drop the publisher's random '<digits>_' prefix from a file name."""
    return re.sub(r"^\d{8,}_", "", name)


def convert(epub: Path, book: Book) -> None:
    work = book.work
    img_dir = work / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(epub) as zf:
        images = [n for n in zf.namelist()
                  if n.lower().endswith((".jpg", ".jpeg", ".png", ".gif"))]
        for n in images:
            (img_dir / strip_prefix(Path(n).name)).write_bytes(zf.read(n))

        parts = []
        for doc in spine_docs(zf):
            html = zf.read(doc).decode("utf-8")
            md = markdownify(html, heading_style="ATX", bullets="-")
            # image refs -> bare de-prefixed basenames (split_chapters adds img/);
            # keep optional "title" part intact
            md = re.sub(
                r"!\[([^\]]*)\]\(([^)\s]+)(\s+\"[^\"]*\")?\)",
                lambda m: m.group(0) if m.group(2).startswith("http")
                else f"![{m.group(1)}]"
                     f"({strip_prefix(Path(m.group(2)).name)}{m.group(3) or ''})",
                md,
            )
            md = re.sub(r"\[Pg [ivxlc\d]+\]", "", md)  # Gutenberg page anchors
            md = re.sub(r"\n{3,}", "\n\n", md)
            parts.append(md.strip())

    out = book.clean_md
    out.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    print(f"wrote {out} ({sum(len(p) for p in parts)} chars, "
          f"{len(images)} images -> {img_dir})")

