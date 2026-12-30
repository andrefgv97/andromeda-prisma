#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the Prisma edition from a pinned Blender source tree. Never modifies a user's checkout."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
VERSION, COMMIT = (HERE / "VERSION").read_text().split()
UPSTREAM = "https://projects.blender.org/blender/blender.git"
PATCH = HERE / "prisma.patch"
TEMPLATE = Path("scripts/startup/bl_app_templates_system/Andromeda_Prisma")


def run(*args, cwd, capture=False, check=True, env=None):
    return subprocess.run(
        args,
        cwd=cwd,
        text=True,
        check=check,
        env=env,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )


def patch_source(repo):
    actual = run("git", "rev-parse", "HEAD", cwd=repo, capture=True).stdout.strip()
    if actual != COMMIT:
        raise SystemExit(f"Se esperaba Blender {VERSION} ({COMMIT}). Se encontró {actual}.")
    if run("git", "apply", "--check", "--reverse", PATCH, cwd=repo, capture=True, check=False).returncode:
        run("git", "apply", "--check", PATCH, cwd=repo)
        run("git", "apply", PATCH, cwd=repo)
    print("Parche nativo verificado.", flush=True)


def prepare(work, deps):
    source = work / "upstream"
    if not source.exists():
        env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1")
        run("git", "clone", "--depth=1", "--branch", "v" + VERSION, UPSTREAM, source, env=env, cwd=work)
    patch_source(source)
    if deps:
        run("git", "lfs", "install", "--local", "--skip-repo", cwd=source)
        run("git", "lfs", "pull", "--exclude=tests/**", cwd=source)
        system = {"Darwin": "macos", "Windows": "windows", "Linux": "linux"}[platform.system()]
        arch = {"AMD64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64", "ARM64": "arm64"}[
            platform.machine()
        ]
        libs = Path("lib") / f"{system}_{arch}"
        run(
            "git",
            "submodule",
            "update",
            "--init",
            "--checkout",
            "--depth=1",
            str(libs),
            cwd=source,
            env=dict(os.environ, GIT_LFS_SKIP_SMUDGE="1"),
        )
        run("git", "lfs", "install", "--local", "--skip-repo", cwd=source / libs)
        run("git", "lfs", "pull", cwd=source / libs)
        run("git", "lfs", "fsck", cwd=source / libs)
    return source


def install_template(folder):
    """Refresh an owned installation only if its previous files remain unchanged."""
    sys.path.insert(0, str(ROOT))
    from tools.package import assets

    target = folder / TEMPLATE
    registry = target / ".prisma-install"
    files = assets()
    old = {}
    if target.exists():
        if not registry.is_file() or registry.is_symlink() or target.is_symlink():
            raise SystemExit(f"Elige un destino nuevo. Ya existe {target}.")
        old = json.loads(registry.read_text("utf8"))
    new = {}
    for name, source in files.items():
        path = target / name
        if path.is_symlink() or not path.resolve().is_relative_to(target.resolve()):
            raise SystemExit("Enlace no admitido en la instalación de Prisma.")
        wanted = hashlib.sha256(source.read_bytes()).hexdigest()
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() not in {wanted, old.get(name)}:
            raise SystemExit("Conserva tus cambios locales antes de volver a instalar " + name)
        new[name] = wanted
    for name, source in files.items():
        path = target / name
        path.parent.mkdir(exist_ok=True, parents=True)
        shutil.copy2(source, path)
    registry.write_text(json.dumps(new, indent=2, sort_keys=True) + "\n", "utf8")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / "build/native")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument(
        "--offline", action="store_true", help="Use the prepared upstream tree and libraries"
    )
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--cmake-arg", action="append", default=[])
    opts = parser.parse_args()
    work = opts.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    if opts.offline and not (work / "upstream/.git").is_dir():
        raise SystemExit("Faltan las fuentes preparadas en --work/upstream.")
    source = prepare(work, not opts.offline)
    if opts.prepare_only:
        return
    if not opts.offline:
        run(sys.executable, ROOT / "tools/prepare_stage.py", cwd=ROOT)
    out = work / "install"
    build = work / "build"
    run(
        "cmake",
        "-S",
        source,
        "-B",
        build,
        "-G",
        "Ninja",
        "-DCMAKE_BUILD_TYPE=Release",
        "-DWITH_INSTALL_PORTABLE=ON",
        "-DWITH_GHOST_WAYLAND_APP_ID=org.andromeda.Prisma",
        "-DCMAKE_INSTALL_PREFIX=" + str(out),
        *opts.cmake_arg,
        cwd=work,
    )
    run("cmake", "--build", build, "--parallel", str(opts.jobs), "--target", "install", cwd=work)
    # Treat our directory as an overlay. The original checkout remains auditable with git diff.
    base = out
    if platform.system() == "Darwin":
        base = out / "Blender.app/Contents/Resources"
    dest = base / ".".join(VERSION.split(".")[:2])
    print(install_template(dest))
    if platform.system() == "Linux":
        launcher = out / "Prisma"
        shutil.copy2(ROOT / "Prisma.command", launcher)
        launcher.chmod(0o755)
    elif platform.system() == "Windows":
        launcher = out / "Prisma.cmd"
        launcher.write_bytes((ROOT / "Prisma.cmd").read_text("utf8").replace("\n", "\r\n").encode("utf8"))
    shutil.copy2(ROOT / TEMPLATE / "art/prisma.svg", out / "prisma.svg")


if __name__ == "__main__":
    main()
