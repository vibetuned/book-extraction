"""Convert a Project Gutenberg HTML book folder to the pipeline's markdown form.

Unlike the EPUB builds, the PG HTML versions keep the media links next to
each figure ([Listen] -> music/figNN.mid, Midi/XML pairs, ...). This
converter preserves them, rewritten to the book's own output layout:

    music/<n>.mid, music/midi/<n>.mid  ->  midi/<n>.mid
    music/mp3/<n>.mp3                  ->  mp3/<n>.mp3
    music/xml/<n>.mxl                  ->  mxl/<n>.musicxml   (the unpacked copy)

Writes work/<slug>/<slug>-clean.md, copies images/ to work/<slug>/images/
and the midi/mp3 media to work/<slug>/media/{midi,mp3}/ (split_chapters
copies those into output/<slug>/ when the config sets media_src).
"""

import re
import shutil
from pathlib import Path

from markdownify import markdownify

from book_extraction.book import Book

MEDIA_REWRITES = [
    (re.compile(r"music/midi/([^)\s]+\.midi?)"), r"midi/\1"),
    (re.compile(r"music/mp3/([^)\s]+\.mp3)"), r"mp3/\1"),
    (re.compile(r"music/xml/([^)\s]+)\.mxl"), r"mxl/\1.musicxml"),
    (re.compile(r"music/([^)/\s]+\.midi?)"), r"midi/\1"),
]


def convert(html_path: Path, book: Book) -> None:
    base = html_path.parent
    work = book.work
    img_dir = work / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    for src in sorted((base / "images").glob("*")):
        shutil.copy2(src, img_dir / src.name)

    media = work / "media"
    copied_media = 0
    for sub, pats in (("midi", ("*.mid", "*.midi")), ("mp3", ("*.mp3",))):
        files = [p for d in (base / "music", base / "music" / sub)
                 if d.is_dir()
                 for pat in pats for p in d.glob(pat)]
        if files:
            (media / sub).mkdir(parents=True, exist_ok=True)
            for p in sorted(files):
                shutil.copy2(p, media / sub / p.name)
            copied_media += len(files)

    md = markdownify(html_path.read_text(encoding="utf-8"),
                     heading_style="ATX", bullets="-")
    # image refs -> bare basenames (split_chapters adds img/); keep titles
    md = re.sub(
        r"!\[([^\]]*)\]\(([^)\s]+)(\s+\"[^\"]*\")?\)",
        lambda m: m.group(0) if m.group(2).startswith("http")
        else f"![{m.group(1)}]({Path(m.group(2)).name}{m.group(3) or ''})",
        md,
    )
    for pat, repl in MEDIA_REWRITES:
        md = pat.sub(repl, md)
    md = re.sub(r"\[Pg [ivxlc\d]+\]", "", md)
    md = re.sub(r"\n{3,}", "\n\n", md)

    out = book.clean_md
    out.write_text(md.strip() + "\n", encoding="utf-8")
    print(f"wrote {out} ({len(md)} chars); images -> {img_dir}, "
          f"{copied_media} media files -> {media}")

