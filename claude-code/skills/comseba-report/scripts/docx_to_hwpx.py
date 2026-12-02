"""Convert a .docx (Word) document into a .hwpx (Hancom) document.

Usage:
    python docx_to_hwpx.py input.docx [output.hwpx] [--font "맑은 고딕"]

Preserves: paragraph order, run bold/italic/underline/size/color, alignment,
paragraph spacing, headings (as styled text), tables (incl. merged cells and
cell shading), inline images, header/footer text, footer page number, page
size and margins.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import docx
from docx.document import Document as DocxDocument
from docx.oxml.ns import qn
from docx.table import Table as DocxTable
from docx.text.hyperlink import Hyperlink
from docx.text.paragraph import Paragraph as DocxParagraph
from docx.text.run import Run as DocxRun
from hwpx import HwpxDocument

EMU_PER_HWPUNIT = 127  # 1 inch = 914400 EMU = 7200 HWPUNIT
EMU_PER_PT = 12700
EMU_PER_MM = 36000
DEFAULT_FONT_SIZE_PT = 10.0
# Word "multiple" line spacing renders tighter than HWP percent; 1.0 ≈ 130%.
LINE_SPACING_FACTOR = 130
# Mac-only fonts are swapped so the file looks right on Windows Hancom too.
FONT_MAP = {
    "Apple SD Gothic Neo": "맑은 고딕",
    "AppleGothic": "맑은 고딕",
    "AppleMyungjo": "바탕",
    "Calibri": "맑은 고딕",
    "Cambria": "바탕",
}
ALIGN_MAP = {"left": "LEFT", "start": "LEFT", "center": "CENTER", "right": "RIGHT",
             "end": "RIGHT", "both": "JUSTIFY", "distribute": "DISTRIBUTE"}


@dataclass(frozen=True)
class RunFormat:
    bold: bool
    italic: bool
    underline: bool
    size: float
    color: str | None
    font: str | None


def emu_to_hwp(emu: int | None) -> int | None:
    return None if emu is None else round(emu / EMU_PER_HWPUNIT)


def _style_chain(style: Any) -> list[Any]:
    chain = []
    while style is not None:
        chain.append(style)
        style = style.base_style
    return chain


def _first(values: list[Any]) -> Any:
    return next((v for v in values if v is not None), None)


def _doc_default_rpr(document: DocxDocument) -> Any:
    styles_el = document.styles.element
    return styles_el.find(f"{qn('w:docDefaults')}/{qn('w:rPrDefault')}/{qn('w:rPr')}")


def _font_name(font: Any) -> str | None:
    rfonts = font.element.rPr.rFonts if font.element.rPr is not None else None
    if rfonts is None:
        return font.name
    return rfonts.get(qn("w:eastAsia")) or font.name


def resolve_run_format(run: DocxRun, paragraph: DocxParagraph, font_override: str | None) -> RunFormat:
    """Compute effective run formatting: run → paragraph style chain → defaults."""
    fonts = [run.font] + [s.font for s in _style_chain(paragraph.style)]
    size = _first([f.size for f in fonts])
    color = _first([f.color.rgb if f.color is not None and f.color.type else None for f in fonts])
    name = _first([_font_name(f) for f in fonts])
    mapped = font_override or FONT_MAP.get(name or "", name)
    return RunFormat(
        bold=bool(_first([f.bold for f in fonts])),
        italic=bool(_first([f.italic for f in fonts])),
        underline=bool(_first([f.underline for f in fonts])),
        size=size.pt if size is not None else DEFAULT_FONT_SIZE_PT,
        color=f"#{color}" if color is not None else None,
        font=mapped,
    )


def resolve_paragraph_format(paragraph: DocxParagraph) -> dict[str, Any]:
    formats = [paragraph.paragraph_format] + [
        s.paragraph_format for s in _style_chain(paragraph.style)
    ]
    jc = _first([f.alignment for f in formats])
    before = _first([f.space_before for f in formats])
    after = _first([f.space_after for f in formats])
    line = _first([f.line_spacing for f in formats])
    result: dict[str, Any] = {}
    if jc is not None:
        result["alignment"] = ALIGN_MAP.get(str(jc).split()[0].lower(), "LEFT")
    if before is not None:
        result["spacing_before_pt"] = before / EMU_PER_PT
    if after is not None:
        result["spacing_after_pt"] = after / EMU_PER_PT
    if isinstance(line, float):
        result["line_spacing_percent"] = round(line * LINE_SPACING_FACTOR)
    if paragraph.style is not None and paragraph.style.name.startswith("Heading"):
        result["keep_with_next"] = True
    return result


def _paragraph_alignment_name(paragraph: DocxParagraph) -> str:
    jc = paragraph.paragraph_format.alignment
    if jc is None:
        for style in _style_chain(paragraph.style):
            if style.paragraph_format.alignment is not None:
                jc = style.paragraph_format.alignment
                break
    return ALIGN_MAP.get(str(jc).split()[0].lower(), "LEFT") if jc is not None else "LEFT"


def _text_runs(paragraph: DocxParagraph) -> list[DocxRun]:
    """Runs in reading order, including those nested in hyperlinks."""
    runs: list[DocxRun] = []
    for item in paragraph.iter_inner_content():
        runs.extend(item.runs if isinstance(item, Hyperlink) else [item])
    return runs


def _image_blips(run: DocxRun) -> list[tuple[str, int, int]]:
    """Return (rel_id, cx_emu, cy_emu) for each inline/anchored picture in a run."""
    found = []
    for drawing in run.element.findall(qn("w:drawing")):
        extent = drawing.find(f".//{qn('wp:extent')}")
        blip = drawing.find(f".//{qn('a:blip')}")
        if extent is None or blip is None:
            continue
        found.append((blip.get(qn("r:embed")), int(extent.get("cx")), int(extent.get("cy"))))
    return found


class Converter:
    def __init__(self, source: DocxDocument, font_override: str | None) -> None:
        self.source = source
        self.font_override = font_override
        self.doc = HwpxDocument.new()
        self.missing: list[str] = []

    # ---- page / header / footer -------------------------------------------
    def apply_page_setup(self) -> None:
        section = self.source.sections[0]
        self.doc.page.set_size(width=emu_to_hwp(section.page_width),
                               height=emu_to_hwp(section.page_height))
        self.doc.page.set_margins(
            left=emu_to_hwp(section.left_margin), right=emu_to_hwp(section.right_margin),
            top=emu_to_hwp(section.top_margin), bottom=emu_to_hwp(section.bottom_margin),
            header=emu_to_hwp(section.header_distance), footer=emu_to_hwp(section.footer_distance),
        )
        self._apply_header_footer(section)

    def _apply_header_footer(self, section: Any) -> None:
        header_text = "\n".join(p.text for p in section.header.paragraphs if p.text.strip())
        if header_text:
            align = _paragraph_alignment_name(section.header.paragraphs[0])
            self.doc.page.set_header(content=[{"text": header_text, "align": align}])
        footer_paras = section.footer.paragraphs
        footer_text = "".join(p.text for p in footer_paras)
        has_page_field = any(
            "PAGE" in (el.get(qn("w:instr")) or "") or "PAGE" in (el.text or "")
            for p in footer_paras
            for el in p._p.iter(qn("w:fldSimple"), qn("w:instrText"))
        )
        align = _paragraph_alignment_name(footer_paras[0]) if footer_paras else "CENTER"
        if has_page_field:
            self.doc.page.set_page_number(target="footer", prefix=footer_text, align=align)
        elif footer_text.strip():
            self.doc.page.set_footer(content=[{"text": footer_text, "align": align}])

    # ---- body ---------------------------------------------------------------
    def convert_body(self) -> None:
        body = self.source.element.body
        for child in body.iterchildren():
            if child.tag == qn("w:p"):
                self.add_body_paragraph(DocxParagraph(child, self.source))
            elif child.tag == qn("w:tbl"):
                self.add_table(DocxTable(child, self.source))
        self._drop_leading_blank_paragraph()

    def _drop_leading_blank_paragraph(self) -> None:
        first = self.doc.paragraphs[0]
        if not first.text and len(self.doc.paragraphs) > 1 and not list(first.element.iter("*"))[1:]:
            first.element.getparent().remove(first.element)

    def _run_kwargs(self, fmt: RunFormat) -> dict[str, Any]:
        return {"bold": fmt.bold, "italic": fmt.italic, "underline": fmt.underline,
                "size": fmt.size, "color": fmt.color, "font": fmt.font}

    def _fill_runs(self, target: Any, paragraph: DocxParagraph) -> None:
        for run in _text_runs(paragraph):
            if run.text:
                fmt = resolve_run_format(run, paragraph, self.font_override)
                target.add_run(run.text, **self._run_kwargs(fmt))

    def add_body_paragraph(self, paragraph: DocxParagraph) -> None:
        images = [img for run in paragraph.runs for img in _image_blips(run)]
        if images:
            for rel_id, cx, cy in images:
                self.add_image(rel_id, cx, cy, _paragraph_alignment_name(paragraph))
            if not paragraph.text.strip():
                return
        target = self.doc.add_paragraph("", include_run=False, inherit_style=False)
        self._fill_runs(target, paragraph)
        if paragraph.text.strip():
            fmt = resolve_paragraph_format(paragraph)
            if fmt:
                self.doc.styles.apply_paragraph_format(paragraphs=[target], **fmt)

    def add_image(self, rel_id: str, cx: int, cy: int, align: str) -> None:
        part = self.source.part.related_parts.get(rel_id)
        if part is None:
            self.missing.append(f"image rel {rel_id}")
            return
        ext = Path(part.partname).suffix.lstrip(".").lower() or "png"
        self.doc.add_picture(part.blob, "jpg" if ext == "jpeg" else ext,
                             width_mm=cx / EMU_PER_MM, height_mm=cy / EMU_PER_MM,
                             align=align)

    # ---- tables -------------------------------------------------------------
    def add_table(self, table: DocxTable) -> None:
        grid = table._tbl.tblGrid
        col_widths = [int(c.get(qn("w:w")) or 0) for c in grid.findall(qn("w:gridCol"))]
        n_rows, n_cols = len(table.rows), len(col_widths)
        total_twips = sum(col_widths) or n_cols * 1000
        hwp_table = self.doc.add_table(n_rows, n_cols, width=round(total_twips * 5))  # twip→HWPUNIT
        if all(col_widths):
            hwp_table.set_column_widths(col_widths)
        merges = self._fill_table_cells(table, hwp_table)
        for r0, c0, r1, c1 in sorted(merges, reverse=True):
            hwp_table.merge_cells(r0, c0, r1, c1)

    def _fill_table_cells(self, table: DocxTable, hwp_table: Any) -> list[tuple[int, int, int, int]]:
        merges: list[tuple[int, int, int, int]] = []
        vmerge_start: dict[int, int] = {}
        for r, row in enumerate(table.rows):
            col = 0
            for tc in row._tr.tc_lst:
                span, vmerge = tc.grid_span, tc.vMerge
                if vmerge == "continue":
                    start = vmerge_start.get(col, r - 1)
                    merges = [m for m in merges if not (m[0] == start and m[1] == col)]
                    merges.append((start, col, r, col + span - 1))
                else:
                    if vmerge == "restart":
                        vmerge_start[col] = r
                    if span > 1:
                        merges.append((r, col, r, col + span - 1))
                    self._fill_cell(hwp_table, r, col, tc, table)
                col += span
        return merges

    def _fill_cell(self, hwp_table: Any, row: int, col: int, tc: Any, table: DocxTable) -> None:
        hwp_cell = hwp_table.cell(row, col)
        paragraphs = [DocxParagraph(p, table) for p in tc.iterchildren(qn("w:p"))]
        first_target = hwp_cell.paragraphs[0]
        for run_el in list(first_target.element):
            if run_el.tag.endswith("}run"):
                first_target.element.remove(run_el)
        for index, paragraph in enumerate(paragraphs):
            target = first_target if index == 0 else hwp_cell.add_paragraph("")
            if index > 0:
                for run_el in list(target.element):
                    if run_el.tag.endswith("}run"):
                        target.element.remove(run_el)
            self._fill_runs(target, paragraph)
            fmt = resolve_paragraph_format(paragraph)
            fmt.pop("keep_with_next", None)
            if fmt:
                self.doc.styles.apply_paragraph_format(paragraphs=[target], **fmt)
        shd = tc.find(f"{qn('w:tcPr')}/{qn('w:shd')}")
        fill = shd.get(qn("w:fill")) if shd is not None else None
        if fill and fill.lower() not in ("auto", "ffffff"):
            hwp_table.set_cell_shading(row, col, f"#{fill}")

    # ---- output -------------------------------------------------------------
    def save(self, output: Path) -> None:
        self.doc.save_to_path(output)


def convert(source_path: Path, output_path: Path, font_override: str | None = None) -> list[str]:
    """Convert *source_path* (.docx) into *output_path* (.hwpx).

    Returns a list of elements that could not be converted.
    """
    converter = Converter(docx.Document(str(source_path)), font_override)
    converter.apply_page_setup()
    converter.convert_body()
    converter.save(output_path)
    return converter.missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--font", help="force one font for all text (e.g. '맑은 고딕')")
    args = parser.parse_args(argv)
    if args.input.suffix.lower() != ".docx" or not args.input.exists():
        parser.error(f"input must be an existing .docx file: {args.input}")
    output = args.output or args.input.with_suffix(".hwpx")
    missing = convert(args.input, output, args.font)
    print(f"saved: {output}")
    for item in missing:
        print(f"warning: not converted: {item}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
