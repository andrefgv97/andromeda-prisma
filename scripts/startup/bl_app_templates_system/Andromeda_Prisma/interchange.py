# SPDX-License-Identifier: GPL-3.0-or-later
"""The local Prisma ↔ Engine contract. No editor, network or subprocess required."""

import hashlib
import json
import math
import os
import re
import struct
import tempfile
import unicodedata
from pathlib import Path

SCHEMA = "andromeda.prisma/1"
MAX_BYTES = 512 * 1024 * 1024
MAX_JSON = 32 * 1024 * 1024
RESERVED = {"aux", "nul", "con", "prn"} | {f"{name}{i}" for name in ("com", "lpt") for i in range(1, 10)}


class ExchangeError(ValueError):
    pass


def ensure(value, text="Archivo GLB no válido."):
    if not value:
        raise ExchangeError(text)


def slug(label):
    ascii_ = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode().lower()
    value = re.sub("[^a-z0-9_-]+", "-", ascii_).strip("_-")[:60].rstrip("-_")
    ensure(value, "Elige un nombre con letras o números.")
    return "modelo-" + value if value in RESERVED else value


def project(path):
    p = Path(path).expanduser()
    if p.is_dir():
        p = p / "project.godot"
    ensure(
        p.name == "project.godot" and p.is_file() and not p.is_symlink(),
        "Elige el archivo project.godot del proyecto de destino.",
    )
    with p.open("rb") as stream:
        ensure(b"config_version" in stream.read(65536), "Proyecto de Engine no reconocido.")
    return p.resolve().parent


def folder(root):
    dest = root / "prisma"
    ensure(
        not dest.is_symlink() and dest.resolve().parent == root,
        "La carpeta de intercambio debe estar dentro del proyecto.",
    )
    return dest


def unique(pairs):
    obj = dict(pairs)
    ensure(len(obj) == len(pairs), "Claves duplicadas en el GLB.")
    return obj


def validate_geometry(doc):
    # Validate indices and spans before constructing array views or handing data to Blender.
    sizes = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
    widths = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
    views = doc.get("bufferViews", [])
    accessors = doc.get("accessors", [])

    def index(i, elements):
        ensure(type(i) is int and 0 <= i < len(elements))
        return elements[i]

    def span(data, count, width):
        view = index(data["bufferView"], views)
        start = data.get("byteOffset", 0)
        stride = view.get("byteStride", width)
        ensure(type(start) is int and type(stride) is int and start >= 0 and width <= stride <= 252)
        ensure(start + (count - 1) * stride + width <= view["byteLength"])

    for a in accessors:
        count = a["count"]
        ensure(type(count) is int and 0 < count <= 32_000_000)
        width = widths[a["type"]] * sizes[a["componentType"]]
        ensure(count * width <= MAX_BYTES)
        if "bufferView" in a:
            span(a, count, width)
        if "sparse" in a:
            s = a["sparse"]
            ensure(type(s["count"]) is int and 0 < s["count"] <= count)
            kind = s["indices"]["componentType"]
            ensure(kind in (5121, 5123, 5125))
            span(s["indices"], s["count"], sizes[kind])
            span(s["values"], s["count"], width)
    for image in doc.get("images", []):
        index(image["bufferView"], views)
    for mesh in doc["meshes"]:
        ensure(isinstance(mesh["primitives"], list) and mesh["primitives"])
        for primitive in mesh["primitives"]:
            attrs = primitive["attributes"]
            ensure(index(attrs["POSITION"], accessors)["type"] == "VEC3")
            for i in attrs.values():
                index(i, accessors)
            for target in primitive.get("targets", []):
                for i in target.values():
                    index(i, accessors)
            if "indices" in primitive:
                ensure(index(primitive["indices"], accessors)["type"] == "SCALAR")

    # glTF nodes form disjoint trees. This also bounds depth for recursive importers.
    nodes = doc["nodes"]
    children = set()
    for node in nodes:
        if "mesh" in node:
            index(node["mesh"], doc["meshes"])
        for child in node.get("children", []):
            index(child, nodes)
            ensure(child not in children)
            children.add(child)
    todo = [(i, 1) for i in range(len(nodes)) if i not in children]
    count = 0
    while todo:
        i, depth = todo.pop()
        ensure(depth <= 256, "La jerarquía GLB supera 256 niveles.")
        count += 1
        todo.extend((child, depth + 1) for child in nodes[i].get("children", []))
    ensure(count == len(nodes))
    for scene in doc.get("scenes", []):
        for i in scene.get("nodes", []):
            index(i, nodes)


