"""Validate the final multi-platform Tauri updater manifest and signatures."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]


REQUIRED_PLATFORMS = {
    "windows-x86_64",
    "windows-x86_64-nsis",
    "darwin-aarch64",
    "darwin-aarch64-app",
    "darwin-x86_64",
    "darwin-x86_64-app",
}


def fail(message: str) -> None:
    raise SystemExit(f"invalid updater manifest: {message}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--assets-dir", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--verify-signatures", action="store_true", help="verify all three payloads with the Tauri public key")
    args = parser.parse_args()

    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(str(exc))
    if manifest.get("version") != args.version:
        fail(f"version must be {args.version!r}")

    platforms = manifest.get("platforms")
    if not isinstance(platforms, dict):
        fail("platforms must be an object")
    missing = REQUIRED_PLATFORMS - set(platforms)
    if missing:
        fail(f"required platforms are missing: {', '.join(sorted(missing))}")

    expected_prefix = f"/{args.repository.strip('/')}/releases/download/{args.tag}/"
    resolved: dict[str, tuple[str, str]] = {}
    for platform in sorted(REQUIRED_PLATFORMS):
        entry = platforms[platform]
        if not isinstance(entry, dict):
            fail(f"{platform} must be an object")
        signature = entry.get("signature")
        url = entry.get("url")
        if not isinstance(signature, str) or not signature.strip():
            fail(f"{platform}.signature is missing")
        if not isinstance(url, str):
            fail(f"{platform}.url is missing")

        parsed = urlparse(url)
        path = unquote(parsed.path)
        if parsed.scheme != "https" or parsed.hostname != "github.com":
            fail(f"{platform}.url must use public GitHub HTTPS downloads")
        if not path.startswith(expected_prefix):
            fail(f"{platform}.url does not point to {args.tag}")
        asset_name = Path(path).name
        if platform.startswith("windows-"):
            suffix = "x64-setup.exe"
        else:
            suffix = "aarch64.app.tar.gz" if platform.startswith("darwin-aarch64") else "x64.app.tar.gz"
        expected = f"PlotPilot_{args.version}_{suffix}"
        if path != expected_prefix + expected or parsed.query or parsed.fragment:
            fail(f"{platform} must use {expected}")
        asset = args.assets_dir / asset_name
        signature_file = args.assets_dir / f"{asset_name}.sig"
        if not asset.is_file():
            fail(f"asset is missing: {asset_name}")
        try:
            expected_signature = signature_file.read_text(encoding="utf-8").strip()
        except OSError as exc:
            fail(str(exc))
        if signature != expected_signature:
            fail(f"{platform}.signature does not match {signature_file.name}")
        resolved[platform] = (asset_name, signature)

    for aliases in (
        ("windows-x86_64", "windows-x86_64-nsis"),
        ("darwin-aarch64", "darwin-aarch64-app"),
        ("darwin-x86_64", "darwin-x86_64-app"),
    ):
        if len({resolved[name] for name in aliases}) != 1:
            fail(f"platform aliases do not reference the same artifact: {aliases}")

    if args.verify_signatures:
        config = json.loads((ROOT / "frontend/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))
        payloads = sorted({name for name, _ in resolved.values()})
        subprocess.run(
            [
                "cargo", "run", "--quiet", "--locked", "--release",
                "--manifest-path", str(ROOT / "scripts/verify_updater_signatures/Cargo.toml"),
                "--target-dir", str(ROOT / "build/updater-signatures"),
                "--", config["plugins"]["updater"]["pubkey"],
                *(str(args.assets_dir / name) for name in payloads),
            ],
            check=True,
        )
    print(f"updater manifest {args.version} is valid for {', '.join(sorted(REQUIRED_PLATFORMS))}")


if __name__ == "__main__":
    main()
