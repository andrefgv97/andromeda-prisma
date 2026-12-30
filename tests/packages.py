#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Install the packages into fresh profiles and launch the official Blender binary."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
BASE = ["-b", "-noaudio", "--disable-autoexec", "--offline-mode", "--python-exit-code", "17"]
TEMPLATE = DIST / "Prisma-Plantilla-0.1.0.zip"
EXTENSION = DIST / "andromeda_prisma-0.1.0.zip"
PORTABLE = DIST / "Prisma-Portable-0.1.0.zip"


def run(env, *args):
    print("Checking", Path(args[0]).name, str(args[-1])[:48], flush=True)
    result = subprocess.run(
        args,
        env=env,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        timeout=120,
    )
    if result.returncode or "Traceback (most recent call last)" in result.stdout:
        raise RuntimeError(result.stdout[-3500:])
    return result.stdout


def profile(base):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("BLENDER_", "PRISMA_"))}
    env["PRISMA_HOME"] = str(base / "perfil")
    for field in ("CONFIG", "SCRIPTS", "EXTENSIONS", "DATAFILES"):
        dest = base / field
        dest.mkdir(parents=True)
        env["BLENDER_USER_" + field] = str(dest)
    return env


def check(exe, root, portable):
    template = profile(root / "plantilla")
    run(
        template,
        exe,
        *BASE,
        "--factory-startup",
        "--python-expr",
        "import bpy; assert bpy.ops.preferences.app_template_install(filepath="
        + repr(str(TEMPLATE))
        + ",overwrite=False)=={'FINISHED'}",
    )
    result = run(
        template,
        exe,
        *BASE,
        "--app-template",
        "Andromeda_Prisma",
        "--python",
        ROOT / "tests/blender_session.py",
    )
    assert "PRISMA SESSION OK" in result
    extension = profile(root / "extension")
    run(extension, exe, *BASE, "--factory-startup", "--command", "extension", "validate", EXTENSION)
    run(
        extension,
        exe,
        *BASE,
        "--factory-startup",
        "--command",
        "extension",
        "install-file",
        "--repo",
        "user_default",
        "--enable",
        EXTENSION,
    )
    result = run(
        extension,
        exe,
        *BASE,
        "--python-expr",
        "import bpy; assert hasattr(bpy.context.window_manager,'prisma'); "
        "assert len(bpy.context.scene.objects)==3; "
        "assert bpy.ops.prisma.cast(cmd='ACTOR')=={'FINISHED'}; "
        "assert len(bpy.data.scenes)==2; print('EXTENSION OK')",
    )
    assert "EXTENSION OK" in result
    if portable:
        destination = root / "Prisma portable"
        with zipfile.ZipFile(PORTABLE) as archive:
            archive.extractall(destination)
        script = destination / "Prisma/prisma.py"
        result = run(
            profile(destination / "Perfil de prueba"), sys.executable, script, "--blender", exe, "--check"
        )
        assert "Andromeda Prisma OK" in result and "Planetario" in result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blender", default=os.environ.get("BLENDER", "blender"))
    p.add_argument("--skip-portable", action="store_true")
    opts = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="prisma-package-") as temporary:
        check(
            Path(shutil.which(opts.blender) or opts.blender).resolve(),
            Path(temporary),
            not opts.skip_portable,
        )
    print("PRISMA PACKAGES OK")