def inspect_glb(blob):
    """Accept an embedded GLB 2 only. Reject network, relative, data and absolute URIs."""
    ensure(28 <= len(blob) <= MAX_BYTES, "El GLB debe ocupar como máximo 512 MiB.")
    magic, version, length, n, tag = struct.unpack_from("<4sIII4s", blob)
    ensure(magic == b"glTF" and version == 2 and length == len(blob) and tag == b"JSON")
    ensure(4 <= n <= MAX_JSON and n % 4 == 0 and 28 + n <= length)
    try:
        doc = json.loads(blob[20 : 20 + n].decode("utf8"), object_pairs_hook=unique)
        ensure(isinstance(doc, dict) and doc.get("asset", {}).get("version") == "2.0")
        size, tag = struct.unpack_from("<I4s", blob, 20 + n)
        ensure(tag == b"BIN\0" and size % 4 == 0 and size == length - (n + 28))
        for key in (
            "buffers",
            "accessors",
            "bufferViews",
            "nodes",
            "meshes",
            "images",
            "skins",
            "animations",
            "scenes",
            "materials",
        ):
            parts = doc.get(key, [])
            ensure(isinstance(parts, list) and all(isinstance(x, dict) for x in parts))
        ensure(len(doc["buffers"]) == 1)
        actual = doc["buffers"][0]["byteLength"]
        ensure(type(actual) is int and size - 3 <= actual <= size)
        ensure(0 < len(doc["nodes"]) <= 50000)
        ensure(
            doc.get("meshes") and len(doc["meshes"]) <= 16384,
            "Incluye al menos una malla en la transferencia.",
        )
        for v in doc.get("bufferViews", []):
            offset = v.get("byteOffset", 0)
            length = v["byteLength"]
            ensure(
                v.get("buffer") == 0
                and type(offset) is int
                and type(length) is int
                and 0 <= offset < offset + length <= actual
            )
        pending = [doc]
        while pending:
            current = pending.pop()
            if isinstance(current, dict):
                ensure(
                    not any(k.lower() == "uri" for k in current),
                    "Se requiere GLB autónomo sin referencias externas.",
                )
                pending.extend(current.values())
            elif isinstance(current, list):
                pending.extend(current)
            elif isinstance(current, float):
                ensure(math.isfinite(current))
        validate_geometry(doc)
    except (
        KeyError,
        AttributeError,
        TypeError,
        IndexError,
        UnicodeError,
        ValueError,
        RecursionError,
    ) as exc:
        if isinstance(exc, ExchangeError):
            raise
        raise ExchangeError("Estructura glTF no válida.") from exc
    return doc, memoryview(blob)[28 + n : 28 + n + actual]


