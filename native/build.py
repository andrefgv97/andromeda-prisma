#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the Prisma edition from a pinned Blender source tree. Never modifies a user's checkout."""

import argparse
import os
import platform
import shutil
import subprocess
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
    target = folder / TEMPLATE
    if target.exists():
        raise SystemExit(f"Ya existe {target}. Elige una nueva carpeta de salida.")
    shutil.copytree(
        ROOT / TEMPLATE, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.blend1")
    )
    shutil.copy2(ROOT / "LICENSE", target / "COPYING")
    shutil.copytree(ROOT / "legal", target / "legal")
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


if __name__ == "__main__":
    main()
