"""Regression tests for native packaging, independent of PyInstaller and signing keys."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

import pytest
import yaml

from scripts import build_backend_pyinstaller as freeze
from scripts import build_installer, release_metadata

ROOT = Path(__file__).resolve().parents[3]


def source_tree(tmp_path):
    for rel in (*freeze.EXTRA_INPUTS, "VERSION", "frontend/src/App.vue", "application/tools.py",
                "official-plugins/sample/rule.tpl", "infrastructure/persistence/database/schema.sql",
                "shared/taxonomy/genre.yaml", "infrastructure/ai/prompts/local.j2"):
        path = tmp_path / rel
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text("sample", encoding="utf-8")
    return tmp_path


def test_backend_key_ignores_only_non_freeze_inputs(tmp_path, monkeypatch):
    root = source_tree(tmp_path)
    initial = freeze._fingerprint(root)
    for rel in ("VERSION", "frontend/src/App.vue"):
        (root / rel).write_text("updated", encoding="utf-8")
    assert freeze._fingerprint(root) == initial
    for rel in ("load_env.py", "application/tools.py", "scripts/start_daemon.py", "requirements-freeze.txt",
                "official-plugins/sample/rule.tpl", "infrastructure/persistence/database/schema.sql",
                "shared/taxonomy/genre.yaml", "infrastructure/ai/prompts/local.j2"):
        (root / rel).write_text("updated", encoding="utf-8")
        assert freeze._fingerprint(root) != initial, rel
        (root / rel).write_text("sample", encoding="utf-8")
    monkeypatch.setattr(freeze.platform, "machine", lambda: "different-cpu")
    assert freeze._fingerprint(root) != initial


@pytest.fixture
def cached(tmp_path, monkeypatch):
    bundle = tmp_path / "plotpilot-backend"
    binary = bundle / freeze.frozen_binary_filename()
    internal = bundle / "_internal"
    internal.mkdir(parents=True)
    binary.write_bytes(b"executable")
    (internal / "library").write_bytes(b"runtime")
    (internal / "VERSION").write_text("4.9.1", encoding="utf-8")
    stamp = bundle / ".freeze_stamp"
    stamp.write_text("key\n" + freeze._bundle_digest(bundle) + "\n", encoding="utf-8")
    (tmp_path / "VERSION").write_text("4.10.0\n", encoding="utf-8")
    for name, value in dict(PROJ_ROOT=tmp_path, BUNDLE_DIR=bundle, EXE_PATH=binary, STAMP_PATH=stamp).items():
        monkeypatch.setattr(freeze, name, value)
    monkeypatch.setattr(freeze, "_fingerprint", lambda: "key")
    monkeypatch.setattr(sys, "argv", ["freeze", "--reuse-only"])
    return internal


def test_version_refresh_on_hit_still_smoke_tests_frozen_executable(cached, monkeypatch):
    commands = []
    monkeypatch.setattr(subprocess, "run", lambda args, **kwargs: commands.append(args))
    monkeypatch.setattr(freeze, "_run_pyinstaller", lambda: pytest.fail("rebuilt a valid bundle"))
    freeze.main()
    assert (cached / "VERSION").read_text(encoding="utf-8") == "4.10.0\n"
    assert commands == [[str(freeze.EXE_PATH), "--check-providers", "4.10.0"]]
    assert freeze._cache_matches("key")
    assert not freeze._cache_matches("old-key")


def test_damaged_bundle_and_failed_provider_checks_cannot_pass(cached, monkeypatch):
    def reject(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "provider check")
    monkeypatch.setattr(subprocess, "run", reject)
    with pytest.raises(SystemExit):
        freeze.main()
    (cached / "library").write_bytes(b"damaged")
    assert not freeze._cache_matches("key")
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("ran damaged executable"))
    with pytest.raises(SystemExit):
        freeze.main()


def test_local_installer_compiles_once_and_passes_the_verified_digest(monkeypatch):
    calls = []

    def record(args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args, 0, stdout="digest-value\n")

    monkeypatch.setattr(subprocess, "run", record)
    monkeypatch.setattr(build_installer.shutil, "which", lambda name: name)
    digest = build_installer.build_frontend()
    assert build_installer.build_tauri(digest)
    assert len(calls) == 3
    assert calls[0][0] == ["npm", "run", "build"]
    assert calls[1][0][-1] == "--digest"
    assert "src-tauri/tauri.ci.conf.json" in calls[2][0]
    assert calls[2][1]["env"]["PLOTPILOT_DIST_SHA256"] == "digest-value"


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is needed to run the Tauri hook")
def test_prebuilt_hook_rejects_stale_frontend_files(tmp_path):
    script = tmp_path / "scripts/verify-prebuilt.mjs"
    script.parent.mkdir()
    shutil.copyfile(ROOT / "frontend/scripts/verify-prebuilt.mjs", script)
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<main>App</main>", encoding="utf-8")
    cmd = ["node", str(script)]
    digest = subprocess.check_output([*cmd, "--digest"], text=True).strip()
    env = {**os.environ, "PLOTPILOT_DIST_SHA256": digest}
    subprocess.run(cmd, env=env, check=True)
    (dist / "obsolete.js").write_text("old", encoding="utf-8")
    result = subprocess.run(cmd, env=env, capture_output=True, text=True)
    assert result.returncode != 0 and "differs from the verified build" in result.stderr


def test_frontend_archive_uses_local_paths_on_every_runner():
    workflow = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8"))
    steps = workflow["jobs"]["build"]["steps"]
    download = next(step for step in steps if step.get("uses", "").startswith("actions/download-artifact"))
    restore = next(step for step in steps if step.get("name") == "Restore shared frontend")
    archive = download["with"]["path"] + "/frontend.tar"
    # GNU tar interprets drive letters as remote hosts. Keep the archive workspace-relative.
    assert not archive.startswith("/") and not any(c in archive for c in ":$\\")
    assert shlex.split(restore["run"]) == ["tar", "-xf", archive, "-C", "frontend"]


def test_shared_frontend_and_unsigned_cache_warmup():
    workflow = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8"))
    jobs = workflow["jobs"]
    draft = next(step for step in jobs["prepare"]["steps"] if step.get("id") == "release")
    assert "github.event_name == 'push'" in draft["if"] and "github.ref_type == 'tag'" in draft["if"]
    assert "release_id != ''" in jobs["publish"]["if"]
    native = jobs["build"]
    assert set(native["needs"]) == {"prepare", "frontend"}
    assert set(jobs["publish"]["needs"]) == {"prepare", "build"}
    assert len(native["strategy"]["matrix"]["include"]) == 3
    assert "npm run build" in str(jobs["frontend"]["steps"])
    assert "npm run build" not in str(native["steps"])
    steps = native["steps"]
    restore = next(step for step in steps if step.get("id") == "restore")
    assert "restore-keys" not in restore["with"]
    save = next(step for step in steps if step.get("uses", "").startswith("actions/cache/save"))
    assert "refs/heads/master" in save["if"]
    assert save["with"]["key"] == restore["with"]["key"]
    rust = next(step for step in steps if step.get("uses", "").startswith("Swatinem/rust-cache"))
    assert "refs/heads/master" in rust["with"]["save-if"]
    assert any("--reuse-only" in step.get("run", "") for step in steps)
    cold = next(step for step in steps if "--force" in step.get("run", ""))
    assert "rebuild == 'true'" in cold["if"]
    warm = next(step for step in steps if "--no-bundle" in step.get("run", ""))
    assert "release_id == ''" in warm["if"]
    assert "SIGNING" not in str(warm)
    bundles = next(step for step in steps if "tauri-apps/tauri-action" in step.get("uses", ""))
    assert "release_id != ''" in bundles["if"]
    assert "tauri.ci.conf.json" in bundles["with"]["args"]
    assert bundles["with"]["releaseAssetNamePattern"].endswith("[setup][ext]")
    assert "--verify-signatures" in str(jobs["publish"])
    assert "scripts/release_names.py" in str(jobs["publish"])
    config = json.loads((ROOT / "frontend/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))
    assert config["build"]["beforeBuildCommand"] == "npm run build"


def test_release_metadata_is_versioned_and_includes_all_installers(tmp_path):
    version = "1.2.3"
    path = tmp_path / "docs/releases/1.2.3.md"
    path.parent.mkdir(parents=True)
    installers = [url for name, url in release_metadata.release_files(version).items()
                  if name.endswith((".exe", ".dmg"))]
    assert len(installers) == 3
    notes = "# PlotPilot 1.2.3\n\nSummary\n\n" + "\n".join(f"[Download]({url})" for url in installers)
    path.write_text(notes, encoding="utf-8")
    title, summary, body = release_metadata.read_notes(version, tmp_path)
    assert (title, summary) == ("PlotPilot 1.2.3", "Summary")
    assert all(url in body for url in installers)
    path.write_text(notes.replace("/v1.2.3/", "/v1.2.2/"), encoding="utf-8")
    with pytest.raises(SystemExit, match="installer links"):
        release_metadata.read_notes(version, tmp_path)
