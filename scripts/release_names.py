"""Check both GitHub asset names and user-visible labels before publishing."""

from __future__ import annotations

import json
import sys


def expected_names(version: str) -> set[str]:
    prefix = f"PlotPilot_{version}_"
    signed = {prefix + suffix for suffix in ("x64-setup.exe", "aarch64.app.tar.gz", "x64.app.tar.gz")}
    return signed | {f"{name}.sig" for name in signed} | {"latest.json", prefix + "x64.dmg", prefix + "aarch64.dmg"}


def validate_names(version: str, assets: list[dict]) -> None:
    expected = expected_names(version)
    actual = {asset["name"] for asset in assets}
    if actual != expected or len(assets) != len(expected):
        raise SystemExit(f"Expected nine unique files for {version}. Missing {expected - actual}, unexpected {actual - expected}")
    for asset in assets:
        # A double dot can survive in the label even when GitHub normalizes the URL.
        if asset.get("label") and asset["label"] != asset["name"]:
            raise SystemExit(f"Label mismatch for {asset['name']}: {asset['label']!r}")


if __name__ == "__main__":
    validate_names(sys.argv[1], json.load(sys.stdin)["assets"])
    print("All nine desktop filenames and display labels verified.")
