# book-extraction

Turns music-theory books into one markdown file per chapter, with their pictures, and their notation examples
into scores (MEI, MusicXML, ABC). Scanned PDFs go through OCR; EPUB and HTML books are converted directly.

```
books/x.pdf ──marker──▶ cleanup ──▶ boundary table ──▶ output/x/NN-chapter.md + img/
                                                              │
                        read by a person or an agent          ▼
output/x/mei, mxl-arrenger, abc-arrenger ◀──arrenger── spec ◀── each figure, cut again from the scan
```

## Install

```sh
uv sync                # Python 3.12; torch comes from the CUDA 12.8 index (RTX 50xx need it)
uv run bookx doctor    # is everything there?
```

The scores need [arrenger](../arrenger) in a folder beside this one (or `ARRENGER_ROOT`), and what arrenger
needs: Node, a built battuta checkout, Chrome. The text side needs none of that.

## Text: from the book to chapters

```sh
uv run bookx text kitson3 books/kitson3.pdf    # OCR (about 3 s a page on an RTX 5090) and cleanup
uv run bookx headings kitson3                  # the headings, to compare with the book's table of contents
$EDITOR configs/kitson3.toml                   # the boundary table; configs/dubois.toml is a good model
uv run bookx split kitson3                     # output/kitson3/
```

OCR and conversion run once; cleanup and split are quick and run every time, so work on the table by
running `bookx text kitson3` again. The format of the table is at the top of
[split.py](src/book_extraction/text/split.py). Set `source` in it, and the command needs no file name.

- **Editions with line numbers in the margin** (Schoenberg, 3rd ed.): `margin_numbers = true`. Then read "kept as
  genuine text" in `work/<slug>/audit.txt`, and copy the lines that are margin numbers after all, as they are, into
  `configs/<slug>-fixups.txt`.
- **Misread words and badly cut pictures**: `configs/<slug>-corrections.toml`. `[[correct]]` replaces a passage that
  stands exactly once in the text, `[[recut]]` cuts a picture again from the scan with a frame set by hand; the format
  is at the top of [corrections.py](src/book_extraction/text/corrections.py) and
  [recut.py](src/book_extraction/text/recut.py). They are applied on every run, so a new OCR does not lose them. A
  correction that adds or removes lines moves the line numbers of the boundary table. After a new cut, run
  `bookx scores prepare` too.
- **Project Gutenberg**: take the HTML zip, not the EPUB. It keeps the links between figures and media.

### OCR

marker is pinned below 2.0. In December 2026 version 1.10.2 was compared with 2.2.1 on pages of the four scanned
books, and on one book, *Counterpoint for Beginners* (124 pages), as a whole:

| | time | text | pictures |
|---|---|---|---|
| marker 1.10.2 | 87 s | all the prose; two headings missing, some 60 places misread | mostly one to an example; 68 of 292 frames had to be set by hand |
| marker 2.2.1 | 255 s | fewer misread words, but parts of an example left out | 421, an example often in several pieces |
| marker 2.2.1, `mode="fast"` | 28 s | all the prose, both headings; more misread words | none |

In Kitson II, 2.2.1 dropped seven passages between figures (269 words). Chandra 2, tried on sample pages, reads single
words best, and now and then writes a plausible one that is not in the book. So 1.10.2 stays the first reading for books
in which most of a page is notation, and `fast` is good for a second one: compare the two word by word, and look at the
scan where they differ. It needs an environment of its own, because the two versions of marker do not go together, and
it fails on empty pages.

## Scores: from the figures to MEI

arrenger does not recognise music. Someone looks at each figure and writes a **spec**, a text file that says what
is printed. arrenger types it into the battuta editor, saves MEI and checks the file against the spec. That is
slower than optical music recognition, and right where that is not: four voices on two staves, figured bass,
Roman numerals.

```sh
uv run bookx scores prepare kitson2            # the album, and every figure cut from the PDF at 384 dpi
uv run bookx scores brief kitson2 --count 4    # the brief for a reader, with the next unread figures
uv run bookx scores type kitson2               # new and changed specs into battuta, then arrenger's checks
uv run bookx scores proof kitson2              # scan above, engraving below: look at every one
uv run bookx scores export kitson2             # output/kitson2/mei, mxl-arrenger, abc-arrenger
uv run bookx scores status kitson2 --list unread
```

The reader can be Claude Code in this folder: *"read the next 4 figures of kitson2"*. [CLAUDE.md](CLAUDE.md) tells
it how. A spec, a score and an image belong together by their name: `_page_100_Figure_2`.

"All clean" from `type` means that the file says what the spec says. Whether the spec says what is **printed**, only
the proof pictures tell.

What was settled for one book (how its directs, brackets or black heads are written down) goes into
`albums/<slug>/notes/conventions.md`; `brief` adds it to the brief of every reader.

`export` runs the checks again and writes nothing while one of them is not clean (`--unchecked` for a difference that
is known and stays). It compares every MusicXML with its MEI: notes, rests, printed signs, words, clefs, keys, meters,
barlines, ties and slurs. A copy that differs is refused and named in `mxl-arrenger/failures.txt`; its MEI is still
there.

**What the scores cannot say yet.** battuta always writes a time signature; most examples print none. The MEI has
one that is not in the book (the spec says so), and the MusicXML and ABC leave it out. It has no 2/1 and no 3/1 either:
such figures stand in the MEI in half the values of the print, and in the MusicXML and ABC in the full ones. Figured bass and Roman
numerals are plain words, not figures. The MusicXML and ABC also lack fingerings, hairpins, ornaments, straight lines, the brackets of first and second
endings, and slurs and ties with a note at one end only. The MEI has them, and `export` names them for each figure.
The ABC writes ¢ as 2/2 and leaves out a sign that is printed twice in one bar.

### Scores the publisher supplies

```sh
uv run bookx mxl gardner books/pg65500-h/music/xml     # .mxl  → mxl/ and abc/
uv run bookx midi gehrkens books/pg19499-h/music       # MIDI  → mxl-midi/ and abc-midi/ (best effort)
```

## What is where

| | |
|---|---|
| `configs/<slug>.toml` | settings and boundary table of a book, made by hand |
| `configs/<slug>-corrections.toml`, `-fixups.txt` | corrections of the OCR, made by hand |
| `albums/<slug>/specs/`, `notes/`, `skip.txt` | what readers wrote; the rest of the album is made from it and not in git |
| `books/`, `work/`, `output/` | sources, intermediate files, results; not in git |
| `src/book_extraction/text/` | OCR, conversion, cleanup, split |
| `src/book_extraction/scores/` | figures, album, brief, converters, export |
| `vendor/xml2abc/` | MusicXML to ABC, by Wim Vree |

In `output/<slug>/`, the folder says where a score comes from:

| Folder | From |
|---|---|
| `mei/`, `mxl-arrenger/`, `abc-arrenger/` | figures read and typed with arrenger |
| `mxl/`, `abc/` | the publisher (gardner). In harmonielehre, dubois, kitson and kitson2: what the OMR program homr recognised in July 2026, before arrenger replaced it. Unreliable, voices above all; use it only for figures without a file in `mei/` |
| `mxl-midi/`, `abc-midi/` | the publisher's MIDI |

## Development

```sh
uv run pytest
uv run ruff check
```

The tests need neither a GPU nor arrenger.
