# -*- coding: utf-8 -*-
"""
Tauri / NSIS 安装包构建入口。

产物与目录（详情见 docs/BUILD_INSTALLER.md）:
  - Windows 安装包: frontend/src-tauri/target/release/bundle/nsis/*.exe
  - macOS: frontend/src-tauri/target/release/bundle/dmg/*.dmg（需在 tauri.conf 中启用 dmg）
  - PyInstaller 冻结后端: out/tauri/plotpilot-backend/（Windows 为 .exe，macOS/Linux 无后缀）

用法:
  python scripts/build_installer.py
  python scripts/build_installer.py --clean   # 清理 dist / Tauri target / PyInstaller 工作目录等（不删 node_modules，避免 Windows 文件锁）
  python scripts/build_installer.py --dev
  python scripts/build_installer.py --skip-frozen-backend
  python scripts/build_installer.py --version 4.7.2        # 同步全部运行时版本号
  python scripts/build_installer.py -V 2.0.0-beta --clean  # 短参数形式
"""
from __future__ import annotations

import os
import sys
import subprocess
import shutil
import argparse
from pathlib import Path

# ══════════════════════════════════════════════
# 路径配置
# ══════════════════════════════════════════════
PROJ_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = PROJ_ROOT / "frontend"
TAURI_DIR = FRONTEND_DIR / "src-tauri"
FROZEN_BUNDLE_DIR = PROJ_ROOT / "out" / "tauri" / "plotpilot-backend"


def frozen_backend_exe_path() -> Path:
    """与 build_backend_pyinstaller 一致：Windows 为 .exe，类 Unix 无后缀。"""
    name = "plotpilot-backend.exe" if os.name == "nt" else "plotpilot-backend"
    return FROZEN_BUNDLE_DIR / name


def _frozen_bundle_unpacked_size() -> int:
    if not FROZEN_BUNDLE_DIR.is_dir():
        return 0
    total = 0
    for f in FROZEN_BUNDLE_DIR.rglob("*"):
        if f.is_file():
            total += f.stat().st_size
    return total


def _warn_if_bundle_exceeds_nsis_limits() -> None:
    """NSIS 编译超大安装包时常见 mmap / #12345 失败，多与总资源超过约 2GiB 有关。"""
    size = _frozen_bundle_unpacked_size()
    limit = 1800 * 1024 * 1024
    if size <= limit:
        return
    gib = size / (1024**3)
    print_warning(
        f"冻结后端目录约 {gib:.2f} GiB，NSIS 可能无法完成打包（mmap 错误）。"
        "请使用仅安装 requirements-freeze.txt 的干净 Python/venv 再运行本脚本，"
        "避免把本机 torch 等重型包装进 PyInstaller。"
    )


PYINSTALLER_WORK = PROJ_ROOT / "build" / "pyinstaller-backend"
BUILD_BACKEND_SCRIPT = PROJ_ROOT / "scripts" / "build_backend_pyinstaller.py"


def remove_pycaches(package_roots: list[Path]) -> None:
    """发布前删除源码树中的 __pycache__，减小安装包体积。"""
    for root in package_roots:
        if not root.is_dir():
            continue
        for p in root.rglob("__pycache__"):
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)

# ══════════════════════════════════════════════
# 颜色输出
# ══════════════════════════════════════════════
class Colors:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'


def print_header(text):
    print(f"\n{Colors.HEADER}{Colors.BOLD}{'='*60}{Colors.ENDC}")
    print(f"{Colors.HEADER}{Colors.BOLD}  {text}{Colors.ENDC}")
    print(f"{Colors.HEADER}{Colors.BOLD}{'='*60}{Colors.ENDC}\n")


def print_step(step_num, text):
    print(f"{Colors.CYAN}[{step_num}/6]{Colors.ENDC} {Colors.BOLD}{text}{Colors.ENDC}")


def print_success(text):
    print(f"{Colors.GREEN}✓ {text}{Colors.ENDC}")


def print_warning(text):
    print(f"{Colors.YELLOW}⚠ {text}{Colors.ENDC}")


def print_error(text):
    print(f"{Colors.RED}✗ {text}{Colors.ENDC}")


def print_info(text):
    print(f"{Colors.BLUE}ℹ {text}{Colors.ENDC}")

# ══════════════════════════════════════════════
# 步骤 1: 检查环境
# ══════════════════════════════════════════════
def check_environment() -> bool:
    """Tauri 的原生 CLI 随 npm 依赖安装，无需再从源码编译。"""
    print_step(1, "检查构建环境")
    for name in ("node", "npm", "rustc", "cargo"):
        binary = shutil.which(name)
        if not binary:
            print_error(f"缺少 {name}，请检查 PATH")
            return False
        result = subprocess.run([binary, "--version"], capture_output=True, text=True)
        if result.returncode:
            print_error(f"未能运行 {name}")
            return False
        print_success(f"{name}: {result.stdout.strip()}")
    return True

