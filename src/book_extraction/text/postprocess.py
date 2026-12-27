"""Clean marker OCR output of scanned books.

Always applied (generic page artifacts):
  running heads            "— 15 —", "— XI —"
  bare page-number lines   a lone 2-4 digit integer on its own line

Opt-in via --margin-numbers (editions that print line numbers 10, 20, 30 ...
in the page margins, e.g. Schoenberg Harmonielehre 3rd ed.):
  OCR leaks margin numbers into the prose. Rather than trusting string
  context alone, candidates are collected in text order and grouped into
  ascending runs (each step +10..+50, tolerating drops). Margin numbers form
  long runs; genuine numbers ("in den letzten 150 Jahren", "1910",
  "Notenbeispiel 40b") are isolated and break runs, so they are kept.
  Table lines and everything after a *REGISTER heading are left untouched.
  Leak shapes: mid-sentence, paragraph start/end, inside hyphenated words
  (also in headings: "DREI- 770 KLÄNGEN").

--fixups FILE: lines copied verbatim from the "kept as genuine text" audit
  output ("<num> @ ...<context>...") that a human/Claude review re-classified
  as margin numbers; they are removed in a final pass.

Every removal is listed in the audit report.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

LOWER = r"[a-zäöüßàâäéèêëîïôöùûüç]"
NUM = r"\d{1,4}0"
MIN_RUN = 3

RUNNING_HEAD = re.compile(r"^\s*[—\-–]\s*[\dIVXLCivxlc]+\s*[—\-–]\s*$")
PAGE_NUMBER = re.compile(r"^\s*\d{2,4}\s*$")
INLINE = re.compile(
    rf"(?P<hy>\w)- ?(?P<hynum>{NUM}) (?=[^\W\d])"
    rf"|^(?P<startnum>{NUM}) (?={LOWER})"
    rf"|(?P<pre>{LOWER}[,;:.]?|[)\"„“][,;:.]?) (?P<midnum>{NUM})"
    rf" (?={LOWER}|[A-ZÄÖÜ]{LOWER}|\(|\d|[IVX]+\.)"
    rf"|(?P<endpre>{LOWER}[.,;:!?»\"“]) (?P<endnum>{NUM})\s*$"
)
REGISTER = re.compile(r"^#+.*REGISTER", re.IGNORECASE)


@dataclass
class Audit:
    removed: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    fixed: list[str] = field(default_factory=list)

    def sections(self) -> list[tuple[str, list[str]]]:
        out = [("removed", self.removed)]
        if self.fixed:
            out.append(("fixups applied", self.fixed))
        return [*out, ("kept as genuine text", self.kept)]

    def report(self) -> str:
        return "\n".join(f"\n=== {name} ({len(rows)}) ===\n" + "\n".join(rows)
                         for name, rows in self.sections())


def collect(lines):
    """Yield margin-number candidates in text order; stop at the register."""
    for i, ln in enumerate(lines):
        if REGISTER.match(ln):
            return
        if ln.lstrip().startswith("#"):
            # headings only get the always-remove hyphen form ("DREI- 770 KLÄNGEN")
            for m in INLINE.finditer(ln):
                if m.group("hy"):
                    yield {"line": i, "value": int(m.group("hynum")), "form": "hy", "m": m}
            continue
        if ln.lstrip().startswith(("|", "!", ">", "```")):
            continue
        m = PAGE_NUMBER.match(ln)
        if m and int(m.group()) % 10 == 0:
            # already dropped as a page artifact, but its value helps the chains
            yield {"line": i, "value": int(m.group()), "form": "alone"}
            continue
        if m:
            continue
        for m in INLINE.finditer(ln):
            v = int(m.group("hynum") or m.group("startnum") or m.group("midnum") or m.group("endnum"))
            form = "hy" if m.group("hy") else "inline"
            yield {"line": i, "value": v, "form": form, "m": m}


def mark_runs(cands):
    """Group candidates into ascending runs; flag chain membership."""
    run = []
    for c in cands:
        if run and not (0 < c["value"] - run[-1]["value"] <= 50):
            flush(run)
            run = []
        run.append(c)
    flush(run)


def flush(run):
    in_chain = len(run) >= MIN_RUN
    for c in run:
        c["chained"] = in_chain


def apply_fixups(text: str, fixup_path: Path, fixed: list[str]) -> str:
    """Remove margin numbers re-classified during audit of the kept-list."""
    for raw in fixup_path.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#"):
            continue
        v, ctx = raw.split(" @ ", 1)
        ctx = ctx.strip(".")
        if ctx not in text:
            fixed.append(f"NOT FOUND (already fixed or text changed): {raw}")
            continue
        if f" {v} " in ctx:
            new_ctx = ctx.replace(f" {v} ", " ", 1)
        elif ctx.endswith(f" {v}"):
            new_ctx = ctx[: -len(f" {v}")]
        elif ctx.startswith(f"{v} "):
            new_ctx = ctx[len(f"{v} ") :]
        else:
            fixed.append(f"NO CLEAN BOUNDARY: {raw}")
            continue
        text = text.replace(ctx, new_ctx, 1)
        fixed.append(f"{v} @ ...{ctx}...")
    return text


def clean(text: str, margins: bool = False, fixup_path: Path | None = None) -> tuple[str, Audit]:
    audit = Audit()
    lines = text.splitlines()

    per_line = {}
    if margins:
        cands = list(collect(lines))
        mark_runs(cands)
        for c in cands:
            if c["form"] != "alone":
                per_line.setdefault(c["line"], []).append(c)

    out = []
    in_register = False
    for i, ln in enumerate(lines):
        in_register = in_register or bool(REGISTER.match(ln))
        # in the register a bare number can be a genuine page reference
        if RUNNING_HEAD.match(ln) or (PAGE_NUMBER.match(ln) and not in_register):
            audit.removed.append(ln.strip())
            continue
        for c in sorted(per_line.get(i, []), key=lambda c: -c["m"].start()):
            m = c["m"]
            ctx = ln[max(0, m.start() - 25) : m.end() + 25]
            if c["form"] == "hy" or c["chained"]:
                audit.removed.append(f'{c["value"]} @ ...{ctx}...')
                if m.group("hy"):
                    repl = m.group("hy")
                elif m.group("pre"):
                    repl = m.group("pre") + " "
                elif m.group("endpre"):
                    repl = m.group("endpre")
                else:
                    repl = ""
                ln = ln[: m.start()] + repl + ln[m.end() :]
            else:
                audit.kept.append(f'{c["value"]} @ ...{ctx}...')
        out.append(ln)

    text = "\n".join(out)
    if fixup_path:
        text = apply_fixups(text, fixup_path, audit.fixed)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n", audit

