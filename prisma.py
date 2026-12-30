#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Launch Andromeda Prisma with its own profile on the matching Blender runtime."""

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = "Andromeda_Prisma"
BLENDER_VERSION = "5.3.1"
TEMPLATE = Path("scripts/startup/bl_app_templates_system") / APP


def binary(explicit):
    if explicit:
        options = [explicit]
    else:
        options = [
            ROOT / "blender",
            ROOT / "blender.exe",
            ROOT / "Runtime/blender.exe",
            ROOT / "build/native/install/blender",
            ROOT / "build/native/install/blender.exe",
            ROOT / "build/native/install/Blender.app/Contents/MacOS/Blender",
            Path("/Applications/Blender.app/Contents/MacOS/Blender"),
            Path(os.environ.get("PROGRAMFILES", "C:/Program Files"))
            / "Blender Foundation/Blender 5.3/blender.exe",
            shutil.which("blender"),
        ]
    wrong = []
    for choice in options:
        if not choice:
            continue
        exe = Path(choice).expanduser().resolve()
        if not exe.is_file():
            continue
        info = subprocess.run(
            [exe, "--version"], capture_output=True, text=True, errors="replace", check=False, timeout=20
        )
        tag = info.stdout.splitlines()[:1]
        match = tag and re.match(r"^Blender 5\.3\.(\d+)\b", tag[0])
        if match and int(match[1]) >= 1:
            return exe
        if tag:
            wrong.append(tag[0])
    msg = "Se necesita Blender 5.3.1. Indica el ejecutable mediante --blender."
    if wrong:
        msg += " Se encontró " + " / ".join(wrong)
    raise SystemExit(msg)


def environment():
    env = os.environ.copy()
    base = Path(env.get("PRISMA_HOME") or Path.home() / ".andromeda-prisma").expanduser().resolve()
    profile = base / "perfil" / "5.3"
    base.mkdir(exist_ok=True, parents=True, mode=0o700)
    for item in ("config", "scripts", "extensions", "datafiles"):
        path = profile / item
        path.mkdir(exist_ok=True, parents=True, mode=0o700)
        env["BLENDER_USER_" + item.upper()] = str(path)
    env["PRISMA_PROFILE"] = "1"
    env["PRISMA_HOME"] = str(base)
    if (ROOT / TEMPLATE).is_dir():
        env["BLENDER_SYSTEM_SCRIPTS"] = str(ROOT / "scripts")
    return env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default=os.environ.get("BLENDER"))
    parser.add_argument("--check", action="store_true", help="Check the template without opening a window")
    parser.add_argument("--lang", choices=("es", "en"))
    parser.add_argument("file", nargs="?", type=Path)
    opts = parser.parse_args()
    exe = binary(opts.blender)
    env = environment()
    if opts.lang:
        env["PRISMA_LANG"] = opts.lang
    args = [str(exe), "--disable-autoexec", "--app-template", APP]
    if opts.check:
        args[1:1] = ["--background", "-noaudio"]
        test = (
            "import bpy; assert hasattr(bpy.context.window_manager,'prisma'); "
            "assert bpy.context.preferences.app_template=='Andromeda_Prisma'; "
            "print('Andromeda Prisma OK', bpy.app.version_string, bpy.context.scene.name)"
        )
        args.extend(["--python-exit-code", "17", "--python-expr", test])
    elif opts.file is not None:
        if not opts.file.is_file() or opts.file.suffix.lower() != ".blend":
            parser.error("Elige un archivo .blend.")
        args.append(str(opts.file.resolve()))
    if platform.system() == "Windows":
        return subprocess.run(args, env=env, check=False).returncode
    os.execve(exe, args, env)


if __name__ == "__main__":
    sys.exit(main())
