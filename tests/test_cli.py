import pytest

from book_extraction import cli
from book_extraction.book import Book, BookError, project_root


@pytest.mark.parametrize("args", [["text", "x"], ["split", "x"], ["midi", "x", "d"],
                                  ["scores", "type", "x", "--jobs", "3"],
                                  ["scores", "brief", "x", "--count", "2"], ["scores", "export", "x"]])
def test_commands_parse(args):
    assert callable(cli.parser().parse_args(args).run)


def test_a_mistake_is_one_line_and_exit_code_2(capsys):
    assert cli.main(["split", "no-such-book"]) == 2
    assert capsys.readouterr().err.startswith("bookx: no boundary table")


@pytest.mark.parametrize("slug", ["", "../x", "-a", ".git"])
def test_slugs_stay_inside_the_project(slug):
    with pytest.raises(BookError):
        Book.named(slug)


CONFIGS = [p for p in sorted((project_root() / "configs").glob("*.toml")) if not p.stem.endswith("-corrections")]


@pytest.mark.parametrize("config", CONFIGS, ids=lambda p: p.stem)
def test_every_boundary_table_is_in_order(config):
    cfg = Book.named(config.stem).config
    assert cfg["source"].startswith("books/")
    starts = [c["start"] for c in cfg["chapters"]]
    assert starts == sorted(set(starts))
    names = [c["file"] for c in cfg["chapters"] if not c.get("skip")]
    assert len(names) == len(set(names))
