# -*- coding: utf-8 -*-
"""
将 FastAPI 后端打成 PyInstaller onedir，供 Tauri 拉起。

Windows 产物: plotpilot-backend.exe
macOS / Linux 产物: plotpilot-backend（无后缀）

前置：在专用 venv 中安装依赖（Python 3.14 `.venv-nsis`）：
  pip install -r requirements-freeze.txt

用法:
  python scripts/build_backend_pyinstaller.py
  python scripts/build_backend_pyinstaller.py --force

产物:
  out/tauri/plotpilot-backend/<可执行文件名>
"""
from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJ_ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = PROJ_ROOT / "scripts" / "tauri_backend_launcher.py"
REQ_NSIS = PROJ_ROOT / "requirements-nsis.txt"
DIST_ROOT = PROJ_ROOT / "out" / "tauri"
BUNDLE_DIR = DIST_ROOT / "plotpilot-backend"
WORKPATH = PROJ_ROOT / "build" / "pyinstaller-backend"
STAMP_PATH = BUNDLE_DIR / ".freeze_stamp"
EXE_NAME = "plotpilot-backend"


def frozen_binary_filename() -> str:
    """PyInstaller onedir 内主程序名：Windows 为 .exe，类 Unix 无后缀。"""
    return f"{EXE_NAME}.exe" if os.name == "nt" else EXE_NAME


EXE_PATH = BUNDLE_DIR / frozen_binary_filename()

# Single source for PyInstaller collection and cache invalidation.
PACKAGES = ("interfaces", "application", "domain", "infrastructure")
RESOURCES = (
    "official-plugins",
    "infrastructure/ai/prompts",
    "infrastructure/ai/prompt_packages",
    "shared/taxonomy",
    "shared/play",
    "infrastructure/persistence/database/migrations",
    "infrastructure/persistence/database/schema.sql",
)
EXTRA_INPUTS = (
    "load_env.py", "scripts/start_daemon.py", "scripts/tauri_backend_launcher.py",
    "scripts/build_backend_pyinstaller.py", "requirements-nsis.txt", "requirements-freeze.txt",
)

# 与运行时强相关的第三方包，交给 PyInstaller 整包收集子模块
COLLECT_ALL = [
    "uvicorn", "fastapi", "starlette", "pydantic", "httpx", "socksio", "anyio",
    "openai", "anthropic", "dotenv", "jinja2", "json_repair", "volcengine",
    "watchfiles", "websockets", "httptools", "h11", "email_validator",
    "sniffio", "pydantic_core", "keyring",
]

# 本地向量 / ML 生态属于可选扩展，不能被桌面安装包默认打入。
# 这些包通常来自开发机环境中的 requirements-local.txt 或实验依赖；
# 运行时会按懒加载逻辑降级禁用本地向量能力。
EXCLUDE_MODULES = [
    "chromadb",
    "faiss",
    "faiss_cpu",
    "llvmlite",
    "numba",
    "numpy",
    "onnx",
    "onnxruntime",
    "pandas",
    "qdrant_client",
    "scipy",
    "sentence_transformers",
    "sklearn",
    "sympy",
    "tokenizers",
    "torch",
    "torchaudio",
    "torchvision",
    "transformers",
]

EXCLUDED_BUNDLE_TOP_LEVELS = {
    "chromadb",
    "faiss",
    "faiss_cpu.libs",
    "numpy",
    "numpy.libs",
    "onnx",
    "onnxruntime",
    "pandas",
    "qdrant_client",
    "scipy",
    "scipy.libs",
    "sentence_transformers",
    "sklearn",
    "tokenizers",
    "torch",
    "torchaudio",
    "torchvision",
    "transformers",
}

