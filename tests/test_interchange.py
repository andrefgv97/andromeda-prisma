# SPDX-License-Identifier: GPL-3.0-or-later
"""Local Engine contract, including updates and partial-write failures."""

import json
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/startup/bl_app_templates_system"))
from Andromeda_Prisma import interchange as io


def mesh():
    return {
        "asset": {"version": "2.0"},
        "nodes": [{"mesh": 0}],
        "scenes": [{"nodes": [0]}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        "buffers": [{}],
        "bufferViews": [{"buffer": 0, "byteLength": 36}],
        "accessors": [{"componentType": 5126, "count": 3, "type": "VEC3", "bufferView": 0}],
    }


def blob(data=None, height=1):
    return io.encode_glb(data or mesh(), struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, height, 0))


def resource(height=1):
    binary = blob(height=height)
    return binary, io.describe(binary, "lira", 30, 1, 181, 0)


def test_slug():
    assert io.slug("Actuación · María") == "actuacion-maria"
    assert io.slug("../../CON") == "modelo-con"
    assert io.slug(" LPT1 ") == "modelo-lpt1"
    assert io.slug("-hola _a-") == "hola-_a"
    assert len(io.slug("a" * 180)) == 60
    with pytest.raises(io.ExchangeError):
        io.slug("../../")


def test_project(tmp_path):
    cfg = tmp_path / "project.godot"
    with pytest.raises(io.ExchangeError):
        io.project(cfg)
    cfg.write_text("config_version=5\n")
    assert io.project(cfg) == io.project(tmp_path) == tmp_path.resolve()
    cfg.write_text("sin versión")
    with pytest.raises(io.ExchangeError):
        io.project(cfg)


def test_uv_once():
    pytest.importorskip("numpy")
    data = mesh()
    data["meshes"].append(mesh()["meshes"][0])
    initial = blob(data)
    adjusted, count = io.engine_uv(initial)
    assert count == 1
    after, binary = io.inspect_glb(adjusted)
    assert all(m["primitives"][0]["attributes"]["TEXCOORD_0"] == 1 for m in after["meshes"])
    assert len(after["bufferViews"]) == 2
    assert bytes(binary[:36]) == bytes(io.inspect_glb(initial)[1])
    assert all(0 <= v <= 1 for v in struct.unpack_from("<6f", binary, 36))
    assert io.engine_uv(adjusted) == (adjusted, 0)


@pytest.mark.parametrize(
    "bad",
    (
        {"asset": {"version": "1.0"}},
        {"images": [{"uri": "../external.png"}]},
        {"images": [{"bufferView": 12}]},
        {"images": [{"bufferView": 0, "uri": "https://example.invalid/texture.jpg"}]},
        {"buffers": [{"uri": "unwanted.bin"}]},
        {"extensions": {"embedded": {"uri": "data:image/png;base64,abcd"}}},
        {"bufferViews": [{"buffer": 0, "byteOffset": 4, "byteLength": 36}]},
        {"bufferViews": [{"buffer": 0, "byteStride": 2, "byteLength": 36}]},
        {"accessors": [{"count": -1}]},
        {"accessors": [{"count": 20, "bufferView": 0, "componentType": 5126, "type": "VEC3"}]},
        {"accessors": [{"count": 3, "bufferView": -1, "componentType": 5126, "type": "VEC3"}]},
        {"meshes": []},
        {"nodes": [{"mesh": 2}]},
        {"nodes": [{"children": [0]}]},
        {"nodes": [{"children": [1, 2]}, {"children": [2]}, {}]},
        {"nodes": [{"children": [i + 1]} for i in range(256)] + [{}]},
        {"scenes": [{"nodes": [-1]}]},
    ),
)
def test_structures(bad):
    with pytest.raises(io.ExchangeError):
        io.inspect_glb(blob(mesh() | bad))


def test_truncated():
    data = blob()
    for damaged in (
        data[:18],
        data[:-8],
        data + b"oops",
        b"nope" + data[4:],
        data.replace(b"BIN\0", b"JSON"),
    ):
        with pytest.raises(io.ExchangeError):
            io.inspect_glb(damaged)


def test_publish(tmp_path):
    first, doc = resource()
    file = io.publish(tmp_path, first, doc)
    assert io.load_glb(file) == first
    assert io.existing(file.parent, "lira") == io.digest(first)
    sidecar = file.with_suffix(".prisma.json")
    assert json.loads(sidecar.read_text()) == doc
    second, updated = resource(2)
    with pytest.raises(io.ExchangeError):
        io.publish(tmp_path, second, updated)
    io.publish(tmp_path, second, updated, doc["sha256"])
    assert io.load_glb(file) == second
    with pytest.raises(io.ExchangeError):
        io.publish(tmp_path, first, doc, doc["sha256"])
    assert file.read_bytes() == second
    file.write_bytes(b"datos editados")
    with pytest.raises(io.ExchangeError):
        io.publish(tmp_path, second, updated, updated["sha256"])
    assert file.read_bytes() == b"datos editados"


@pytest.mark.parametrize("update", [True, False])
def test_rollback(tmp_path, monkeypatch, update):
    before, doc = resource()
    if update:
        io.publish(tmp_path, before, doc)
    after, info = resource(4)
    original = io.atomic

    def fail(file, data):
        if file.suffix == ".json":
            raise OSError("sin espacio")
        original(file, data)

    monkeypatch.setattr(io, "atomic", fail)
    with pytest.raises(OSError):
        io.publish(tmp_path, after, info, doc["sha256"] if update else None)
    folder = tmp_path / "prisma"
    assert not list(folder.glob(".*"))
    if update:
        assert io.existing(folder, "lira") == doc["sha256"]
        assert (folder / "lira.glb").read_bytes() == before
    else:
        assert not list(folder.iterdir())


def test_foreign_files_and_lock(tmp_path):
    folder = tmp_path / "prisma"
    folder.mkdir()
    lock = folder / ".lira.prisma.lock"
    lock.touch()
    with pytest.raises(io.ExchangeError):
        io.publish(tmp_path, *resource())
    assert lock.exists()
    lock.unlink()
    userfile = folder / "lira.glb"
    userfile.write_bytes(b"Hola")
    with pytest.raises(io.ExchangeError):
        io.publish(tmp_path, *resource())
    assert userfile.read_bytes() == b"Hola"


def test_links(tmp_path):
    folder = tmp_path / "prisma"
    elsewhere = tmp_path / "fuera"
    elsewhere.mkdir()
    try:
        folder.symlink_to(elsewhere, target_is_directory=True)
    except OSError:
        pytest.skip("No hay permiso para crear enlaces")
    with pytest.raises(io.ExchangeError):
        io.publish(tmp_path, *resource())
    assert not list(elsewhere.iterdir())
    folder.unlink()
    folder.mkdir()
    (folder / "lira.glb").symlink_to(elsewhere / "archivo")
    with pytest.raises(io.ExchangeError):
        io.publish(tmp_path, *resource())
    assert not list(elsewhere.iterdir())
