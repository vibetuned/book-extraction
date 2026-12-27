from pathlib import Path

import pytest

from book_extraction.book import Book

DATA = Path(__file__).parent / "data"


@pytest.fixture
def data() -> Path:
    return DATA


@pytest.fixture
def book(tmp_path: Path) -> Book:
    """A book of two chapters and three figures, one image not referred to, and an empty album."""
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs/demo.toml").write_text('out = "output/demo"\n')
    out = tmp_path / "output/demo"
    (out / "img").mkdir(parents=True)
    for name in ("_page_9_Figure_1", "_page_10_Figure_2", "_page_11_Figure_1", "_page_12_unused"):
        (out / f"img/{name}.jpeg").write_bytes(b"")
    (out / "01-a.md").write_text("![](img/_page_9_Figure_1.jpeg)\n\n![x](img/_page_10_Figure_2.jpeg)\n")
    (out / "02-b.md").write_text("![](img/_page_9_Figure_1.jpeg)\n![](img/_page_11_Figure_1.jpeg)\n")
    (tmp_path / "albums/demo/specs").mkdir(parents=True)
    (tmp_path / "albums/demo/mei").mkdir()
    return Book.named("demo", tmp_path)
