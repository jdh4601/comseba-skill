"""Install one platform's skills, preserving existing installs unless --replace is set."""

import argparse
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def install(platform: str, destination: Path, replace: bool = False) -> None:
    source = ROOT / platform / "skills"
    skills = sorted(path for path in source.iterdir() if path.is_dir())
    existing = [destination / skill.name for skill in skills
                if (destination / skill.name).exists()]
    if existing and not replace:
        raise FileExistsError("Already installed; use --replace to back up and replace: "
                              + ", ".join(str(path) for path in existing))
    destination.mkdir(parents=True, exist_ok=True)
    backup_root = destination.parent / "skill-backups" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for skill in skills:
        target = destination / skill.name
        if target.exists():
            backup_root.mkdir(parents=True, exist_ok=True)
            backup = backup_root / target.name
            shutil.move(str(target), str(backup))
            print(f"backup: {backup}")
        shutil.copytree(skill, target, ignore=shutil.ignore_patterns(
            ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"))
        print(f"installed: {target}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=["codex", "claude-code"], required=True)
    parser.add_argument("--dest", type=Path, help="Custom skills directory")
    parser.add_argument("--replace", action="store_true", help="Back up existing skills before replacing")
    args = parser.parse_args()
    default = Path.home() / (".codex" if args.platform == "codex" else ".claude") / "skills"
    try:
        install(args.platform, (args.dest or default).expanduser(), args.replace)
    except FileExistsError as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
