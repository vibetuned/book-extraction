# book-extraction: notes for an agent

README.md says what the project does and lists the commands (`uv run bookx …`).

## Reading figures

When asked to read or transcribe figures of a book:

1. `uv run bookx scores status <slug>`; if there are no crops yet, `uv run bookx scores prepare <slug>`.
2. `uv run bookx scores brief <slug> --count 4` prints the brief: the figures, the rules, the checks. **Follow it.**
   Two readers at once: the second takes `--offset 4`.
3. Write the specs, then `scores type`, then `scores proof`, and look at every proof picture yourself.
4. `uv run bookx scores export <slug>` when the figures are right.

Say in the report which figures were read once and which twice. Do not write "correct" where you mean "the checks are
clean": they compare the file with the spec, not with the print.

A book has hundreds of figures. Read the number that was asked for; do not start on a whole book, or start other
agents for it, unless the user asked for that.

## Text

- A misread word or a badly cut picture is corrected in `configs/<slug>-corrections.toml`, after a look at the scan, and
  never in `output/`: the next run would lose it. The books have misprints of their own; those stay.
- Do not raise marker to 2.x: README, "OCR", says why.

## Rules

- `albums/<slug>/mei/` is written by battuta only. A correction goes into the spec, and the figure is typed again.
- arrenger (`../arrenger`) and battuta (`../battuta`) are projects of their own, often in use by another session. Call
  them, do not change them. Each typing job is an editor, a browser and a dev server: keep `--jobs` low.
- The boundary table's line numbers belong to one `<slug>-clean.md`. A change to `text/postprocess.py` can move them:
  compare the clean files and `output/<slug>/*.md` of the finished books before and after.
- `mxl/` and `abc/` in `output/` are not ours to rewrite (publisher's files, and old homr results).
- `scores/mei.py` compares what it wrote with the MEI: notes, rests, signs and words by their place, clef, key, meter
  and barlines of every bar, the number of ties and slurs. When it refuses a file, find out what was lost; do not
  loosen the comparison. A new thing it compares needs a planted mistake in `tests/test_scores.py`.
- arrenger's checks compare the file with the spec, but not the lines between notes: `scores type` and `export` read
  those from the driver's log and say "aborted by the driver".
- `scores export` refuses while a check is not clean. `--unchecked` is for a difference the user knows of, not a way
  past a finding.
- `uv run pytest` and `uv run ruff check` before you call a change done.
