"""Check installable bundles rather than the source user's local environment."""

import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ["comseba-report", "write-research-report-parent-message"]


@pytest.mark.parametrize("platform", ["codex", "claude-code"])
def test_skills_are_self_contained(platform: str) -> None:
    for name in SKILLS:
        folder = ROOT / platform / "skills" / name
        text = (folder / "SKILL.md").read_text(encoding="utf-8")
        metadata = yaml.safe_load(text.split("---", 2)[1])
        assert metadata["name"] == name
        assert metadata["description"]
        for file in folder.rglob("*.md"):
            content = re.sub(r"```[\s\S]*?```", "", file.read_text(encoding="utf-8"))
            assert "/Users/" not in content
            for link in re.findall(r"\]\(([^)]+)\)", content):
                if not link.startswith(("https://", "http://", "#", "<")):
                    assert (file.parent / link.split("#")[0]).is_file(), (file, link)


def test_common_content_is_identical_across_platforms() -> None:
    for name in SKILLS:
        source = ROOT / "codex" / "skills" / name
        target = ROOT / "claude-code" / "skills" / name
        for file in source.rglob("*"):
            relative = file.relative_to(source)
            if not file.is_file() or "__pycache__" in relative.parts or ".pytest_cache" in relative.parts:
                continue
            if relative == Path("PLATFORM.md") or "agents" in relative.parts:
                continue
            assert file.read_bytes() == (target / relative).read_bytes(), relative


@pytest.mark.parametrize("platform", ["codex", "claude-code"])
def test_installed_report_builder_runs_without_external_skill(platform: str, tmp_path: Path) -> None:
    dest = tmp_path / "skills"
    subprocess.run([sys.executable, str(ROOT / "scripts/install.py"), "--platform", platform,
                    "--dest", str(dest)], check=True, capture_output=True, text=True)
    md = tmp_path / "report.md"
    md.write_text("---\ntitle: 가상 탐구 보고서\n---\n\n# 탐구 동기\n\n자료의 조건을 비교한다.\n",
                  encoding="utf-8")
    output = tmp_path / "report.hwpx"
    result = subprocess.run([sys.executable, str(dest / "comseba-report/scripts/build_hwpx.py"),
                             str(md), "-o", str(output)], check=False, cwd=tmp_path,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    with ZipFile(output) as archive:
        assert archive.testzip() is None
        header = ET.fromstring(archive.read("Contents/header.xml"))
        assert {item.get("textColor") for item in header.iter()
                if item.tag.endswith("}charPr")} == {"#000000"}


def test_installer_preserves_existing_skill_and_backs_up_on_replace(tmp_path: Path) -> None:
    dest = tmp_path / "skills"
    existing = dest / "comseba-report"
    existing.mkdir(parents=True)
    (existing / "local.txt").write_text("keep this local customization", encoding="utf-8")
    command = [sys.executable, str(ROOT / "scripts/install.py"), "--platform", "codex",
               "--dest", str(dest)]
    rejected = subprocess.run(command, check=False, capture_output=True, text=True)
    assert rejected.returncode == 1
    assert (existing / "local.txt").read_text() == "keep this local customization"
    assert not (dest / SKILLS[1]).exists()

    subprocess.run(command + ["--replace"], check=True, capture_output=True, text=True)
    assert (existing / "SKILL.md").is_file()
    backups = list((tmp_path / "skill-backups").glob("*/comseba-report/local.txt"))
    assert len(backups) == 1
    assert backups[0].read_text() == "keep this local customization"
