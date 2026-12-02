"""Build a styled 한글(.hwpx) 탐구보고서 from a markdown report.

Pipeline: markdown → pandoc(docx, assets/reference.docx styles)
          → header/footer + table header styling → docx-to-hwpx skill → verify.

Usage (run with the skill's venv Python):
    .venv/bin/python scripts/build_hwpx.py report.md \
        -o 홍길동_탐구보고서.hwpx --header "2026학년도 2학기 | 물리 탐구보고서" \
        --footer "OO고등학교 2학년 홍길동"
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

SKILL_DIR = Path(__file__).resolve().parents[1]
REFERENCE_DOCX = SKILL_DIR / "assets" / "reference.docx"
TABLE_HEADER_FILL = "DCE6F0"
HEADER_FOOTER_SIZE = Pt(8)

from docx_to_hwpx import convert
from verify import source_texts


def run_pandoc(markdown: Path, output_docx: Path) -> None:
    cmd = [
        "pandoc", str(markdown), "-o", str(output_docx),
        "--reference-doc", str(REFERENCE_DOCX),
        "--resource-path", str(markdown.parent),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"pandoc failed for {markdown}: {result.stderr.strip()}")
    # pandoc only warns on a missing image and swaps in the alt text; a report
    # silently losing its figures is worse than a failed build.
    unfetched = [line for line in result.stderr.splitlines() if "Could not fetch resource" in line]
    if unfetched:
        raise RuntimeError(f"image not found (path is relative to {markdown.parent}): {unfetched}")


def _set_text(paragraph: docx.text.paragraph.Paragraph, text: str, align: int) -> None:
    for child in list(paragraph._p):
        if child.tag != qn("w:pPr"):
            paragraph._p.remove(child)
    paragraph.alignment = align
    run = paragraph.add_run(text)
    run.font.size = HEADER_FOOTER_SIZE


def _append_page_field(paragraph: docx.text.paragraph.Paragraph) -> None:
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    paragraph._p.append(field)


def apply_header_footer(document: docx.document.Document, header: str | None, footer: str | None) -> None:
    section = document.sections[0]
    if header:
        _set_text(section.header.paragraphs[0], header, WD_ALIGN_PARAGRAPH.LEFT)
    footer_paragraph = section.footer.paragraphs[0]
    _set_text(footer_paragraph, f"{footer}  |  " if footer else "", WD_ALIGN_PARAGRAPH.RIGHT)
    _append_page_field(footer_paragraph)


def style_table_headers(document: docx.document.Document) -> None:
    """Pandoc relies on conditional table styles, which HWPX cannot express; bake them in."""
    for table in document.tables:
        for cell in table.rows[0].cells:
            shading = OxmlElement("w:shd")
            shading.set(qn("w:val"), "clear")
            shading.set(qn("w:fill"), TABLE_HEADER_FILL)
            cell._tc.get_or_add_tcPr().append(shading)
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.bold = True


def verify(markdown_docx: Path, output: Path) -> list[str]:
    from hwpx import HwpxDocument

    doc = HwpxDocument.open(output)
    if not doc.validate().ok:
        raise RuntimeError(f"invalid hwpx: {[str(e) for e in doc.validate().errors][:3]}")
    converted = re.sub(r"\s", "", doc.text.plain())
    return [t for t in source_texts(markdown_docx) if re.sub(r"\s", "", t) not in converted]


def finalize_layout(output: Path, preserve_text_colors: bool) -> None:
    """Normalize text colors and protect paragraphs from single-line page splits."""
    with zipfile.ZipFile(output) as source:
        entries = [(info, source.read(info.filename)) for info in source.infolist()]
    with zipfile.ZipFile(output, "w") as target:
        for info, data in entries:
            if info.filename == "Contents/header.xml":
                text = data.decode("utf-8")
                if not preserve_text_colors:
                    text = re.sub(r'textColor="[^"]*"', 'textColor="#000000"', text)
                text = text.replace('widowOrphan="0"', 'widowOrphan="1"')
                data = text.encode("utf-8")
            target.writestr(info, data)


def build(markdown: Path, output: Path, header: str | None = None,
          footer: str | None = None, keep_docx: bool = False,
          preserve_text_colors: bool = False) -> list[str]:
    """Render *markdown* into *output* (.hwpx). Returns texts missing after conversion."""
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        intermediate = Path(tmp) / f"{output.stem}.docx"
        run_pandoc(markdown, intermediate)
        document = docx.Document(str(intermediate))
        apply_header_footer(document, header, footer)
        style_table_headers(document)
        document.save(str(intermediate))
        not_converted = convert(intermediate, output)
        finalize_layout(output, preserve_text_colors)
        missing = verify(intermediate, output)
        if keep_docx:
            intermediate.replace(output.with_suffix(".docx"))
    return not_converted + [f"text: {t[:40]}" for t in missing]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("markdown", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--header", help="머리말 (예: '2026학년도 2학기 | 물리 탐구보고서')")
    parser.add_argument("--footer", help="꼬리말 앞부분, 뒤에 쪽 번호가 붙음 (예: 'OO고 2학년 홍길동')")
    parser.add_argument("--keep-docx", action="store_true", help="중간 docx도 남김")
    parser.add_argument("--preserve-text-colors", action="store_true",
                        help="원본 양식이나 사용자가 지정한 글자색을 유지(기본: 검정)")
    args = parser.parse_args()
    if not args.markdown.exists():
        parser.error(f"markdown not found: {args.markdown}")
    output = args.output or args.markdown.with_suffix(".hwpx")
    problems = build(args.markdown, output, args.header, args.footer, args.keep_docx,
                     args.preserve_text_colors)
    print(f"saved: {output}")
    for problem in problems:
        print(f"warning: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
