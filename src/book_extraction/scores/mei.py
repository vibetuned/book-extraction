"""battuta's MEI to MusicXML, for everything downstream that does not read MEI (ABC above all).

The MEI is the result; this is a copy with less in it. music21 reads the notes, but its MEI
import knows neither battuta's `keysig` nor any words, and in a harmony book the words are the
Roman numerals and the figured bass. So the key is renamed before the import and the words are
put back after it, by the id of the note they hang on.

music21 also drops and moves things without saying so. Therefore the written file is read again and
compared with the MEI: every note with its printed sign, every rest and word by bar, staff, voice
and moment, clef, key, meter and barline of every bar, the number of ties and slurs. A file that
differs is not kept.
Marks that have no place in the copy are returned by name.

battuta has no 2/1 and no 3/1. Such a figure is typed in half the values, as 2/2 or 3/2, and its
spec says so (HALVED); the copy gets the values of the print back.
"""

import re
from collections import Counter
from collections.abc import Iterator
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree as ET

MEI = "{http://www.music-encoding.org/ns/mei}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
WORDS = ("dir", "tempo", "dynam")
# what a spec says when the print has no time signature (battuta always writes one)
NO_METER = "the print shows no time signature"
# what a spec says when the print has a meter that battuta has not: every value is typed half as long
HALVED = "written in halved note values"
NOT_CARRIED = ("fing", "hairpin", "breath", "pedal", "arpeg", "trill", "turn", "mordent", "gliss",
               "ossia", "ending", "repeatMark", "bTrem")
SIGNS = {"s": "sharp", "f": "flat", "n": "natural", "x": "double-sharp", "ss": "double-sharp", "ff": "flat-flat"}
ALTER = {"s": 1, "f": -1, "n": 0, "x": 2, "ss": 2, "ff": -2, None: 0}
LENGTHS = {"breve": Fraction(1, 2)}
TYPES = {"breve": "breve", "1": "whole", "2": "half", "4": "quarter", "8": "eighth",
         "16": "16th", "32": "32nd", "64": "64th"}
TWICE = {"whole": "breve", "half": "whole", "quarter": "half", "eighth": "quarter",
         "16th": "eighth", "32nd": "16th", "64th": "32nd"}


class ConversionError(Exception):
    pass


def shows_no_meter(spec: str) -> bool:
    """Does the spec's header say that the print has no time signature?"""
    return _has_gap(spec, NO_METER)


def is_halved(spec: str) -> bool:
    """Does the spec's header say that its note values are half those of the print?"""
    return _has_gap(spec, HALVED)


def _has_gap(spec: str, words: str) -> bool:
    return any(ln.startswith("gap:") and words in ln for ln in spec.splitlines())


def convert(mei: Path, dst: Path, keep_meter: bool = True, halved: bool = False) -> list[str]:
    """Write dst; returns the marks that were left out, like ["fing ×4"].

    `halved`: the MEI has half the note values of the print, the copy is to have the whole ones.
    """
    root = ET.fromstring(mei.read_bytes())
    left_out = Counter(e.tag.removeprefix(MEI) for e in root.iter() if e.tag.removeprefix(MEI) in NOT_CARRIED)
    left_out.update(f"open {e.tag.removeprefix(MEI)}" for e in root.iter() if _is_open(e))
    _plain(root)
    score = _import(root)
    # makeNotation would fill the bars that are printed short with rests; the MEI is complete as it is
    score.write("musicxml", fp=dst, makeNotation=False)
    tree = _tidy(ET.parse(dst), keep_meter)
    if halved:
        _double(tree.getroot())
    if problems := _differences(root, tree.getroot(), keep_meter, halved):
        dst.unlink()
        raise ConversionError("; ".join(problems))
    tree.write(dst, encoding="UTF-8", xml_declaration=True)
    return [f"{tag} ×{n}" for tag, n in sorted(left_out.items())]