# ══════════════════════════════════════════════
# 步骤 2: 安装前端依赖
# ══════════════════════════════════════════════
def install_frontend_deps():
    """安装前端依赖"""
    print_step(2, "安装前端依赖")

    modules = FRONTEND_DIR / "node_modules"
    if modules.exists():
        if not (modules / "@tauri-apps/cli/tauri.js").is_file():
            print_error("缺少项目 Tauri CLI，请在 frontend 目录用 npm ci 恢复依赖")
            return False
        print_info("复用现有前端依赖")
        return True

    result = subprocess.run(
        [shutil.which("npm") or "npm", "ci", "--prefer-offline", "--no-fund", "--no-audit"],
        capture_output=True,
        text=True,
        cwd=FRONTEND_DIR,
    )
    if result.returncode == 0:
        print_success("前端依赖安装完成")
        return True
    else:
        print_error("前端依赖安装失败")
        print(result.stderr)
        return False

# ══════════════════════════════════════════════
# 步骤 3: 构建前端
# ══════════════════════════════════════════════
def build_frontend() -> str | None:
    """只编译一次。Tauri 打包时核对 dist 内容。"""
    print_step(3, "构建前端生产版本")
    result = subprocess.run([shutil.which("npm") or "npm", "run", "build"], cwd=FRONTEND_DIR)
    if result.returncode:
        print_error("前端构建失败")
        return None
    digest = subprocess.run(
        ["node", "scripts/verify-prebuilt.mjs", "--digest"],
        cwd=FRONTEND_DIR, stdout=subprocess.PIPE, text=True,
    )
    if digest.returncode:
        print_error("前端产物校验失败")
        return None
    return digest.stdout.strip()

# ══════════════════════════════════════════════
# 步骤 4: PyInstaller 冻结后端
# ══════════════════════════════════════════════
def build_frozen_backend(skip: bool) -> bool:
    """生成 Tauri 随包分发的冻结后端，详见 scripts/build_backend_pyinstaller.py。"""
    print_step(4, "PyInstaller 冻结后端")

    command = [sys.executable, str(BUILD_BACKEND_SCRIPT)]
    if skip:
        command.append("--reuse-only")
    result = subprocess.run(command, cwd=PROJ_ROOT)
    if result.returncode != 0:
        if skip:
            print_error("无法复用冻结后端，请去掉 --skip-frozen-backend 重新构建")
        else:
            print_error("冻结后端构建失败，请检查专用环境是否安装了 requirements-freeze.txt")
        return False

    exe_path = frozen_backend_exe_path()
    if not exe_path.is_file():
        print_error(f"未生成 {exe_path}")
        return False

    print_success(f"冻结后端已就绪: {exe_path}")
    _warn_if_bundle_exceeds_nsis_limits()
    return True

# ══════════════════════════════════════════════
# 步骤 5: 构建 Tauri 应用
# ══════════════════════════════════════════════
def build_tauri(frontend_digest: str) -> bool:
    """与 CI 使用相同的 Tauri 前端校验和项目依赖。"""
    print_step(5, "构建 Tauri 应用")
    result = subprocess.run(
        [shutil.which("npm") or "npm", "run", "tauri", "--", "build",
         "--config", "src-tauri/tauri.ci.conf.json", "--", "--locked"],
        cwd=FRONTEND_DIR,
        env={**os.environ, "PLOTPILOT_DIST_SHA256": frontend_digest},
    )
    if result.returncode == 0:
        print_success("Tauri 应用构建完成")
        return True
    else:
        print_error("Tauri 应用构建失败")
        return False

# ══════════════════════════════════════════════
# 步骤 6: 验证输出
# ══════════════════════════════════════════════
def verify_output():
    """验证构建输出"""
    print_step(6, "验证构建输出")

    bundle_dir = TAURI_DIR / "target" / "release" / "bundle"
    # 查找安装包
    nsis_dir = bundle_dir / "nsis"
    msi_dir = bundle_dir / "msi"
    dmg_dir = bundle_dir / "dmg"
    installer_found = False

    if nsis_dir.exists():
        installers = list(nsis_dir.glob("*.exe"))
        if installers:
            installer = max(installers, key=lambda p: p.stat().st_mtime)
            size_mb = installer.stat().st_size / (1024 * 1024)
            print_success(f"NSIS 安装包: {installer.name}")
            print_info(f"路径: {installer}")
            print_info(f"大小: {size_mb:.1f} MB")
            installer_found = True

    if msi_dir.exists():
        installers = list(msi_dir.glob("*.msi"))
        if installers:
            installer = max(installers, key=lambda p: p.stat().st_mtime)
            size_mb = installer.stat().st_size / (1024 * 1024)
            print_success(f"MSI 安装包: {installer.name}")
            print_info(f"路径: {installer}")
            print_info(f"大小: {size_mb:.1f} MB")
            installer_found = True

    if dmg_dir.exists():
        installers = list(dmg_dir.glob("*.dmg"))
        if installers:
            installer = max(installers, key=lambda p: p.stat().st_mtime)
            size_mb = installer.stat().st_size / (1024 * 1024)
            print_success(f"DMG: {installer.name}")
            print_info(f"路径: {installer}")
            print_info(f"大小: {size_mb:.1f} MB")
            installer_found = True

    if not installer_found:
        print_error("未找到安装包（NSIS / MSI / DMG）")
        return False

    return True

