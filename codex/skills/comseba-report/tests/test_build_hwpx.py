"""End-to-end tests for build_hwpx: markdown report → styled .hwpx."""

from __future__ import annotations

import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

import pytest
from hwpx import HwpxDocument

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_hwpx import build

REPORT_MD = """---
title: 초음파 반사를 이용한 거리 측정
subtitle: 테스트고등학교 2학년 홍길동 | 희망 진로 공학
---

# 1. 탐구 동기

나는 **초음파**가 거리를 재는 원리가 궁금했다.[1]

![그림 1. 반사 원리 개념도](fig1.png){width=60%}

| 분야 | 아이디어 |
|---|---|
| 자동차 | 주차 보조 |

# 참고 자료

[1] 예시 기관, 「Ultrasound」 <https://example.com/ultrasound>
"""


def _png() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\x10\x20\x30" * 2 for _ in range(2))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@pytest.fixture()
def report_md(tmp_path: Path) -> Path:
    (tmp_path / "fig1.png").write_bytes(_png())
    path = tmp_path / "report.md"
    path.write_text(REPORT_MD, encoding="utf-8")
    return path


def _all_xml(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        return "".join(
            archive.read(n).decode("utf-8") for n in archive.namelist() if n.endswith(".xml")
        )


def test_build_creates_valid_hwpx_with_report_content(report_md: Path, tmp_path: Path) -> None:
    out = tmp_path / "report.hwpx"

    build(report_md, out, header="2026학년도 2학기 | 물리 탐구보고서", footer="홍길동")

    doc = HwpxDocument.open(out)
    assert doc.validate().ok
    text = doc.text.plain()
    for expected in ["초음파 반사를 이용한 거리 측정", "테스트고등학교 2학년 홍길동",
                     "1. 탐구 동기", "초음파가 거리를", "그림 1. 반사 원리 개념도",
                     "주차 보조", "https://example.com/ultrasound"]:
        assert expected in text
    assert len(doc.tables.all) == 1
    assert len(doc.media.images) == 1


def test_build_writes_header_footer_and_table_header_style(report_md: Path, tmp_path: Path) -> None:
    out = tmp_path / "report.hwpx"

    build(report_md, out, header="2026학년도 2학기 | 물리 탐구보고서", footer="홍길동")

    xml = _all_xml(out)
    assert "2026학년도 2학기 | 물리 탐구보고서" in xml
    assert "홍길동" in xml
    assert "pageNum" in xml or "PAGE" in xml.upper()
    assert "#DCE6F0" in xml.upper()  # table header row shading
    with zipfile.ZipFile(out) as archive:
        header = ET.fromstring(archive.read("Contents/header.xml"))
    colors = {item.get("textColor") for item in header.iter()
              if item.tag.endswith("}charPr")}
    assert colors == {"#000000"}
    assert all(item.get("widowOrphan") == "1" for item in header.iter()
               if item.tag.endswith("}breakSetting"))


def test_build_preserves_colors_when_explicitly_requested(report_md: Path, tmp_path: Path) -> None:
    out = tmp_path / "report.hwpx"

    build(report_md, out, preserve_text_colors=True)

    assert "#15344D" in _all_xml(out).upper()


def test_build_leaves_no_intermediate_docx(report_md: Path, tmp_path: Path) -> None:
    out = tmp_path / "report.hwpx"

    build(report_md, out)

    assert not list(tmp_path.glob("*.docx"))


def test_build_fails_when_image_file_is_missing(tmp_path: Path) -> None:
    md = tmp_path / "report.md"
    md.write_text("# 제목\n\n![그림 1. 없는 그림](missing.png)\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="missing.png"):
        build(md, tmp_path / "report.hwpx")

    assert not (tmp_path / "report.hwpx").exists()
