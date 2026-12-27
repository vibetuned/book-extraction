import json
import os
import re
import time
from xml.etree import ElementTree as ET

import numpy as np
import pytest

from book_extraction.book import BookError, project_root
from book_extraction.scores import abc, album, brief, export, figures, mei


def add_spec(book, stem, text="gap: a: x\n", typed=False):
    spec = book.album / f"specs/{stem}.txt"
    spec.write_text(text)
    if typed:
        (book.album / f"mei/{stem}.mei").write_text("<mei/>")
    return spec


# --- figures

def test_figures_come_in_reading_order_once_each(book):
    assert [f.stem for f in figures.figures(book)] == ["_page_9_Figure_1", "_page_10_Figure_2", "_page_11_Figure_1"]
    assert figures.figures(book)[1].page == 10


def test_a_crop_is_found_where_it_was_cut():
    page = np.random.default_rng(1).integers(0, 255, (300, 200), dtype=np.uint8)
    x, y, score = figures.locate(page, page[120:180, 30:140])
    assert (x, y) == (30, 120) and score > 0.99


def test_a_crop_of_another_page_is_not_found():
    rng = np.random.default_rng(1)
    page, other = (rng.integers(0, 255, (300, 200), dtype=np.uint8) for _ in range(2))
    assert figures.locate(page, other[50:100, 50:100])[2] < figures.MIN_MATCH


# --- the album

def test_states_follow_specs_files_and_skips(book):
    add_spec(book, "_page_9_Figure_1", typed=True)
    add_spec(book, "_page_10_Figure_2")
    (book.album / "skip.txt").write_text("# note\n_page_11_Figure_1: a stamp\n")
    assert [e.state for e in album.entries(book)] == ["typed", "to type", "skipped"]


def test_a_corrected_spec_has_to_be_typed_again(book):
    spec = add_spec(book, "_page_9_Figure_1", typed=True)
    later = time.time() + 10
    os.utime(spec, (later, later))
    assert album.entries(book)[0].state == "to type"


@pytest.mark.parametrize("skip, message", [
    ("_page_9_Figure_1\n", "<figure>: <reason>"),
    ("_page_99_Figure_1: gone\n", "no figure of the book"),
])
def test_a_bad_skip_list_is_an_error(book, skip, message):
    (book.album / "skip.txt").write_text(skip)
    with pytest.raises(BookError, match=message):
        album.entries(book)


def test_a_spec_that_names_no_figure_is_an_error(book):
    add_spec(book, "_page_9_figure_1")
    with pytest.raises(BookError, match="no figure of the book"):
        album.entries(book)


# --- the brief

def test_the_brief_is_complete(book, monkeypatch):
    monkeypatch.setattr(album, "arrenger_program", lambda root: root / "arrenger.mjs")
    (book.album / "crops").mkdir()
    for f in figures.figures(book):
        (book.album / f"crops/{f.stem}.png").write_bytes(b"")
    text = brief.brief(book, [], count=2)
    assert "{{" not in text and "_page_10_Figure_2" in text and "_page_11_Figure_1" not in text
    (book.album / "notes").mkdir()
    (book.album / "notes/conventions.md").write_text("Directs are whole notes.\n")
    assert "Directs are whole notes." in brief.brief(book, []) and "Rules for `" not in text
    # the example spec in the brief must be one the export understands
    assert mei.shows_no_meter(re.search(r"```\n(title:.*?)```", text, re.S).group(1))
    assert mei.is_halved(re.search(r"`(gap: d:.*?)`", text).group(1))


# --- MEI to MusicXML and ABC

def convert(data, tmp_path, name, **kw):
    dst = tmp_path / "out.musicxml"
    left_out = mei.convert(data / f"{name}.mei", dst, **kw)
    return ET.parse(dst).getroot(), left_out, dst


def test_key_words_pickup_and_voices_survive(data, tmp_path):
    root, left_out, _ = convert(data, tmp_path, "_page_373_Picture_1")
    assert {e.text for e in root.iter("fifths")} == {"-2"}
    assert [e.text for e in root.iter("words")] == ["II6", "7", "5/6", "7"]
    assert root.findtext(".//work-title") == "224" and root.find("movement-title") is None
    assert len(root.find("part").findall("measure")) == 9
    # the first bar is a pickup of a half note: no rest behind it
    assert len(root.find("part/measure").findall("note")) == 2 and not root.findall(".//rest")
    assert not left_out and "Music21" not in [c.text for c in root.iter("creator")]


def test_ties_and_slurs_survive(data, tmp_path):
    root, _, _ = convert(data, tmp_path, "_page_100_Figure_2")
    assert sum(t.get("type") == "start" for t in root.iter("tie")) == 5
    assert sum(s.get("type") == "start" for s in root.iter("slur")) == 2