# ══════════════════════════════════════════════
# 清理
# ══════════════════════════════════════════════
def set_release_version(version: str) -> None:
    """更新唯一 VERSION 源，再由同步脚本更新所有运行时清单。"""
    version_file = PROJ_ROOT / "VERSION"
    sync_script = PROJ_ROOT / "scripts" / "sync_release_version.py"
    version_file.write_text(f"{version.strip()}\n", encoding="utf-8", newline="\n")
    result = subprocess.run([sys.executable, str(sync_script)], cwd=PROJ_ROOT)
    if result.returncode != 0:
        print_error("版本号同步失败")
        sys.exit(result.returncode)
    print_success(f"发布版本已同步为 {version}")


def clean_build():
    """清理构建产物"""
    remove_pycaches([PROJ_ROOT / package for package in ("interfaces", "application", "domain", "infrastructure")])
    print_header("清理构建产物")

    # 不删除 node_modules：Windows 上原生 .node 常被编辑器/防病毒占用，rmtree 易失败；
    # 全量重建依赖 dist / target / PyInstaller 工作目录与冻结后端即可。
    dirs_to_clean = [
        FRONTEND_DIR / "dist",
        TAURI_DIR / "target",
        PYINSTALLER_WORK,
    ]

    for d in dirs_to_clean:
        if d.exists():
            shutil.rmtree(d)
            print_success(f"删除: {d}")

    if FROZEN_BUNDLE_DIR.exists():
        for child in FROZEN_BUNDLE_DIR.iterdir():
            if child.name == ".gitkeep":
                continue
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
        print_success(f"已清空（保留 .gitkeep）: {FROZEN_BUNDLE_DIR}")

    print_success("清理完成")

# ══════════════════════════════════════════════
# 主函数
# ══════════════════════════════════════════════
def main():
    parser = argparse.ArgumentParser(description="PlotPilot 安装包构建脚本")
    parser.add_argument("--clean", action="store_true", help="清理后构建")
    parser.add_argument("--dev", action="store_true", help="开发模式（不构建安装包）")
    parser.add_argument("--skip-checks", action="store_true", help="跳过环境检查")
    parser.add_argument("--skip-frozen-backend",
        action="store_true",
        help="不重建 PyInstaller 后端（需已存在当前平台下的冻结可执行文件）",
    )
    parser.add_argument("--version", "-V",
        metavar="X.Y.Z",
        help="指定应用版本号，会同步 VERSION 及所有运行时清单",
    )
    args = parser.parse_args()

    if args.clean:
        clean_build()

    # 若指定了版本号，在构建前同步所有运行时清单。
    if args.version:
        set_release_version(args.version)

    print_header("PlotPilot 安装包构建")
    print_info("冻结后端: out/tauri/plotpilot-backend/（见 docs/BUILD_INSTALLER.md）")
    print()

    # 步骤 1: 环境检查
    if not args.skip_checks:
        if not check_environment():
            sys.exit(1)
    else:
        print_step(1, "跳过环境检查")

    # 步骤 2: 安装前端依赖
    if not install_frontend_deps():
        sys.exit(1)

    # 步骤 3: 构建前端
    frontend_digest = build_frontend()
    if not frontend_digest:
        sys.exit(1)

    # 步骤 4: PyInstaller 冻结后端
    if not build_frozen_backend(skip=args.skip_frozen_backend):
        sys.exit(1)

    if args.dev:
        print_header("开发模式构建完成")
        print_info("前端构建产物: frontend/dist/")
        print_info("使用 'npm run tauri dev' 启动开发服务器")
        return

    # 步骤 5: 构建 Tauri 应用
    if not build_tauri(frontend_digest):
        sys.exit(1)

    # 步骤 6: 验证输出
    if not verify_output():
        sys.exit(1)

    # 完成
    print_header("构建成功")
    print_info("安装包目录:")
    print(f"  {TAURI_DIR / 'target' / 'release' / 'bundle'}")


if __name__ == "__main__":
    main()
