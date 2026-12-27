"""Shared release metadata used by the CI runner and local verifier."""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from scripts.release_names import expected_names

REPOSITORY = "shenminglinyi/PlotPilot"


def release_files(version: str) -> dict[str, str]:
    base = f"https://github.com/{REPOSITORY}/releases/download/v{version}"
    return {name: f"{base}/{name}" for name in sorted(expected_names(version))}


def read_notes(version: str, root: Path) -> tuple[str, str, str]:
    path = root / "docs" / "releases" / f"{version}.md"
    if not path.is_file():
        raise SystemExit(f"write release notes in {path} before publishing")
    lines = path.read_text(encoding="utf-8").strip().splitlines()
    if (len(lines) < 3 or not lines[0].startswith("# ")
            or not re.search(rf"(?<![\d.]){re.escape(version)}(?![\d.\-])", lines[0])
            or lines[1].strip() or not lines[2].strip()):
        raise SystemExit(f"{path} needs a versioned '# ' title, blank line and one-line summary")
    page = "\n".join(lines[2:])
    links = set(re.findall(r"\]\((https://github\.com/[^)]+/releases/download/[^)]+)\)", page))
    installers = {url for name, url in release_files(version).items() if name.endswith((".exe", ".dmg"))}
    if links and links != installers:
        raise SystemExit(f"release notes have stale or incomplete installer links for {version}")
    return lines[0][2:].strip(), lines[2], page


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("--out-dir", type=Path)
    args = parser.parse_args()
    title, summary, page = read_notes(args.version, Path(__file__).resolve().parents[1])
    print(title, summary, sep="\n")
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / "release-title.txt").write_text(title + "\n", encoding="utf-8")
        (args.out_dir / "release-notes.md").write_text(page + "\n", encoding="utf-8")
