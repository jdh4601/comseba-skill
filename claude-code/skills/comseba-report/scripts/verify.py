"""Verify a docx→hwpx conversion: schema validity + every source paragraph present.

Usage: python verify.py input.docx output.hwpx
Exit code 0 when valid and nothing is missing, 1 otherwise.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import docx
from hwpx import HwpxDocument

sys.path.insert(0, str(Path(__file__).resolve().parent))

from docx_to_hwpx import _text_runs


def _squash(text: str) -> str:
    return re.sub(r"\s", "", text)


def source_texts(path: Path) -> list[str]:
    source = docx.Document(str(path))
    paragraphs = ["".join(r.text for r in _text_runs(p)) for p in source.paragraphs]
    cells = [c.text for t in source.tables for row in t.rows for c in row.cells]
    return [t for t in paragraphs + cells if _squash(t)]


def main() -> int:
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    doc = HwpxDocument.open(out)
    report = doc.validate()
    converted = _squash(doc.text.plain())
    missing = [t for t in source_texts(src) if _squash(t) not in converted]
    print(f"valid={report.ok} errors={len(report.errors)} "
          f"tables={len(doc.tables.all)} images={len(doc.media.images)} missing={len(missing)}")
    for error in report.errors[:5]:
        print(f"  error: {error}")
    for text in missing[:10]:
        print(f"  missing: {text[:60]}")
    return 0 if report.ok and not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
