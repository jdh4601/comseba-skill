"""Generate self-contained Claude Code skills from the Codex distribution."""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    for source in sorted((ROOT / "codex" / "skills").iterdir()):
        if not source.is_dir():
            continue
        target = ROOT / "claude-code" / "skills" / source.name
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target, ignore=shutil.ignore_patterns(
            ".venv", "__pycache__", ".pytest_cache", ".ruff_cache", "agents"))
        platform = (target / "PLATFORM.md").read_text(encoding="utf-8")
        platform = platform.replace("Codex", "Claude Code")
        platform = platform.replace("~/.codex/skills/", "~/.claude/skills/")
        platform = platform.replace("--platform codex", "--platform claude-code")
        platform = platform.replace("`spawn_agent`", "`Agent`")
        platform = platform.replace("$comseba-report", "/comseba-report")
        platform = platform.replace("$write-research-report-parent-message",
                                    "/write-research-report-parent-message")
        (target / "PLATFORM.md").write_text(platform, encoding="utf-8")
        print(f"synced: {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