def encode_glb(doc, binary):
    doc["buffers"][0]["byteLength"] = len(binary)
    text = json.dumps(doc, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf8")
    text += b" " * (-len(text) % 4)
    pad = b"\0" * (-len(binary) % 4)
    return b"".join(
        (
            struct.pack(
                "<4sIII4s", b"glTF", 2, 28 + len(text) + len(binary) + len(pad), len(text), b"JSON"
            ),
            text,
            struct.pack("<I4s", len(binary) + len(pad), b"BIN\0"),
            binary,
            pad,
        )
    )


def engine_uv(blob):
    """Godot calculates tangent frames even on untextured blend shapes.

    Only the exported file gets a neutral oblique projection on primitives without UVs.
    Keep indexed topology, UV seams, existing texture coordinates and morphs intact.
    """
    import numpy as np

    doc, source = inspect_glb(blob)
    binary = bytearray(source)
    cache = {}
    for mesh in doc["meshes"]:
        for primitive in mesh["primitives"]:
            attr = primitive["attributes"]
            if "TEXCOORD_0" in attr or primitive.get("mode", 4) != 4:
                continue
            p = attr["POSITION"]
            if p not in cache:
                acc = doc["accessors"][p]
                ensure(
                    acc.get("type") == "VEC3" and acc.get("componentType") == 5126 and "sparse" not in acc
                )
                view = doc["bufferViews"][acc["bufferView"]]
                offset = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
                ensure(
                    len(binary) + 8 * acc["count"] + 3 <= MAX_BYTES, "La malla preparada supera el límite."
                )
                coords = np.ndarray(
                    (acc["count"], 3),
                    dtype="<f4",
                    buffer=source,
                    offset=offset,
                    strides=(view.get("byteStride", 12), 4),
                )
                ensure(np.isfinite(coords).all(), "La malla contiene coordenadas no válidas.")
                # Choose an oblique axis to keep all three principal planes non-degenerate.
                uv = coords @ np.array(
                    [[0.894427, 0.267261], [-0.447214, 0.534522], [0, 0.801784]], dtype="<f4"
                )
                uv -= uv.min(axis=0)
                uv /= np.maximum(uv.max(axis=0), 1.0e-8)
                binary.extend(b"\0" * (-len(binary) % 4))
                v = len(doc["bufferViews"])
                doc["bufferViews"].append(
                    dict(buffer=0, byteOffset=len(binary), byteLength=uv.nbytes, target=34962)
                )
                cache[p] = len(doc["accessors"])
                doc["accessors"].append(
                    dict(bufferView=v, componentType=5126, count=acc["count"], type="VEC2")
                )
                binary.extend(uv.astype("<f4", copy=False).tobytes())
            attr["TEXCOORD_0"] = cache[p]
    if not cache:
        return blob, 0
    ensure(len(binary) <= MAX_BYTES, "La malla preparada supera el límite.")
    return encode_glb(doc, binary), len(cache)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_glb(path):
    path = Path(path)
    ensure(
        not path.is_symlink()
        and path.is_file()
        and path.suffix.lower() == ".glb"
        and path.stat().st_size <= MAX_BYTES,
        "Elige un GLB local de hasta 512 MiB.",
    )
    with path.open("rb") as file:
        blob = file.read(MAX_BYTES + 1)
    inspect_glb(blob)
    return blob


def describe(blob, asset, fps, first, last, uv):
    doc, _ = inspect_glb(blob)
    ensure(asset == slug(asset))
    return {
        "schema": SCHEMA,
        "source": "Prisma",
        "asset": asset,
        "file": asset + ".glb",
        "sha256": digest(blob),
        "summary": {
            "meshes": len(doc["meshes"]),
            "nodes": len(doc["nodes"]),
            "materials": len(doc.get("materials", [])),
            "joints": sum(len(s["joints"]) for s in doc.get("skins", [])),
            "shapes": sum(len(x.get("weights", [])) for x in doc["meshes"]),
            "animations": [a.get("name", "")[:96] for a in doc.get("animations", [])],
            "generated_uv": uv,
        },
        "timeline": {"fps": round(fps, 6), "first": first, "last": last},
    }


def existing(dest, identifier):
    ensure(slug(identifier) == identifier)
    glb = dest / (identifier + ".glb")
    info = dest / (identifier + ".prisma.json")
    ensure(not glb.is_symlink() and not info.is_symlink(), "No se permiten enlaces en el destino.")
    if not glb.exists() and not info.exists():
        return None
    why = "Se encontró un recurso ajeno o editado. Elige otro nombre."
    ensure(glb.is_file() and info.is_file() and info.stat().st_size < 1024 * 1024, why)
    try:
        data = json.loads(info.read_text("utf8"), object_pairs_hook=unique)
        ensure(
            isinstance(data, dict)
            and data.get("schema") == SCHEMA
            and data.get("source") == "Prisma"
            and data.get("asset") == identifier
            and data.get("file") == glb.name,
            why,
        )
        ensure(glb.stat().st_size <= MAX_BYTES and digest(glb.read_bytes()) == data.get("sha256"), why)
    except (OSError, ValueError) as exc:
        raise ExchangeError(why) from exc
    return data["sha256"]


def atomic(file, data):
    with tempfile.NamedTemporaryFile(
        mode="wb", dir=file.parent, prefix=".prisma-", suffix=".tmp", delete=False
    ) as dst:
        tmp = Path(dst.name)
        try:
            dst.write(data)
            dst.flush()
            os.fsync(dst.fileno())
        except Exception:
            dst.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, file)
    finally:
        tmp.unlink(missing_ok=True)


def publish(root, blob, doc, expected=None):
    """Commit the manifest last. Only update a verified, previously confirmed Prisma asset."""
    asset = doc["asset"]
    ensure(asset == slug(asset) and doc["file"] == asset + ".glb" and doc["sha256"] == digest(blob))
    dest = folder(root)
    dest.mkdir(exist_ok=True)
    lock = dest / ("." + asset + ".prisma.lock")
    try:
        handle = lock.open("xb")
    except FileExistsError as exc:
        raise ExchangeError("Este recurso ya se está exportando.") from exc
    try:
        handle.close()
        current = existing(dest, asset)
        ensure(current == expected, "El recurso cambió. Vuelve a comprobarlo antes de actualizar.")
        model = dest / doc["file"]
        sidecar = dest / (asset + ".prisma.json")
        payload = (json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf8")
        previous = model.read_bytes() if current else None
        atomic(model, blob)
        try:
            atomic(sidecar, payload)
        except Exception:
            if previous:
                atomic(model, previous)
            else:
                model.unlink(missing_ok=True)
            raise
        return model
    finally:
        lock.unlink(missing_ok=True)
