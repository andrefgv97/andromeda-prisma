#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build local, offline archives. Only explicit product files are included."""

import argparse
import hashlib
import json
import shutil
import stat
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = Path("scripts/startup/bl_app_templates_system/Andromeda_Prisma")
VERSION = "0.1.0"
DIST = ROOT / "dist"
DIR = ROOT / TEMPLATE
SOURCES = (
    "appearance",
    "bake",
    "engine",
    "exchange",
    "geometry",
    "inbox",
    "inspection",
    "interchange",
    "local_model",
    "model_worker",
    "operators",
    "panels",
    "planetarium",
    "protocol",
    "recipes",
    "runtime",
    "schema",
    "transport",
    "__init__",
)
ACT = ("__init__", "avatar", "bpy_ui", "motion", "relay", "retarget", "session")
WEB = (
    "bind.json",
    "channels.json",
    "integrity.json",
    "Lira.glb",
    "manrope.woff2",
    "stage.css",
    "index.html",
    "viewer.mjs",
    "film.mjs",
    "feed.mjs",
    "demo.mjs",
    "icons.mjs",
    "studio.mjs",
    "tracking.mjs",
    "worker.mjs",
)
LEGAL = ("Andromeda-Linux-Apache-2.0.txt", "Manrope-OFL.txt", "Mercury-MIT.txt", "NOTICE.md")


def assets():
    result = {stem + ".py": DIR / (stem + ".py") for stem in SOURCES}
    result.update({"performance/" + name + ".py": DIR / "performance" / (name + ".py") for name in ACT})
    result.update({"stage/" + name: DIR / "stage" / name for name in WEB})
    result.update({"legal/" + name: ROOT / "legal" / name for name in LEGAL})
    result["COPYING"] = ROOT / "LICENSE"
    for name in (
        "art/prisma.png",
        "art/prisma.svg",
        "bridge/prisma.mjs",
        "bridge/borrador.mjs",
        "themes/palettes.json",
        "startup.blend",
    ):
        result[name] = DIR / name
    base = DIR / "stage/vendor"
    for name, expected in json.loads((DIR / "stage/integrity.json").read_text("utf8")).items():
        path = base / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise SystemExit("Falta un recurso verificado. Ejecuta python tools/prepare_stage.py.")
        result["stage/vendor/" + name] = path
    for key, path in result.items():
        if (
            not path.is_file()
            or path.is_symlink()
            or not path.resolve().is_relative_to(ROOT)
            or ".." in Path(key).parts
        ):
            raise SystemExit("Archivo no válido en el paquete " + key)
    return result


def archive(name, files):
    DIST.mkdir(exist_ok=True)
    path = DIST / name
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=7) as out:
        for name, source in sorted(files.items()):
            info = zipfile.ZipInfo(name, (2026, 12, 30, 0, 0, 0))
            info.create_system = 3
            executable = name.endswith((".command", "/prisma.py"))
            info.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
            data = source.read_bytes()
            if name.endswith(".cmd"):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            out.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=7)
    with zipfile.ZipFile(path, "r") as check:
        if check.testzip() is not None or set(check.namelist()) != set(files):
            raise SystemExit("Paquete incompleto.")
    print(path.name, len(files), "files", hashlib.sha256(path.read_bytes()).hexdigest(), flush=True)


def windows(zip_path, portable):
    """Keep every official Blender runtime file unchanged, including all license notices."""
    source = Path(zip_path)
    upstream = (ROOT / "native/VERSION").read_text().split()[0]
    directory = f"blender-{upstream}-windows-x64"
    expected = dict(
        line.split()[::-1] for line in (ROOT / f"native/blender-{upstream}.sha256").read_text().splitlines()
    )
    with source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected[directory + ".zip"]:
            raise SystemExit("La distribución para Windows no coincide con Blender " + upstream + ".")
    DIST.mkdir(exist_ok=True)
    target = DIST / ("Andromeda-Prisma-" + VERSION + "-Windows-x64.zip")
    with (
        zipfile.ZipFile(source) as official,
        zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as bundle,
    ):
        for name, file in sorted(portable.items()):
            if name.endswith(".command"):
                continue
            data = file.read_bytes()
            if name.endswith(".cmd"):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            bundle.writestr(name, data)
        for member in official.infolist():
            if member.is_dir():
                continue
            if not member.filename.startswith(directory + "/") or ".." in member.filename.split("/"):
                raise SystemExit("Ruta inesperada en el archivo de Blender.")
            dest = "Prisma/Runtime/" + member.filename[len(directory) + 1 :]
            with official.open(member) as src, bundle.open(dest, "w") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
    with zipfile.ZipFile(target) as check:
        if check.testzip() or "Prisma/Runtime/blender.exe" not in check.namelist():
            raise SystemExit("Error al verificar la distribución para Windows.")
    with target.open("rb") as bundle:
        print(target.name, hashlib.file_digest(bundle, "sha256").hexdigest(), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packages", nargs="*", default=["template", "extension", "portable"])
    p.add_argument("--windows-runtime", type=Path, help="ZIP oficial de Blender 5.3.1 Windows x64")
    args = p.parse_args()
    if set(args.packages) - {"template", "extension", "portable", "windows"}:
        p.error("Usa template, extension, portable o windows.")
    if "windows" in args.packages and not args.windows_runtime:
        p.error("Indica el archivo ZIP con --windows-runtime.")
    files = assets()
    if "template" in args.packages:
        archive(
            "Prisma-Plantilla-" + VERSION + ".zip", {"Andromeda_Prisma/" + k: v for k, v in files.items()}
        )
    if "extension" in args.packages:
        extension = {k: v for k, v in files.items() if k != "startup.blend"}
        extension["blender_manifest.toml"] = ROOT / "packaging/blender_manifest.toml"
        archive("andromeda_prisma-" + VERSION + ".zip", extension)
    if set(args.packages) & {"portable", "windows"}:
        portable = {"Prisma/" + TEMPLATE.as_posix() + "/" + k: v for k, v in files.items()}
        for name in ("prisma.py", "Prisma.command", "Prisma.cmd", "LICENSE", "README.md"):
            portable["Prisma/" + name] = ROOT / name
        for name in LEGAL:
            portable["Prisma/legal/" + name] = ROOT / "legal" / name
        for path in (ROOT / "docs").rglob("*"):
            if path.is_file() and path.suffix in (".md", ".webp") and not path.is_symlink():
                portable["Prisma/" + path.relative_to(ROOT).as_posix()] = path
        if "portable" in args.packages:
            archive("Prisma-Portable-" + VERSION + ".zip", portable)
        if "windows" in args.packages:
            windows(args.windows_runtime, portable)


if __name__ == "__main__":
    main()
