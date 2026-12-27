"""Shared bookkeeping of the converters: skip what is done, keep a list of what failed."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Result:
    done: int = 0
    skipped: int = 0
    failures: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        return f"{self.done} converted, {self.skipped} already present, {len(self.failures)} failed"


def fresh(dst: Path, src: Path) -> bool:
    """dst exists, is not empty and is not older than its source."""
    return dst.exists() and dst.stat().st_size > 0 and dst.stat().st_mtime >= src.stat().st_mtime


def convert_all(sources: Iterable[Path], out_dir: Path, suffix: str,
                convert: Callable[[Path, Path], None]) -> Result:
    """Run convert(src, dst) for every source without an up-to-date result in out_dir.

    One bad file does not stop the batch: it is named in out_dir/failures.txt.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    result = Result()
    for src in sources:
        dst = out_dir / (src.stem + suffix)
        if fresh(dst, src):
            result.skipped += 1
            continue
        try:
            convert(src, dst)
            result.done += 1
        except Exception as e:  # noqa: BLE001 - log and go on with the batch
            dst.unlink(missing_ok=True)
            result.failures.append(f"{src.name}: {type(e).__name__}: {e}")
    (out_dir / "failures.txt").write_text("".join(f"{f}\n" for f in result.failures), encoding="utf-8")
    return result