def test_a_meter_the_print_does_not_show_is_left_out(data, tmp_path):
    root, _, dst = convert(data, tmp_path, "_page_373_Picture_1", keep_meter=False)
    assert root.find(".//time") is None
    out = tmp_path / "out.abc"
    abc.to_abc(project_root(), dst, out)
    text = out.read_text()
    assert "M:none" in text and "K:Bb" in text
    # each word on its own note, and no sign the print does not have
    assert '"_II6" E,2"_7" F,2 | B,,2 ||' in text
    assert text.count("T:") == 1


@pytest.mark.parametrize("damage, message", [
    (lambda x: x.replace("<step>D</step>", "<step>E</step>", 1), "notes"),
    (lambda x: x.replace("<words>II6</words>", "<words>II</words>", 1), "words"),
    (lambda x: x.replace("<type>half</type>", "<type>quarter</type>", 1), "notes"),
    (lambda x: x.replace("<accidental>natural</accidental>", "", 1), "notes"),
    (lambda x: re.sub(r"(<direction .*?</direction>)(\s*<note.*?</note>)", r"\2\1", x, count=1, flags=re.S), "words"),
    (lambda x: x.replace("</note>", "</note><note><rest/><duration>999</duration></note>", 1), "bars"),
    (lambda x: x.replace("<fifths>-2</fifths>", "<fifths>2</fifths>"), "keys"),
    (lambda x: x.replace("<sign>F</sign>", "<sign>C</sign>", 1), "clefs"),
    (lambda x: x.replace("<beats>4</beats>", "<beats>3</beats>"), "meters"),
    (lambda x: x.replace("<bar-style>light-light</bar-style>", "<bar-style>regular</bar-style>", 1), "barlines"),
])
def test_the_comparison_sees_a_known_mistake(data, tmp_path, damage, message):
    root, _, dst = convert(data, tmp_path, "_page_373_Picture_1")
    source = ET.parse(data / "_page_373_Picture_1.mei").getroot()
    assert mei._differences(source, root) == []
    broken = ET.fromstring(damage(dst.read_text(encoding="utf-8")))
    assert message in {p.split(":")[0] for p in mei._differences(source, broken)}


def add_to_mei(data, tmp_path, *changes):
    """A battuta file with something put in; returns what the conversion wrote and what it left out."""
    text = (data / "_page_373_Picture_1.mei").read_text(encoding="utf-8")
    for pattern, new in changes:
        text, n = re.subn(pattern, new, text, count=1, flags=re.S)
        assert n == 1, pattern
    src, dst = tmp_path / "in.mei", tmp_path / "out.musicxml"
    src.write_text(text, encoding="utf-8")
    left_out = mei.convert(src, dst)
    return ET.parse(dst).getroot(), left_out


@pytest.mark.parametrize("before", [r"(<layer\b[^>]*>)", r"(</measure>.*?<layer\b[^>]*>.*?(?:</note>|/>))"])
def test_a_clef_inside_a_voice_survives(data, tmp_path, before):
    # at its beginning, and between two notes
    root, _ = add_to_mei(data, tmp_path, (before, r'\1<clef shape="C" line="3"/>'))
    assert "C" in [e.text for e in root.iter("sign")]


def test_the_sign_of_cut_time_survives(data, tmp_path):
    root, _, _ = convert(data, tmp_path, "_page_100_Figure_6")
    assert [t.get("symbol") for t in root.iter("time")] == ["cut"]


@pytest.mark.parametrize("tag, message", [("tie", "ties"), ("slur", "slurs")])
def test_the_comparison_counts_ties_and_slurs(data, tmp_path, tag, message):
    root, _, _ = convert(data, tmp_path, "_page_100_Figure_2")
    source = ET.parse(data / "_page_100_Figure_2.mei").getroot()
    parent, mark = next((p, c) for p in root.iter() for c in p if c.tag == tag and c.get("type") == "start")
    parent.remove(mark)
    assert [p.split(":")[0] for p in mei._differences(source, root)] == [message]


def test_of_an_ossia_the_staff_itself_stays(data, tmp_path):
    other = '<oStaff n="9"><layer><note pname="c" oct="4" dur="1"/></layer></oStaff>'
    root, left_out = add_to_mei(data, tmp_path, (r"(<staff\b.*?</staff>)", rf"<ossia>{other}\1</ossia>"))
    whole, _, _ = convert(data, tmp_path, "_page_373_Picture_1")
    assert left_out == ["ossia ×1"]
    assert len(root.findall(".//note")) == len(whole.findall(".//note"))


