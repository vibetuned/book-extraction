"""Where everything of one book lives.

    configs/<slug>.toml          boundary table and settings, written by hand
    configs/<slug>-fixups.txt    margin numbers re-classified by hand (optional)
    configs/<slug>-corrections.toml   misread words and badly cut pictures (optional)
    work/<slug>/                 intermediate files: marker output, clean markdown, audit
    albums/<slug>/               the arrenger album: specs, crops, typed files
    output/<slug>/               the result: chapters, img/, scores
"""

import os
import tomllib
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path


def project_root() -> Path:
    """The folder that holds configs/, work/, output/ (BOOK_EXTRACTION_ROOT overrides it)."""
    env = os.environ.get("BOOK_EXTRACTION_ROOT")
    return Path(env).resolve() if env else Path(__file__).resolve().parents[2]


class BookError(Exception):
    """Something the user has to fix; the command line prints it without a stack trace."""


@dataclass(frozen=True)
class Book:
    slug: str
    root: Path

    @classmethod
    def named(cls, slug: str, root: Path | None = None) -> "Book":
        if not slug or "/" in slug or slug.startswith((".", "-")):
            raise BookError(f"not a book slug: {slug!r}")
        return cls(slug, root or project_root())

    @property
    def config_path(self) -> Path:
        return self.root / "configs" / f"{self.slug}.toml"

    @property
    def fixups_path(self) -> Path:
        return self.root / "configs" / f"{self.slug}-fixups.txt"

    @property
    def corrections_path(self) -> Path:
        return self.root / "configs" / f"{self.slug}-corrections.toml"

    @property
    def work(self) -> Path:
        return self.root / "work" / self.slug

    @property
    def clean_md(self) -> Path:
        return self.work / f"{self.slug}-clean.md"

    @property
    def album(self) -> Path:
        return self.root / "albums" / self.slug

    @property
    def out(self) -> Path:
        return self.root / self.config.get("out", f"output/{self.slug}")

    @cached_property
    def config(self) -> dict:
        if not self.config_path.exists():
            return {}
        return tomllib.loads(self.config_path.read_text(encoding="utf-8"))

    @cached_property
    def corrections(self) -> dict:
        if not self.corrections_path.exists():
            return {}
        try:
            return tomllib.loads(self.corrections_path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as e:
            raise BookError(f"{self.corrections_path}: {e}") from None

    @property
    def source(self) -> Path | None:
        """The PDF, EPUB or HTML file the book is made from (`source` in the config)."""
        src = self.config.get("source")
        return self.root / src if src else None
