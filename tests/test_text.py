import pytest

from book_extraction.book import Book, BookError
from book_extraction.text import corrections, pipeline, postprocess, recut, split


def test_page_artifacts_go_and_text_stays():
    text, audit = postprocess.clean("Ein Satz.\n\n— 15 —\n\n123\n\nNoch einer.")
    assert text == "Ein Satz.\n\nNoch einer.\n"
    assert audit.removed == ["— 15 —", "123"]


def test_margin_numbers_are_told_from_genuine_ones_by_their_run():
    src = ("wir haben 10 dies und das\n\nund weiter 20 geht es\n\nbis hier 30 hin\n\n"
           "in den letzten 150 Jahren")
    text, audit = postprocess.clean(src, margins=True)
    assert text == "wir haben dies und das\n\nund weiter geht es\n\nbis hier hin\n\nin den letzten 150 Jahren\n"
    assert len(audit.removed) == 3 and len(audit.kept) == 1


def test_margin_numbers_stay_unless_asked():
    src = "wir haben 10 dies\n\nund weiter 20 geht\n\nbis hier 30 hin\n"
    assert postprocess.clean(src)[0] == src


def test_fixups_remove_a_reviewed_number(tmp_path):
    fixups = tmp_path / "f.txt"
    fixups.write_text("# comment\n150 @ ...den letzten 150 Jahren...\n99 @ ...nicht 99 da...\n")
    text, audit = postprocess.clean("in den letzten 150 Jahren", margins=True, fixup_path=fixups)
    assert text == "in den letzten Jahren\n"
    assert any(f.startswith("NOT FOUND") for f in audit.fixed)


def split_book(tmp_path, table: str) -> Book:
    (tmp_path / "configs").mkdir()
    (tmp_path / "work/demo").mkdir(parents=True)
    (tmp_path / "work/demo/demo-clean.md").write_text("TITEL\n\n## EINS\ntext\n#### Unter\n![](a.jpeg)\nend\n")
    (tmp_path / "work/demo/a.jpeg").write_bytes(b"x")
    (tmp_path / "configs/demo.toml").write_text(table)
    return Book.named("demo", tmp_path)


def test_split_writes_chapters_and_images(tmp_path):
    book = split_book(tmp_path, '[[chapters]]\nstart = 1\nskip = true\n'
                                '[[chapters]]\nstart = 3\nfile = "01.md"\ntitle = "Eins"\n')
    split.split(book)
    assert (book.out / "01.md").read_text() == "# Eins\ntext\n## Unter\n![](img/a.jpeg)\nend\n"
    assert (book.out / "img/a.jpeg").exists()


def test_split_refuses_a_gap(tmp_path):
    book = split_book(tmp_path, '[[chapters]]\nstart = 1\nend = 1\nfile = "0.md"\n'
                                '[[chapters]]\nstart = 3\nfile = "1.md"\n')
    with pytest.raises(BookError, match="gap or overlap"):
        split.split(book)


def test_headings_have_their_line_numbers(tmp_path):
    book = split_book(tmp_path, "")
    assert pipeline.headings(book) == [(3, "## EINS"), (5, "#### Unter")]


def test_text_without_a_source_says_what_is_missing(tmp_path):
    with pytest.raises(BookError, match="source"):
        pipeline.extract(Book.named("demo", tmp_path))


# --- corrections by hand

def corrected(book, table: str) -> Book:
    book.corrections_path.write_text(table)
    return Book.named(book.slug, book.root)


def test_a_correction_is_applied(book):
    book = corrected(book, '[[correct]]\npage = 1\nwas = "IIIa"\nnow = "IIa"\n[[correct]]\nwas = " x"\nnow = ""\n')
    assert corrections.apply("IIIa, IIIb x", book) == ("IIa, IIIb", 2)


def test_without_a_corrections_file_nothing_changes(book):
    assert corrections.apply("IIIa", book) == ("IIIa", 0)


@pytest.mark.parametrize("table, message", [
    ('[[correct]]\nwas = "b"\nnow = "c"\n', "no. 1: stands 2 times"),
    ('[[correct]]\nwas = "z"\nnow = "c"\n', "no. 1: stands 0 times"),
    ('[[correct]]\nwas = "a"\n', "needs `was` and `now`"),
    ("[[correct]\n", "corrections.toml"),
])
def test_a_correction_that_does_not_fit_once_is_an_error(book, table, message):
    with pytest.raises(BookError, match=message):
        corrections.apply("a b b", corrected(book, table))


def scanned_book(book, frame: str) -> Book:
    """The book with a PDF of twelve pages behind it, 100 by 50 points, the last one black."""
    from PIL import Image

    pages = [Image.new("RGB", (100, 50), "white")] * 11 + [Image.new("RGB", (100, 50), "black")]
    pages[0].save(book.root / "demo.pdf", save_all=True, append_images=pages[1:], resolution=72)
    book.config_path.write_text('out = "output/demo"\nsource = "demo.pdf"\n')
    return corrected(book, frame)


def test_a_picture_is_cut_again_from_its_page(book):
    from PIL import Image

    images = book.out / "img"
    book = scanned_book(book, '[[recut]]\nfigure = "_page_11_Figure_1"\nbox = [10, 20, 110, 80]\n'
                              '[[recut]]\nfigure = "_page_9_Figure_7"\nbox = [0, 0, 30, 20]\nnew = true\n')
    assert recut.recut(book, images) == 2
    with Image.open(images / "_page_11_Figure_1.jpeg") as cut:
        assert cut.size == (100, 60) and max(cut.convert("L").getdata()) < 10
    with Image.open(images / "_page_9_Figure_7.jpeg") as cut:
        assert cut.size == (30, 20) and min(cut.convert("L").getdata()) > 245


@pytest.mark.parametrize("entry, message", [
    ('figure = "_page_9_Figure_7"\nbox = [0, 0, 30, 20]', "no picture"),
    ('figure = "_page_9_Figure_1"\nbox = [0, 0, 999, 20]', "does not fit"),
    ('figure = "_page_9_Figure_1"', "does not fit"),
])
def test_a_frame_that_cannot_be_cut_is_an_error(book, entry, message):
    with pytest.raises(BookError, match=message):
        recut.recut(scanned_book(book, f"[[recut]]\n{entry}\n"), book.out / "img")


def test_a_new_frame_needs_the_scan(book):
    with pytest.raises(BookError, match="needs the PDF"):
        recut.recut(corrected(book, '[[recut]]\nfigure = "_page_9_Figure_1"\nbox = [0, 0, 9, 9]\n'), book.out / "img")
