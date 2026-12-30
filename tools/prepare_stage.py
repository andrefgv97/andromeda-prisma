#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Install pinned client-side motion dependencies, without npm, build scripts or CDNs at runtime."""

import argparse
import hashlib
import json
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "scripts/startup/bl_app_templates_system/Andromeda_Prisma/stage"
CACHE = ROOT / "build/downloads"
GCS = "https://storage.googleapis.com/mediapipe-models/"
NPM = "https://registry.npmjs.org/"
PACKAGES = {
    "three.tgz": (
        NPM + "three/-/three-0.188.0.tgz",
        "6a831e501974e52888e996ef7f02dd6e4d964e469717f3171249a14049d8b8d9",
    ),
    "mp.tgz": (
        NPM + "@mediapipe/tasks-vision/-/tasks-vision-1.5.0.tgz",
        "a7c5ae711487d0d68b30d8d725d8fd468f89b3573a80d37d22879cab57db1350",
    ),
    "face_landmarker.task": (
        GCS + "face_landmarker/face_landmarker/float16/1/face_landmarker.task",
        "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
    ),
    "pose_landmarker_lite.task": (
        GCS + "pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task",
        "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a",
    ),
    "hand_landmarker.task": (
        GCS + "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
        "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1",
    ),
}
MEMBERS = {
    "three": (
        "LICENSE",
        "build/three.core.js",
        "build/three.module.js",
        "examples/jsm/loaders/GLTFLoader.js",
        "examples/jsm/utils/BufferGeometryUtils.js",
        "examples/jsm/utils/SkeletonUtils.js",
    ),
    "mp": (
        "LICENSE",
        "NOTICE",
        "vision_bundle.mjs",
        "wasm/vision_wasm_module_internal.js",
        "wasm/vision_wasm_module_internal.wasm",
    ),
}


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def package(cache, archive, offline):
    url, expected = PACKAGES[archive]
    path = cache / archive
    if path.is_file() and digest(path.read_bytes()) == expected:
        return path
    if offline:
        raise SystemExit(f"Falta el archivo verificado {archive}.")
    print("Descargando", archive)
    req = urllib.request.Request(url, headers={"User-Agent": "Andromeda-Prisma/0.1"})
    with urllib.request.urlopen(req, timeout=90) as response:
        payload = response.read(64 * 1024 * 1024)
    if digest(payload) != expected:
        raise SystemExit(f"No coincide la huella SHA-256 de {archive}.")
    path.write_bytes(payload)
    return path


def prepare(cache=CACHE, offline=False):
    cache.mkdir(exist_ok=True, parents=True)
    files = {}
    for name in PACKAGES:
        path = package(cache, name, offline)
        if name.endswith(".task"):
            files["models/" + name] = path.read_bytes()
            continue
        pkg = path.stem
        with tarfile.open(path, "r:gz") as archive:
            for rel in MEMBERS[pkg]:
                member = archive.getmember("package/" + rel)
                if not member.isfile():
                    raise SystemExit("Archivo de distribución inesperado.")
                blob = archive.extractfile(member).read()
                if pkg == "three" and rel.startswith("examples/jsm/"):
                    # Keep upstream license and source. Substitute a local ESM path for the npm name.
                    blob = blob.replace(b"from 'three';", b"from '../../../build/three.module.js';")
                files[pkg + "/" + rel] = blob
    hashes = {}
    folder = STAGE / "vendor"
    for key, blob in files.items():
        dest = folder / key
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(blob)
        hashes[key] = digest(blob)
    index = STAGE / "integrity.json"
    if index.exists() and json.loads(index.read_text("utf8")) != hashes:
        raise SystemExit("El contenido descargado no coincide con stage/integrity.json.")
    if not index.exists():
        index.write_text(json.dumps(hashes, indent=2, sort_keys=True) + "\n", "utf8")
    print("Actuación disponible sin conexión.", len(files), "archivos verificados.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, default=CACHE)
    p.add_argument("--offline", action="store_true")
    args = p.parse_args()
    prepare(args.cache, args.offline)