def test_an_open_slur_is_named_and_left_out(data, tmp_path):
    slur = '<slur staff="1" tstamp="0" tstamp2="0m+3"/>'
    root, left_out = add_to_mei(data, tmp_path, (r"</measure>", f"{slur}</measure>"))
    assert left_out == ["open slur ×1"] and root.find(".//slur") is None


def test_a_copy_that_differs_is_not_kept(data, tmp_path, monkeypatch):
    monkeypatch.setattr(mei, "_differences", lambda *a: ["notes: 1 lost"])
    with pytest.raises(mei.ConversionError):
        mei.convert(data / "_page_373_Picture_1.mei", tmp_path / "x.musicxml")
    assert not (tmp_path / "x.musicxml").exists()


def test_a_sign_of_the_other_voice_is_written_in_the_abc(tmp_path):
    # the sharp is printed once, before the upper voice; ABC counts signs for each voice alone
    def note(voice, length, kind, sign=""):
        return ('<note><pitch><step>G</step><alter>1</alter><octave>4</octave></pitch>'
                f"<duration>{length}</duration><voice>{voice}</voice><type>{kind}</type>{sign}</note>")

    upper = note(1, 4, "whole", "<accidental>sharp</accidental>")
    xml = tmp_path / "x.musicxml"
    xml.write_text('<score-partwise><part-list><score-part id="P"><part-name/></score-part></part-list><part id="P">'
                   '<measure number="1"><attributes><divisions>1</divisions><clef><sign>G</sign><line>2</line></clef>'
                   f"</attributes>{upper}<backup><duration>4</duration></backup>{note(2, 4, 'whole')}"
                   "</measure></part></score-partwise>")
    abc.to_abc(project_root(), xml, tmp_path / "x.abc")
    assert (tmp_path / "x.abc").read_text().count("^G4") == 2


HALVED = f"title: x\ngap: d: {mei.HALVED}: the print has 2/1\n"


def halved_mei(data, tmp_path):
    """_page_373_Picture_1 with a bar of 2/2 in the place of its 4/4, an eighth and a rest."""
    text = (data / "_page_373_Picture_1.mei").read_text(encoding="utf-8")
    text, n = re.subn(r'meter\.count="4" meter\.unit="4"', 'meter.count="2" meter.unit="2"', text)
    assert n
    src = tmp_path / "halved.mei"
    src.write_text(text, encoding="utf-8")
    return src


def test_halved_values_are_doubled_again(data, tmp_path):
    src, dst = halved_mei(data, tmp_path), tmp_path / "out.musicxml"
    mei.convert(src, dst)
    plain = ET.parse(dst).getroot()
    mei.convert(src, dst, halved=mei.is_halved(HALVED))
    twice = ET.parse(dst).getroot()
    assert (twice.findtext(".//beats"), twice.findtext(".//beat-type")) == ("2", "1")
    assert [mei.TWICE[e.text] for e in plain.iter("type")] == [e.text for e in twice.iter("type")]
    assert [2 * int(e.text) for e in plain.iter("duration")] == [int(e.text) for e in twice.iter("duration")]
    assert [e.text for e in plain.iter("words")] == [e.text for e in twice.iter("words")]
    out = tmp_path / "out.abc"
    abc.to_abc(project_root(), dst, out)
    assert "M:2/1" in out.read_text()


@pytest.mark.parametrize("damage, message", [
    (lambda x: x.replace("<type>whole</type>", "<type>half</type>", 1), {"notes"}),
    (lambda x: re.sub(r"<duration>(\d+)</duration>", lambda m: f"<duration>{int(m[1]) // 2}</duration>", x),
     {"notes", "words", "bars"}),
    (lambda x: x.replace("<beat-type>1</beat-type>", "<beat-type>2</beat-type>"), {"meters"}),
])
def test_the_comparison_sees_a_value_that_was_not_doubled(data, tmp_path, damage, message):
    src, dst = halved_mei(data, tmp_path), tmp_path / "out.musicxml"
    mei.convert(src, dst, halved=True)
    source = ET.parse(src).getroot()
    assert mei._differences(source, ET.parse(dst).getroot(), halved=True) == []
    broken = ET.fromstring(damage(dst.read_text(encoding="utf-8")))
    assert message <= {p.split(":")[0] for p in mei._differences(source, broken, halved=True)}


def test_doubled_eighths_lose_their_beam():
    note = "<note><duration>1</duration><type>{}</type><beam number='1'>begin</beam>{}</note>"
    root = ET.fromstring("<part>" + note.format("eighth", "") + note.format("16th", "<beam number='2'>begin</beam>")
                         + "<note><duration>4</duration><type>half</type><stem>up</stem></note></part>")
    mei._double(root)
    quarter, eighth, whole = root
    assert [n.findtext("type") for n in root] == ["quarter", "eighth", "whole"]
    assert (len(quarter.findall("beam")), len(eighth.findall("beam"))) == (0, 1)
    assert whole.find("stem") is None