def _fingerprint(root: Path = PROJ_ROOT) -> str:
    """Inputs to the native freeze only. VERSION is refreshed before every bundle."""
    files = {root / path for path in EXTRA_INPUTS}
    for package in PACKAGES:
        files.update((root / package).rglob("*.py"))
    for resource in RESOURCES:
        path = root / resource
        if path.is_file():
            files.add(path)
        elif path.is_dir():
            files.update(p for p in path.rglob("*") if p.is_file() and "__pycache__" not in p.parts)

    build_env = (sys.implementation.name, sys.version, sys.platform, platform.machine())
    digest = hashlib.sha256(repr(build_env).encode())
    for path in sorted(files):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _bundle_digest(bundle: Path) -> str:
    """Check the complete tree, including dynamic libraries and macOS symlinks."""
    digest = hashlib.sha256()
    for path in sorted(bundle.rglob("*")):
        rel = path.relative_to(bundle).as_posix()
        if rel in (".gitkeep", ".freeze_stamp", "_internal/VERSION"):
            continue
        if path.is_symlink():
            value = b"L" + os.fsencode(os.readlink(path))
        elif path.is_file():
            with path.open("rb") as stream:
                value = b"F" + hashlib.file_digest(stream, "sha256").digest()
        else:
            continue
        digest.update(rel.encode() + b"\0" + value + b"\0")
    return digest.hexdigest()


def _cache_matches(fingerprint: str) -> bool:
    try:
        if not EXE_PATH.is_file() or not (BUNDLE_DIR / "_internal").is_dir():
            return False
        stamp = STAMP_PATH.read_text(encoding="utf-8").splitlines()
        return len(stamp) == 2 and stamp[0] == fingerprint and stamp[1] == _bundle_digest(BUNDLE_DIR)
    except (OSError, UnicodeError):
        return False


def _run_pyinstaller() -> None:
    if not LAUNCHER.is_file():
        raise FileNotFoundError(LAUNCHER)
    if not REQ_NSIS.is_file():
        raise FileNotFoundError(REQ_NSIS)

    DIST_ROOT.mkdir(parents=True, exist_ok=True)
    WORKPATH.mkdir(parents=True, exist_ok=True)

    tmp_parent = Path(tempfile.mkdtemp(prefix="pyi_", dir=str(DIST_ROOT)))

    cmd: list[str] = [
        sys.executable, "-m", "PyInstaller",
        "--name", EXE_NAME,
        "--onedir",
        # 无独立控制台：避免用户关掉黑窗时误杀后端；排错用 %APPDATA%\...\data\logs\plotpilot.log
        "--noconsole",
        "--noconfirm",
        "--clean",
        "--distpath", str(tmp_parent),
        "--workpath", str(WORKPATH),
        "--paths", str(PROJ_ROOT),
    ]

    for pkg in COLLECT_ALL:
        cmd.extend(["--collect-all", pkg])

    for pkg in PACKAGES:
        cmd.extend(["--collect-submodules", pkg])

    for mod in EXCLUDE_MODULES:
        cmd.extend(["--exclude-module", mod])

    for mod in (
        "load_env",
        "scripts.start_daemon",
        "multipart",
        "uvicorn.loops",
        "uvicorn.loops.auto",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets.auto",
    ):
        cmd.extend(["--hidden-import", mod])

    for resource in RESOURCES:
        source = PROJ_ROOT / resource
        if not source.exists():
            raise FileNotFoundError(source)
        target = source if source.is_dir() else source.parent
        cmd.extend(["--add-data", f"{source}{os.pathsep}{target.relative_to(PROJ_ROOT).as_posix()}"])

    cmd.append(str(LAUNCHER))

    print("[pyinstaller] " + " ".join(cmd[:12]), "...", sep="")
    try:
        proc = subprocess.run(cmd, cwd=str(PROJ_ROOT))
        if proc.returncode != 0:
            raise SystemExit(proc.returncode)

        built_tree = tmp_parent / EXE_NAME
        built_exe = built_tree / frozen_binary_filename()
        if not built_exe.is_file():
            raise RuntimeError(f"PyInstaller 未生成 {built_exe}")

        if BUNDLE_DIR.exists():
            shutil.rmtree(BUNDLE_DIR)
        shutil.move(str(built_tree), str(BUNDLE_DIR))
    finally:
        shutil.rmtree(tmp_parent, ignore_errors=True)

    stray_spec = PROJ_ROOT / f"{EXE_NAME}.spec"
    if stray_spec.is_file():
        stray_spec.unlink(missing_ok=True)

    if not EXE_PATH.is_file():
        raise RuntimeError(f"未生成 {EXE_PATH}")


