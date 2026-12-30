# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake procedural base color on disposable copies. Embed PNGs directly in the exported GLB."""

import copy
import tempfile
from collections import Counter
from pathlib import Path

import bpy

from . import engine, interchange
from .interchange import ensure

LIMIT = 8


def shader(material):
    if not material or not material.node_tree:
        return None
    output = next(
        (n for n in material.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None
    )
    if not output or not output.inputs["Surface"].links:
        return None
    bsdf = output.inputs["Surface"].links[0].from_node
    if bsdf.type != "BSDF_PRINCIPLED":
        return None
    incoming = bsdf.inputs["Base Color"].links
    if not incoming or incoming[0].from_node.type in {"TEX_IMAGE", "RGB", "VERTEX_COLOR", "ATTRIBUTE"}:
        return None
    return output, bsdf, incoming[0].from_socket


def candidates(ctx, doc, selection):
    allowed = {
        o.name: o
        for o in (ctx.selected_objects if selection else ctx.scene.objects)
        if o.type == "MESH" and len(o.material_slots) == 1 and o.visible_get()
    }
    visited = set()
    for node in doc["nodes"]:
        index = node.get("mesh")
        obj = allowed.get(node.get("name"))
        if index is None or index in visited or not obj:
            continue
        visited.add(index)
        primitives = doc["meshes"][index]["primitives"]
        if len(primitives) != 1 or "material" not in primitives[0]:
            continue
        primitive = primitives[0]
        mat = doc["materials"][primitive["material"]]
        if "baseColorTexture" in mat.get("pbrMetallicRoughness", {}):
            continue
        source = obj.material_slots[0].material
        if not shader(source):
            continue
        if "TEXCOORD_0" not in primitive["attributes"] or not obj.data.uv_layers:
            continue
        yield obj, source, primitive


def render(ctx, obj, material, size):
    """Build a new scene with one object and a copied shader graph. No edits to artist data."""
    before = set(engine.ids())
    original = ctx.scene
    transform = obj.matrix_world.copy()
    frame = original.frame_current
    try:
        scene = bpy.data.scenes.new("Prisma · Color")
        ctx.window.scene = scene
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 1
        scene.cycles.use_denoising = False
        scene.cycles.device = "CPU"
        scene.frame_set(frame)
        mesh = obj.data.copy()
        mesh.materials.clear()
        mat = material.copy()
        mesh.materials.append(mat)
        mesh.uv_layers.active_index = 0
        mesh.uv_layers[0].active_render = True
        target = bpy.data.objects.new("Prisma · UV", mesh)
        scene.collection.objects.link(target)
        target.matrix_world = transform
        ctx.view_layer.objects.active = target
        target.select_set(True)
        graph = mat.node_tree
        output, bsdf, color = shader(mat)
        emission = bsdf.inputs["Emission Color"].links
        glow = bool(emission and emission[0].from_socket == color)
        light = graph.nodes.new("ShaderNodeEmission")
        graph.links.new(color, light.inputs["Color"])
        graph.links.new(light.outputs[0], output.inputs["Surface"])
        image = bpy.data.images.new("Prisma · Color", width=size, height=size, alpha=False)
        node = graph.nodes.new("ShaderNodeTexImage")
        node.image = image
        graph.nodes.active = node
        ctx.view_layer.update()
        status = bpy.ops.object.bake(
            type="EMIT", target="IMAGE_TEXTURES", use_clear=True, margin=8, margin_type="EXTEND"
        )
        ensure(status == {"FINISHED"}, "No se pudo hornear el color de " + material.name)
        with tempfile.TemporaryDirectory(prefix="prisma-color-") as tmp:
            path = Path(tmp) / "color.png"
            image.file_format = "PNG"
            image.filepath_raw = str(path)
            image.save()
            data = path.read_bytes()
        ensure(data.startswith(b"\x89PNG\r\n\x1a\n"))
        return data, glow
    finally:
        engine.restore(original, before)


def embed(ctx, blob, selection, size=1024):
    doc, source = interchange.inspect_glb(blob)
    jobs = list(candidates(ctx, doc, selection))
    if not jobs:
        return blob, 0
    ensure(
        len(jobs) <= LIMIT, "Hornea hasta ocho mallas a la vez. Acota la selección o desactiva el horneado."
    )
    counts = Counter(p.get("material") for mesh in doc["meshes"] for p in mesh["primitives"])
    binary = bytearray(source)
    for obj, material, primitive in jobs:
        image, glow = render(ctx, obj, material, size)
        ensure(
            len(binary) + len(image) + 3 < interchange.MAX_BYTES, "El GLB con texturas supera el límite."
        )
        binary.extend(b"\0" * (-len(binary) % 4))
        view = len(doc["bufferViews"])
        doc["bufferViews"].append(dict(buffer=0, byteOffset=len(binary), byteLength=len(image)))
        binary.extend(image)
        images = doc.setdefault("images", [])
        images.append(dict(bufferView=view, mimeType="image/png", name=material.name))
        textures = doc.setdefault("textures", [])
        textures.append(dict(source=len(images) - 1))
        idx = primitive["material"]
        converted = doc["materials"][idx]
        if counts[idx] > 1:
            converted = copy.deepcopy(converted)
            primitive["material"] = len(doc["materials"])
            doc["materials"].append(converted)
            counts[idx] -= 1
        surface = converted.setdefault("pbrMetallicRoughness", {})
        alpha = surface.get("baseColorFactor", [1, 1, 1, 1])[3]
        surface["baseColorFactor"] = [1, 1, 1, alpha]
        surface["baseColorTexture"] = {"index": len(textures) - 1}
        if glow and "emissiveFactor" in converted:
            converted["emissiveTexture"] = {"index": len(textures) - 1}
    return interchange.encode_glb(doc, binary), len(jobs)