def test_reflow_breaks_at_system_marks_and_repeats_itself():
    src = "X:1\nK:C\nV:1\n C D |$ E F | %2\n G A |] %3\nV:2\n C,2 | D,2 |$ E,2 |] %3\n"
    once = abc.reflow(src)
    assert once.splitlines()[2:] == ["V:1", " C D |$ %1", " E F | G A |] %3", "V:2", " C,2 | D,2 |$ %2", " E,2 |] %3"]
    assert abc.reflow(once) == once


# --- export

def test_export_writes_three_forms_and_drops_what_is_gone(book, data, monkeypatch):
    stem = "_page_9_Figure_1"
    monkeypatch.setattr(album, "check", lambda book, names: [])
    monkeypatch.setattr(abc, "to_abc", lambda root, xml, dst: dst.write_text("X:1\n"))
    add_spec(book, stem, f"gap: a: {mei.NO_METER}\n")
    (book.album / f"mei/{stem}.mei").write_bytes((data / "_page_373_Picture_1.mei").read_bytes())
    (book.out / "mei").mkdir()
    (book.out / "mei/_page_11_Figure_1.mei").write_text("old")
    (book.out / "mxl").mkdir()
    (book.out / "mxl/_page_11_Figure_1.musicxml").write_text("another source")
    export.export(book)
    assert [p.name for p in (book.out / "mei").iterdir()] == [f"{stem}.mei"]
    assert "<time" not in (book.out / f"mxl-arrenger/{stem}.musicxml").read_text()
    assert (book.out / f"abc-arrenger/{stem}.abc").exists()
    assert (book.out / "mxl/_page_11_Figure_1.musicxml").exists()


def test_export_doubles_what_the_spec_calls_halved(book, data, tmp_path, monkeypatch):
    stem = "_page_9_Figure_1"
    monkeypatch.setattr(album, "check", lambda book, names: [])
    monkeypatch.setattr(abc, "to_abc", lambda root, xml, dst: dst.write_text("X:1\n"))
    (book.album / f"mei/{stem}.mei").write_bytes(halved_mei(data, tmp_path).read_bytes())
    os.utime(book.album / f"mei/{stem}.mei", (time.time() + 10,) * 2)
    add_spec(book, stem, HALVED)
    export.export(book)
    assert "<beat-type>1</beat-type>" in (book.out / f"mxl-arrenger/{stem}.musicxml").read_text()


def test_nothing_goes_out_while_a_check_is_not_clean(book, data, monkeypatch):
    stem = "_page_9_Figure_1"
    monkeypatch.setattr(album, "check", lambda book, names: names)
    monkeypatch.setattr(abc, "to_abc", lambda root, xml, dst: dst.write_text("X:1\n"))
    add_spec(book, stem)
    (book.album / f"mei/{stem}.mei").write_bytes((data / "_page_373_Picture_1.mei").read_bytes())
    with pytest.raises(BookError, match="nothing exported"):
        export.export(book)
    assert not (book.out / f"mei/{stem}.mei").exists()
    export.export(book, unchecked=True)
    assert (book.out / f"mei/{stem}.mei").exists()


def test_the_check_names_a_line_the_driver_gave_up_on(book, monkeypatch, capsys):
    stem = "_page_9_Figure_1"
    monkeypatch.setattr(album, "arrenger", lambda book, *words: 0)
    log = book.album / f"mei/{stem}.log.json"
    log.write_text(json.dumps({"log": [{"m": 7, "what": "line x"}]}))
    assert album.check(book, [stem]) == 0
    log.write_text(json.dumps({"log": [{"m": 7, "what": "line x: aborted by the driver", "detail": "no note there"}]}))
    assert album.check(book, [stem]) == 1
    assert "bar 7 is without line x" in capsys.readouterr().out


def test_a_refused_copy_takes_its_old_abc_with_it(book, data, monkeypatch):
    stem = "_page_9_Figure_1"
    monkeypatch.setattr(album, "check", lambda book, names: [])
    monkeypatch.setattr(mei, "_differences", lambda *a: ["notes: 1 lost"])
    add_spec(book, stem)
    (book.album / f"mei/{stem}.mei").write_bytes((data / "_page_373_Picture_1.mei").read_bytes())
    (book.out / "abc-arrenger").mkdir()
    (book.out / f"abc-arrenger/{stem}.abc").write_text("of the old reading")
    xml, _ = export.export(book)
    assert xml.failures and (book.out / f"mei/{stem}.mei").exists()
    assert not (book.out / f"abc-arrenger/{stem}.abc").exists()
