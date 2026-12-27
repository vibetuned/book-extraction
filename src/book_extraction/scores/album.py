"""One arrenger album per book: albums/<slug>/, one spec per figure, named like its image.

arrenger does not recognise music. A reader (a person or an agent) looks at a crop and writes a
spec; arrenger types the spec into the battuta editor, saves MEI and checks the file against the
spec. This module prepares the album, knows how far the reading is, and calls arrenger.

    specs/<figure>.txt   what the print shows: the source of everything below, kept in git
    skip.txt             figures that hold no music, one `<figure>: <reason>` per line
    crops/<figure>.png   the picture to read from
    mei/<figure>.mei     what battuta saved, and .log.json with what it could not write
    proofs/<figure>.png  scan above, engraving below
"""

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from book_extraction.batch import fresh
from book_extraction.book import Book, BookError
from book_extraction.scores.figures import Figure, figures

MAX_JOBS = 6  # each job is an editor, a browser and a dev server; arrenger's own limit
STATES = ("unread", "to type", "typed", "skipped")


def arrenger_program(root: Path) -> Path:
    """arrenger's command: ARRENGER_ROOT, or a folder named arrenger beside this project."""
    home = Path(os.environ.get("ARRENGER_ROOT", root.parent / "arrenger"))
    program = home / "bin/arrenger.mjs"
    if not program.exists():
        raise BookError(f"arrenger not found: no {program} (set ARRENGER_ROOT to its folder)")
    return program


def arrenger(book: Book, *args: str, album: bool = True, quiet: bool = False) -> int:
    """Run an arrenger command on the book's album; its output goes straight to the terminal."""
    cmd = [str(arrenger_program(book.root)), *(["-a", str(book.album)] if album else []), *args]
    # arrenger's Python tools need numpy and Pillow, which this environment has
    env = {**os.environ, "ARRENGER_PYTHON": os.environ.get("ARRENGER_PYTHON", sys.executable)}
    sys.stdout.flush()
    return subprocess.run(cmd, env=env, check=False, stdout=subprocess.DEVNULL if quiet else None).returncode


def create(book: Book) -> None:
    if not (book.album / "specs").is_dir():
        book.album.parent.mkdir(exist_ok=True)
        if arrenger(book, "init", str(book.album), album=False, quiet=True):
            raise BookError(f"arrenger could not make the album {book.album}")
    skip = book.album / "skip.txt"
    if not skip.exists():
        skip.write_text("# Figures that hold no music: <figure>: <reason>\n", encoding="utf-8")


def skipped(book: Book) -> dict[str, str]:
    path = book.album / "skip.txt"
    if not path.exists():
        return {}
    out = {}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        stem, colon, reason = line.partition(":")
        if not colon or not reason.strip():
            raise BookError(f"{path}:{n}: write `<figure>: <reason>`")
        out[stem.strip()] = reason.strip()
    return out


@dataclass(frozen=True)
class Entry:
    figure: Figure
    state: str


def entries(book: Book) -> list[Entry]:
    """Every figure of the book with how far it is."""
    skip = skipped(book)
    known = figures(book)
    stems = {f.stem for f in known}
    specs = {p.stem for p in (book.album / "specs").glob("*.txt")}
    if stray := sorted((specs | set(skip)) - stems):
        raise BookError(f"in {book.album}, but no figure of the book: {', '.join(stray)}")
    if both := sorted(specs & set(skip)):
        raise BookError(f"both read and skipped: {', '.join(both)}")

    def state(stem: str) -> str:
        if stem in skip:
            return "skipped"
        if stem not in specs:
            return "unread"
        spec, mei = book.album / f"specs/{stem}.txt", book.album / f"mei/{stem}.mei"
        return "typed" if fresh(mei, spec) else "to type"

    return [Entry(f, state(f.stem)) for f in known]


def select(book: Book, names: list[str], *states: str) -> list[str]:
    """The named figures, or all in one of the states. A name in another state is an error."""
    by_name = {e.figure.stem: e.state for e in entries(book)}
    for name in names:
        if name not in by_name:
            raise BookError(f"no figure {name} in {book.out}")
        if by_name[name] not in states:
            raise BookError(f"{name} is {by_name[name]}; this needs: {' or '.join(states)}")
    return names or [name for name, state in by_name.items() if state in states]


def type_specs(book: Book, names: list[str], jobs: int) -> int:
    """Type the specs that are new or changed, then compare the saved files with them."""
    if not 1 <= jobs <= MAX_JOBS:
        raise BookError(f"--jobs must be 1 to {MAX_JOBS}")
    todo = select(book, names, "to type", "typed") if names else select(book, [], "to type")
    if not todo:
        print("nothing to type")
        return 0
    failed = arrenger(book, "type", "--jobs", str(jobs), "--longest-first", *todo)
    # check even after a failure: the pieces that did get typed still need it
    unclean = check(book, todo)
    return failed or unclean


def check(book: Book, names: list[str]) -> int:
    """Do the saved files say what their specs say, and did battuta take every action? 0 = yes."""
    bad = arrenger(book, "check", *names)
    for name in names:
        log = book.album / f"mei/{name}.log.json"
        run = json.loads(log.read_text(encoding="utf-8")) if log.exists() else {}
        for kind in ("refusals", "pageErrors"):
            if run.get(kind):
                print(f"{name}: {len(run[kind])} {kind} (arrenger -a {book.album} showlog {name})")
                bad = bad or 1
        # what the driver gave up on is in the log only: arrenger's own checks do not compare lines between notes
        for e in run.get("log", []):
            if "aborted by the driver" in e.get("what", ""):
                print(f"{name}: bar {e.get('m')} is without {e['what']} ({e.get('detail', 'no reason given')})")
                bad = bad or 1
    return bad


def proof(book: Book, names: list[str]) -> int:
    """Draw scan and engraving in one picture for typed figures without an up-to-date one."""
    proofs = book.album / "proofs"
    todo = [n for n in select(book, names, "typed")
            if names or not fresh(proofs / f"{n}.png", book.album / f"mei/{n}.mei")]
    if not todo:
        print("every proof is up to date")
        return 0
    for name in todo:
        spec = (book.album / f"specs/{name}.txt").read_text(encoding="utf-8")
        if f"# crops: {name}\n" not in spec:
            raise BookError(f"specs/{name}.txt needs the line `# crops: {name}`")
    return arrenger(book, "proof", str(book.album / "crops"), str(proofs), *todo)