def _is_open(e: ET.Element) -> bool:
    """A slur or tie with a note at one end only, as into a second ending or off the edge of an example."""
    return e.tag in (f"{MEI}slur", f"{MEI}tie") and not (e.get("startid") and e.get("endid"))


def _plain(root: ET.Element) -> None:
    """Take out what music21 passes over together with all that is in it.

    The measures of an <ending> move up to their section. Of an <ossia> the staff itself stays
    (battuta puts it inside), and the alternative goes, with the slurs and words that hang on it.
    Open slurs and ties go too: `convert` names them.
    """
    gone = {e.get(XML_ID) for o in root.iter(f"{MEI}oStaff") for e in o.iter()}
    for parent in list(root.iter()):
        children = []
        for child in parent:
            if child.tag in (f"{MEI}ending", f"{MEI}ossia"):
                children += [e for e in child if e.tag != f"{MEI}oStaff"]
            elif not _is_open(child) and not gone & {child.get(end, "").lstrip("#") for end in ("startid", "endid")}:
                children.append(child)
        parent[:] = children


def _import(root: ET.Element):
    from music21 import clef, converter, dynamics, expressions, key, metadata, pitch  # deferred: slow

    # the import wants the older attribute name
    text = re.sub(r"\bkeysig=", "key.sig=", ET.tostring(root, encoding="unicode"))
    score = converter.parse(text, format="mei")
    score.metadata = metadata.Metadata(title=_text(root.find(f".//{MEI}title")) or "Untitled")

    # a signature of one sharp is not "G major": keep the signs, drop the mode music21 made up
    for k in list(score.recurse().getElementsByClass(key.Key)):
        k.activeSite.replace(k, key.KeySignature(k.sharps))

    # C and ¢ are printed signs; the import takes only their numbers
    signs, bar = {}, 0
    for e in root.iter():
        if e.tag == f"{MEI}measure":
            bar += 1
        elif e.tag == f"{MEI}scoreDef" and e.get("meter.sym"):
            signs[bar] = e.get("meter.sym")
    for part in score.parts:
        for bar, measure in enumerate(part.getElementsByClass("Measure")):
            for ts in measure.getElementsByClass("TimeSignature"):
                ts.symbol = signs.get(bar, "")

    # the export writes a clef only at the level of the bar, not inside a voice
    for voice in list(score.recurse().getElementsByClass("Voice")):
        measure = voice.activeSite
        for sign in list(voice.getElementsByClass(clef.Clef)):
            at = voice.offset + sign.offset
            voice.remove(sign)
            for old in list(measure.getElementsByClass(clef.Clef).getElementsByOffset(at)):
                measure.remove(old)
            measure.insert(at, sign)

    by_id = {str(e.id): e for e in score.recurse()}
    in_chord = {str(n.id): (n, c) for c in score.recurse().getElementsByClass("Chord") for n in c.notes}
    # print a sign where the print has one, and nowhere else
    for n in root.iter(f"{MEI}note"):
        note = in_chord.get(n.get(XML_ID), (by_id.get(n.get(XML_ID)),))[0]
        if note is None:
            continue  # the comparison reports it
        if note.pitch.accidental is None and _printed_sign(n):
            note.pitch.accidental = pitch.Accidental("natural")
        if note.pitch.accidental is not None:
            note.pitch.accidental.displayStatus = bool(_printed_sign(n))
    by_id.update({i: c for i, (_, c) in in_chord.items()})
    for mark in root.iter():
        tag = mark.tag.removeprefix(MEI)
        if tag not in WORDS and tag != "fermata":
            continue
        event = by_id.get(mark.get("startid", "").lstrip("#"))
        if event is None:
            continue  # words are counted afterwards, so a lost one is reported there
        if tag == "fermata":
            event.expressions.append(expressions.Fermata())
            continue
        if tag == "dynam" and _text(mark) in dynamics.shortNames:
            words = dynamics.Dynamic(_text(mark))
        else:
            words = expressions.TextExpression(_text(mark))
        words.placement = mark.get("place", "above" if tag == "tempo" else "below")
        # into the event's own voice: at the level of the bar a word loses its place between two voices
        event.activeSite.insert(event.offset, words)
    return score