def _assert_optional_vector_modules_excluded() -> None:
    """防止开发机里的本地向量依赖被误打进桌面安装包。"""
    internal = BUNDLE_DIR / "_internal"
    if not internal.is_dir():
        return
    leaked = []
    for child in internal.iterdir():
        name = child.name
        if name in EXCLUDED_BUNDLE_TOP_LEVELS:
            leaked.append(name)
            continue
        if any(
            name.startswith(f"{prefix}-")
            for prefix in (
                "chromadb",
                "faiss_cpu",
                "numpy",
                "onnxruntime",
                "pandas",
                "qdrant_client",
                "scipy",
                "sentence_transformers",
                "sklearn",
                "tokenizers",
                "torch",
                "transformers",
            )
        ):
            leaked.append(name)
    if leaked:
        raise RuntimeError(
            "PyInstaller 产物混入可选本地向量/ML 依赖，请使用干净环境或补充 exclude: "
            + ", ".join(sorted(leaked))
        )


def _restore_gitkeep() -> None:
    """PyInstaller COLLECT 会删掉整目录，重建占位以便 git / 空克隆场景一致。"""
    keep = BUNDLE_DIR / ".gitkeep"
    if not keep.exists():
        keep.write_text(
            "# 占位：使 Tauri 资源 glob 在首次克隆后仍能通过校验。\n"
            "# 发布前请运行: python scripts/build_backend_pyinstaller.py\n",
            encoding="utf-8",
        )


def _check_bundle() -> None:
    _assert_optional_vector_modules_excluded()
    version = (PROJ_ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not version:
        raise ValueError("VERSION is empty")
    target = BUNDLE_DIR / "_internal" / "VERSION"
    if target.is_symlink():
        raise ValueError("Unexpected version file symlink")
    target.write_text(version + "\n", encoding="utf-8", newline="\n")
    with tempfile.TemporaryDirectory(prefix="plotpilot-provider-check-") as temp:
        subprocess.run(
            [str(EXE_PATH), "--check-providers", version],
            cwd=temp,
            env={**os.environ, "PLOTPILOT_PROD_DATA_DIR": temp},
            check=True,
            timeout=90,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="PyInstaller 冻结 FastAPI 后端")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--force", action="store_true", help="忽略缓存，强制重打")
    mode.add_argument("--fingerprint", action="store_true", help="仅输出冻结输入的指纹")
    mode.add_argument("--reuse-only", action="store_true", help="仅校验并复用现有后端，失败时退出")
    args = parser.parse_args()
    fingerprint = _fingerprint()
    if args.fingerprint:
        print(fingerprint)
        return
    if not args.force and _cache_matches(fingerprint):
        try:
            _check_bundle()
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            print(f"[freeze] 缓存校验失败: {exc}", file=sys.stderr)
        else:
            print(f"[freeze] 已验证并复用 {EXE_PATH}")
            return
    if args.reuse_only:
        raise SystemExit("没有匹配且可用的后端缓存")

    _run_pyinstaller()
    _restore_gitkeep()
    _check_bundle()
    STAMP_PATH.write_text(f"{fingerprint}\n{_bundle_digest(BUNDLE_DIR)}\n", encoding="utf-8")
    print(f"[freeze] 完成: {EXE_PATH}")


if __name__ == "__main__":
    main()
