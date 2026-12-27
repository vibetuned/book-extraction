# Brief: read notation examples of `{{SLUG}}`

You write down what a printed example shows, as a **spec**: a text file that arrenger types into the
battuta score editor. You read; you do not engrave. Programs compare the saved file with your spec, but
only a reader can tell whether the spec says what is printed. So read what is there and do not guess from
the pattern: the examples in these books contain mistakes on purpose, to show what is forbidden.

## Your figures

| figure | picture | the chapter it stands in |
|---|---|---|
{{FIGURES}}

For each one write `{{ALBUM}}/specs/<figure>.txt`. **The file name is the figure's name**, exactly: that is
how a score finds its image. Look at the text around the image in the chapter when a sign is unclear; it
often names the chords.

A picture that holds no notes to write down (a text snippet, a diagram, a stamp, a cover) gets no spec but a
line in `{{ALBUM}}/skip.txt`: `<figure>: <reason>`.

The grammar of specs: `{{ARRENGER}} grammar`. Read it once, all of it. This is a whole spec:

```
title: 224
key: 2f
meter: 4/4
clefs: G2 F4
gap: a: {{NO_METER}}
# crops: _page_373_Picture_1

m1 short=1/2
s1: r/2 d5
s1v2: r/2 f4
s2: r/2 bb3
s2v2: r/2 bb2
m2 ||
s1: c5/1
s1v2: g4/2 eb4
s2: g3/2 a3
s2v2: "II6" eb3/2 "7" f3
```

## Rules for these books

- **`title:`** the example's printed number (`224`), else its caption, else the figure's name without the
  underscores. **`# crops: <figure>`** is needed for the proof picture.
- **Pitches are the sounding ones, always spelled**: `f#5` also when the sharp stands in the key signature or
  earlier in the bar. A printed sign that the bar does not need is a reminder: `eb4+`. These are easy to miss, and
  no check finds them: a `♯` printed again a few bars after a `♮`, though the key has it. Go over the picture once
  for its signs alone.
- **Count ledger lines on the picture, enlarged.** Tenor parts above the bass staff go up to three.
- **Four parts on two staves** are four voices: `s1`, `s1v2`, `s2`, `s2v2`, when their stems go up and down.
  Notes on one stem, or whole notes that move together, are a chord: `<c4 e4 g4>/1`. One head with a stem up
  and a stem down belongs to both voices.
- **No time signature printed** (most examples): count the bars and take the meter that fits, `4/4` when
  nothing decides, and write this header line word for word, because the export looks for it:
  `gap: a: {{NO_METER}}`
- **Chords in a row without barlines** (more in a "bar" than a meter can hold): one chord to a bar in `4/4`, a
  `||` where the print has a barline or double bar, and the header line
  `gap: c: one chord to a bar; the print has a barline only where a double bar stands here`.
  An accidental then has to be written on every note it still holds for.
- **Several examples in one picture** are one spec, in reading order, with `||` between them and each caption as
  words above its first note: `+"A minor to C major." c5/2`. An example that begins or ends with part of a bar:
  `short=1/2`, padded with rests (in front at its beginning, behind at its end). A new key: `key=2f` on the `mN` line.
- **Figured bass** is words under the bass note. A stack is written top down with `/`, the next figures over
  the same note after a blank, a dash as `-`: `"8/6/3 7/5/-" g2/2`. Signs as `♯ ♭ ♮`, never `#` (it starts a
  comment): `"3♯"`. A stroke through a figure or a `+` beside it: as near as it gets, `"+6"`, with a `?{a: …}`.
- **Roman numerals** are words under the bass note, as printed: `"IV"`, `"VIIb"`. With figures: `"II6"` when they
  stand beside it, `"V 3♯"` when they stand below it. battuta takes ONE text on a note and drops a
  second one, so numeral and figures share the quotes. For words above and below the same note, hang the second on
  an extra voice of invisible rests: `s1v3: s/2 "good" s`. **Words between the staves**
  go above the note of the lower staff (`s2: +"RÉ maj." g3/1`), which leaves the upper note free for its own. Two readings of one chord (`{ II C major. / VI F major.`): `"II C major. / VI F major."`.
- **Breve**: not in the grammar. Two tied wholes, `e3/1~ e3`, and `?{a: printed as one breve}` on the bar.
- **2/1 and 3/1**: not in the grammar either. Write every value half as long, in `2/2` or `3/2`, with the header line
  `gap: d: {{HALVED}}: the print has 2/1`. The export looks for its first words and doubles the values again.
- **Lines and arcs**: a slur from note to note `( … )`, a tie `~`. A straight line between two voices (parallel
  fifths): `\line(x` … `\line)x`, always from single notes: from a note of a chord it is lost, so give the chord's notes
  a voice each. A bracket over bars with a word in it: the word above, with a `?{a: …}`.
- **Beams** as printed, where battuta would join more: `=[ e5/8 d5 ]= =[ d5 c5 ]=`.
- **Leave out** pencil marks, library stamps, sheet signatures (`2292.1  G`) and lines of the book's prose that
  the cut caught. Leave out nothing else silently: what the grammar cannot say gets `?{a: …}` in plain words.
- **Unclear, or the print looks wrong**: write what is printed, with `?{e: …}` that says what you saw.
{{BOOK_RULES}}
## Check your work

```sh
{{ARRENGER}} -a {{ALBUM}} spec-check {{NAMES}}
```

Every bar must add up, every slur must close and every tie must reach its own pitch in the same voice. `type` does not
run this check, so run it yourself and correct the spec until it says "nothing wrong". Then, from `{{ROOT}}`:

```sh
uv run bookx scores type {{SLUG}} {{NAMES}}
uv run bookx scores proof {{SLUG}} {{NAMES}}
```

The first must end with "all 6 clean". The second writes `{{ALBUM}}/proofs/<figure>.png`: the scan above, the
engraving of your spec below. **Look at every one**, voice by voice, for pitch, value, sign and the words
underneath. A mistake is corrected in the spec, never in `mei/`; then both commands again.

Write only your own specs and `skip.txt`. Do not change arrenger or battuta. Report in a few lines: what is
done, what you were not sure of (figure, bar, what), and signs the grammar has no form for.