def _tidy(tree: ET.ElementTree, keep_meter: bool) -> ET.ElementTree:
    root = tree.getroot()
    for parent in root.iter():
        for child in list(parent):
            # the title stands in <work> too
            made_up = child.tag == "movement-title" or (child.tag == "creator" and child.text == "Music21")
            if made_up or (child.tag == "time" and not keep_meter):
                parent.remove(child)
    return tree


def _double(root: ET.Element) -> None:
    """Every note, rest and step of a MusicXML file twice as long, 2/2 to 2/1."""
    for e in root.iter():
        if e.tag in ("duration", "offset"):
            e.text = str(2 * int(e.text))
        elif e.tag == "type":
            if e.text not in TWICE:
                raise ConversionError(f"no note value twice as long as {e.text}")
            e.text = TWICE[e.text]
        elif e.tag == "time":
            unit = e.find("beat-type")
            if unit is None or int(unit.text) % 2:
                raise ConversionError("a meter that has no form in doubled values")
            unit.text = str(int(unit.text) // 2)
            e.attrib.pop("symbol", None)  # C and ¢ are signs of the halved meter
    for note in root.iter("note"):
        kind = note.findtext("type")
        for beam in note.findall("beam"):  # one beam less: it was the last one that made the value half as long
            if int(beam.get("number", 1)) > {"eighth": 1, "16th": 2, "32nd": 3}.get(kind, 0):
                note.remove(beam)
        if kind in ("whole", "breve") and (stem := note.find("stem")) is not None:
            note.remove(stem)


def _printed_sign(note: ET.Element) -> str | None:
    sign = note.find(f"{MEI}accid")
    return (sign if sign is not None else note).get("accid")


def _text(e: ET.Element | None) -> str:
    return " ".join("".join(e.itertext()).split()) if e is not None else ""


# --- the comparison: what both files hold, read from their XML without music21 ---

def _differences(mei: ET.Element, xml: ET.Element, keep_meter: bool = True, halved: bool = False) -> list[str]:
    a, b = _contents_of_mei(mei, halved), _contents_of_musicxml(xml)
    # an <mRest> in the MEI has no length of its own to compare with
    measured = {place[:2] for place in a["bars"]}
    b["bars"] = Counter({place: n for place, n in b["bars"].items() if place[:2] in measured})
    if not keep_meter:
        del a["meters"]
    out = []
    for what in a:
        lost, extra = a[what] - b[what], b[what] - a[what]
        if lost or extra:
            where = next(iter(lost or extra))
            out.append(f"{what}: {lost.total()} lost, {extra.total()} extra (first: {' '.join(map(str, where))})")
    return out


def _kinds() -> dict[str, Counter]:
    return {what: Counter() 
            for what in ("notes", "rests", "words", "bars", "barlines", "clefs", "keys", "meters", "slurs", "ties")}


def _in_force(changes: list[tuple], bar: int, at: Fraction) -> object:
    """The last of the (bar, moment, sign) changes that stands at or before a place."""
    return next((sign for b, t, sign in reversed(changes) if (b, t) <= (bar, at)), None)


def _events(parent: ET.Element, ratio: Fraction = Fraction(1)) -> Iterator[tuple[ET.Element, Fraction]]:
    """The events of a layer in their order, each with its length in quarters."""
    for e in parent:
        tag = e.tag.removeprefix(MEI)
        if tag in ("mRest", "mSpace", "clef"):
            yield e, Fraction(0)
        elif tag in ("note", "chord", "rest", "space"):
            dots = int(e.get("dots", 0))
            length = Fraction(4) / LENGTHS.get(e.get("dur"), Fraction(e.get("dur", "4")))
            length *= 2 - Fraction(1, 2**dots)
            yield e, Fraction(0) if e.get("grace") else length * ratio
        elif tag == "tuplet":
            yield from _events(e, ratio * Fraction(int(e.get("numbase", 2)), int(e.get("num", 3))))
        else:  # beam, bTrem …
            yield from _events(e, ratio)


def _fifths(keysig: str) -> int:
    """battuta's "0", "3s", "2f" as MusicXML counts them: 0, 3, -2."""
    return int(keysig.rstrip("sf")) * (-1 if keysig.endswith("f") else 1)


def _barline(e: ET.Element) -> str | None:
    """A MusicXML barline by its MEI name."""
    repeat = e.find("repeat")
    if repeat is not None:
        return "rptstart" if repeat.get("direction") == "forward" else "rptend"
    return {"light-light": "dbl", "light-heavy": "end"}.get(e.findtext("bar-style"))


def _contents_of_mei(root: ET.Element, halved: bool = False) -> dict[str, Counter]:
    """What stands where; with `halved`, in the values of the print, twice those of the file."""
    out = _kinds()
    places = {}  # id of an event → bar, staff, voice, moment
    shown = set()  # the places where a note or a rest stands
    ties = sum(1 for _ in root.iter(f"{MEI}tie"))
    clefs = {int(d.get("n")): [(0, Fraction(0), d.get("clef.shape", "") + d.get("clef.line", ""))]
             for d in root.iter(f"{MEI}staffDef") if d.get("clef.shape")}
    key = meter = meter_sign = None
    m = 0
    for measure in (e for e in root.iter() if e.tag in (f"{MEI}scoreDef", f"{MEI}measure")):
        if measure.tag != f"{MEI}measure":  # a change of key or meter before the next bar
            key = _fifths(measure.get("keysig")) if measure.get("keysig") else key
            if measure.get("meter.count"):
                meter = f"{measure.get('meter.count')}/{int(measure.get('meter.unit')) // (1 + halved)}"
                meter_sign = None if halved else measure.get("meter.sym")
            continue
        m += 1
        for staff in measure.iter(f"{MEI}staff"):
            s, end = int(staff.get("n")), Fraction(0)
            out["keys"][(m, s, key)] += 1
            out["meters"][(m, s, meter, meter_sign)] += 1
            for side in ("left", "right"):
                if measure.get(side, "single") != "single":
                    out["barlines"][(m, s, measure.get(side))] += 1
            layers = staff.findall(f"{MEI}layer")
            for v, layer in enumerate(layers, 1):
                now = Fraction(0)
                events = [x for x in _events(layer) if x[0].tag != f"{MEI}clef"]
                for e, length in _events(layer, Fraction(1 + halved)):
                    if e.tag == f"{MEI}clef":
                        clefs[s].append((m, now, e.get("shape") + e.get("line")))
                        continue
                    place = (m, s, v, now)
                    places[e.get(XML_ID)] = place
                    if e.tag not in (f"{MEI}space", f"{MEI}mSpace"):
                        shown.add(place)
                    dur, dots = TYPES.get(e.get("dur")), int(e.get("dots", 0))
                    if halved:
                        dur = TWICE.get(dur, dur)
                    if e.tag == f"{MEI}rest" and len(events) > 1:  # alone in its bar, it is only the bar's length
                        out["rests"][(*place, dur, dots)] += 1
                    for n in e.iter(f"{MEI}note"):
                        places[n.get(XML_ID)] = place
                        sign = _printed_sign(n)
                        out["notes"][(*place, n.get("pname").upper(), ALTER[sign or n.get("accid.ges")],
                                      int(n.get("oct")), SIGNS.get(sign), dur, dots)] += 1
                        ties += (n.get("tie") or e.get("tie") or "")[:1] in ("i", "m")
                    now += length
                    if e.tag == f"{MEI}mRest":  # as long as its bar: a clef after it stands at the end
                        now += 4 * Fraction(meter)
                end = max(end, now)
            if staff.find(f".//{MEI}mRest") is None:
                out["bars"][(m, s, end)] += 1
    for bar, s, at in {(bar, s, at) for bar, s, _, at in shown}:
        out["clefs"][(bar, s, at, _in_force(sorted(clefs[s], key=lambda c: c[:2]), bar, at))] += 1
    for tag in WORDS:
        for e in root.iter(f"{MEI}{tag}"):
            out["words"][(*places.get(e.get("startid", "").lstrip("#"), ("nowhere",)), _text(e))] += 1
    out["ties"][("ties",)] = ties
    out["slurs"][("slurs",)] = sum(1 for _ in root.iter(f"{MEI}slur"))
    return out


def _contents_of_musicxml(root: ET.Element) -> dict[str, Counter]:
    out = _kinds()
    for s, part in enumerate(root.findall("part"), 1):
        divisions, key, meter, meter_sign, clefs, moments = 1, None, None, None, [], set()
        for m, measure in enumerate(part.findall("measure"), 1):
            now = start = end = Fraction(0)
            v, begun = 1, False  # the exporter also steps back after a clef, before any note of the voice
            alone = Counter(n.findtext("voice") for n in measure.findall("note"))
            for e in measure:
                if e.tag == "attributes":
                    divisions = int(e.findtext("divisions") or divisions)
                    key = int(e.findtext("key/fifths") or 0) if e.find("key") is not None else key
                    if e.find("time") is not None:
                        meter = f"{e.findtext('time/beats')}/{e.findtext('time/beat-type')}"
                        meter_sign = e.find("time").get("symbol")
                    if e.find("clef") is not None:
                        clefs.append((m, now, e.findtext("clef/sign") + e.findtext("clef/line")))
                elif e.tag == "barline" and (kind := _barline(e)):
                    out["barlines"][(m, s, kind)] += 1
                length = Fraction(int(e.findtext("duration") or 0), divisions)
                if e.tag == "backup":
                    now -= length
                    v, begun = v + begun, False
                elif e.tag == "forward":
                    now += length
                elif e.tag == "direction":
                    at = now + Fraction(int(e.findtext("offset") or 0), divisions)
                    texts = [_text(w) for w in e.iter("words")] + [d.tag for dyn in e.iter("dynamics") for d in dyn]
                    out["words"].update((m, s, v, at, text) for text in texts)
                elif e.tag == "note":
                    begun = True
                    start = start if e.find("chord") is not None else now
                    kind, pitch, rest = (e.findtext("type"), len(e.findall("dot"))), e.find("pitch"), e.find("rest")
                    if pitch is not None:
                        out["notes"][(m, s, v, start, pitch.findtext("step"), int(pitch.findtext("alter") or 0),
                                      int(pitch.findtext("octave")), e.findtext("accidental"), *kind)] += 1
                    elif rest is not None and alone[e.findtext("voice")] > 1 and e.get("print-object") != "no":
                        out["rests"][(m, s, v, start, *kind)] += 1
                    if e.get("print-object") != "no":
                        moments.add((m, start))
                    if e.find("chord") is None:
                        now += length
                end = max(end, now)
            out["bars"][(m, s, end)] += 1
            out["keys"][(m, s, key)] += 1
            out["meters"][(m, s, meter, meter_sign)] += 1
        clefs.sort(key=lambda c: c[:2])
        out["clefs"].update((m, s, at, _in_force(clefs, m, at)) for m, at in moments)
    out["ties"][("ties",)] = sum(1 for t in root.iter("tie") if t.get("type") == "start")
    out["slurs"][("slurs",)] = sum(1 for x in root.iter("slur") if x.get("type") == "start")
    return out
