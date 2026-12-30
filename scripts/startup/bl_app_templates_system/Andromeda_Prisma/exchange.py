# SPDX-License-Identifier: GPL-3.0-or-later
"""User-initiated GLB exchange. The agent cannot choose a path, export or import."""

import json
import math
import tempfile
from pathlib import Path

import bpy
from bpy.props import StringProperty
from bpy_extras.io_utils import ImportHelper

from . import bake, engine, interchange, runtime
from .interchange import ExchangeError, ensure
from .operators import Guard
from .panels import action, para
from .performance import retarget
from .runtime import settings, tr


def destination(st, scene):
    ensure(st.project.strip(), "Elige project.godot.")
    root = interchange.project(bpy.path.abspath(st.project))
    name = interchange.slug(st.asset.strip() or scene.name)
    expected = interchange.existing(interchange.folder(root), name)
    return root, name, expected


def area_spots(ctx, blob, selection):
    """KHR_lights_punctual has no area type. Reuse the nodes Blender left for those lamps."""
    lights = {
        obj.name: obj
        for obj in (ctx.selected_objects if selection else ctx.scene.objects)
        if obj.type == "LIGHT" and obj.data.type == "AREA" and obj.visible_get()
    }
    if not lights:
        return blob, 0
    key = "KHR_lights_punctual"
    doc, binary = interchange.inspect_glb(blob)
    count = 0
    for node in doc["nodes"]:
        obj = lights.get(node.get("name"))
        if not obj or key in node.get("extensions", {}):
            continue
        lamp = obj.data
        # Match Blender's unitless glTF mode and Engine's inverse-square attenuation.
        energy = lamp.energy * 2**lamp.exposure
        if not lamp.normalize:
            energy *= lamp.area(matrix_world=obj.matrix_world)
        outer = max(0.01, min(1.559, lamp.spread * 0.5))
        entry = {
            "name": obj.name,
            "type": "spot",
            "color": [max(0.0, min(1.0, x)) for x in lamp.color],
            "intensity": max(0.0, energy / (4 * math.pi)),
            "spot": {"innerConeAngle": outer * 0.36, "outerConeAngle": outer},
        }
        if lamp.use_custom_distance and lamp.cutoff_distance > 0:
            entry["range"] = float(lamp.cutoff_distance)
        used = doc.setdefault("extensionsUsed", [])
        if key not in used:
            used.append(key)
        output = doc.setdefault("extensions", {}).setdefault(key, {"lights": []})["lights"]
        node.setdefault("extensions", {})[key] = {"light": len(output)}
        output.append(entry)
        count += 1
    return (interchange.encode_glb(doc, binary), count) if count else (blob, 0)


def export(
    ctx, root, name, expected=None, *, selection=False, animated=True, illumination=False, colors=True
):
    scene = ctx.scene
    retarget.safe_to_start(scene)
    if selection:
        ensure(ctx.selected_objects, "Selecciona los objetos que vas a enviar.")
    if animated:
        ensure(
            0 <= scene.frame_end - scene.frame_start <= 14400,
            "Exporta como máximo 14 401 fotogramas por recurso.",
        )
    start = scene.frame_current
    subframe = scene.frame_subframe
    try:
        with tempfile.TemporaryDirectory(prefix="prisma-") as temp:
            path = Path(temp) / (name + ".glb")
            status = bpy.ops.export_scene.gltf(
                filepath=str(path),
                export_format="GLB",
                use_active_scene=True,
                use_visible=True,
                use_selection=selection,
                export_texcoords=True,
                export_normals=True,
                export_materials="EXPORT",
                export_yup=True,
                export_extras=False,
                export_skins=True,
                export_morph=True,
                export_morph_normal=False,
                export_morph_animation=animated,
                export_animations=animated,
                export_animation_mode="SCENE",
                export_anim_scene_split_object=False,
                export_frame_range=True,
                export_frame_step=1,
                export_anim_slide_to_zero=True,
                export_force_sampling=True,
                export_current_frame=not animated,
                export_lights=illumination,
                export_import_convert_lighting_mode="COMPAT",
                export_cameras=illumination,
                export_unused_images=False,
                export_unused_textures=False,
                export_keep_originals=False,
                export_leaf_bone=False,
                export_gn_mesh=False,
            )
            ensure(status == {"FINISHED"}, "No se pudo exportar la toma.")
            raw = interchange.load_glb(path)
    finally:
        if scene.frame_current != start or scene.frame_subframe != subframe:
            scene.frame_set(start, subframe=subframe)
    baked = 0
    if colors:
        raw, baked = bake.embed(ctx, raw, selection)
    if illumination:
        raw, spots = area_spots(ctx, raw, selection)
    blob, count = interchange.engine_uv(raw)
    timeline = (scene.frame_start, scene.frame_end) if animated else (start, start)
    doc = interchange.describe(blob, name, scene.render.fps / scene.render.fps_base, *timeline, count)
    if baked:
        doc["summary"]["baked_colors"] = baked
    if illumination:
        doc["summary"]["area_spots"] = spots
        doc["summary"]["lighting"] = "unitless"
    interchange.publish(root, blob, doc, expected)
    return doc


def ingest(ctx, path):
    """Validate, then import exactly those bytes into an independent scene."""
    source = ctx.scene
    retarget.safe_to_start(source)
    path = Path(path)
    blob = interchange.load_glb(path)
    lighting = "SPEC"
    fps = 30.0
    manifest = path.with_suffix(".prisma.json")
    if manifest.exists() or manifest.is_symlink():
        ensure(not manifest.is_symlink() and manifest.is_file() and manifest.stat().st_size < 1_048_576)
        data = json.loads(manifest.read_text("utf-8"), object_pairs_hook=interchange.unique)
        ensure(
            isinstance(data, dict)
            and data.get("schema") == interchange.SCHEMA
            and data.get("source") in ("Prisma", "Engine")
            and data.get("file") == path.name
            and data.get("sha256") == interchange.digest(blob),
            "El GLB y su manifiesto no coinciden.",
        )
        summary = data.get("summary", {})
        if data["source"] == "Engine" or (
            isinstance(summary, dict) and summary.get("lighting") == "unitless"
        ):
            lighting = "COMPAT"
        timeline = data.get("timeline")
        if (
            isinstance(timeline, dict)
            and type(timeline.get("fps")) in (int, float)
            and 1 <= timeline["fps"] <= 240
        ):
            fps = timeline["fps"]
    before = set(engine.ids())
    try:
        take = bpy.data.scenes.new("Engine · " + path.stem[:40])
        ctx.window.scene = take
        take.render.fps = round(fps)
        take.render.fps_base = take.render.fps / fps
        with tempfile.TemporaryDirectory(prefix="prisma-") as temp:
            verified = Path(temp) / "Engine.glb"
            verified.write_bytes(blob)
            status = bpy.ops.import_scene.gltf(
                filepath=str(verified),
                import_pack_images=True,
                export_import_convert_lighting_mode=lighting,
                import_scene_extras=False,
                import_scene_as_collection=True,
                import_select_created_objects=True,
                import_unused_materials=False,
                disable_bone_shape=True,
            )
            ensure(status == {"FINISHED"} and take.objects, "No se pudo abrir el modelo.")
        actions = [a for a in bpy.data.actions if a.session_uid not in before]
        if actions:
            take.frame_start = int(min(a.frame_range[0] for a in actions))
            take.frame_end = max(take.frame_start + 1, round(max(a.frame_range[1] for a in actions)))
            take.frame_set(take.frame_start)
        take["prisma_origin"] = "Engine"
        take["prisma_base"] = source.name
        take["prisma_sha256"] = interchange.digest(blob)
        return take
    except Exception:
        engine.restore(source, before)
        raise


class PRISMA_OT_send_engine(Guard, bpy.types.Operator):
    bl_idname = "prisma.send_engine"
    bl_label = "Enviar a Engine"
    bl_description = "Exporta el recurso local al proyecto elegido. Pide confirmación al actualizar"
    expected: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    resource: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def invoke(self, ctx, event):
        try:
            root, name, expected = destination(settings(ctx), ctx.scene)
        except (ExchangeError, OSError, ValueError) as exc:
            settings(ctx).alert = str(exc)[:180]
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        self.resource = str(root / "prisma" / (name + ".glb"))
        self.expected = expected or ""
        return ctx.window_manager.invoke_props_dialog(
            self,
            width=480,
            title=tr("Enviar a Andromeda Engine", "Send to Andromeda Engine"),
            confirm_text=tr("Actualizar recurso", "Update asset")
            if expected
            else tr("Exportar GLB", "Export GLB"),
        )

    def draw(self, ctx):
        st = settings(ctx)
        ui = self.layout
        ui.label(text=ctx.scene.name, icon="SCENE_DATA", translate=False)
        para(ui, self.resource, 58)
        if self.expected:
            row = ui.row()
            row.alert = True
            row.label(
                text=tr("Se actualizará la versión de Prisma.", "This replaces the previous Prisma asset."),
                icon="INFO",
            )
        ui.label(
            text=tr("Solo los objetos seleccionados", "Selected objects only")
            if st.selection
            else tr("Objetos visibles de esta escena", "Visible objects in this scene"),
            icon="HIDE_OFF",
        )
        para(
            ui,
            tr(
                "El GLB puede incluir nombres, mallas, materiales, texturas y animaciones. Las imágenes usadas se integran en el archivo.",
                "A GLB can contain names, meshes, materials, textures and animations. Used images are embedded.",
            ),
            58,
        )

    def run(self, ctx, st):
        root, name, expected = destination(st, ctx.scene)
        if self.resource:
            ensure(self.resource == str(root / "prisma" / (name + ".glb")), "Ha cambiado el destino.")
        ensure((expected or "") == self.expected, "Confirma la actualización en el panel de Prisma.")
        doc = export(
            ctx,
            root,
            name,
            expected,
            selection=st.selection,
            animated=st.animated,
            illumination=st.illumination,
            colors=st.bake_colors,
        )
        count = doc["summary"]
        st.exchange_info = json.dumps(
            {
                "file": doc["file"],
                "sha256": doc["sha256"],
                "meshes": count["meshes"],
                "joints": count["joints"],
                "motions": len(count["animations"]),
                "shapes": count["shapes"],
                "area_spots": count.get("area_spots", 0),
                "baked_colors": count.get("baked_colors", 0),
            }
        )
        self.report({"INFO"}, "res://prisma/" + doc["file"])


class PRISMA_OT_from_engine(Guard, bpy.types.Operator, ImportHelper):
    bl_idname = "prisma.from_engine"
    bl_label = "Recibir de Engine"
    bl_description = "Abre el GLB en una escena independiente"
    bl_options = {"UNDO"}
    filename_ext = ".glb"
    filter_glob: StringProperty(default="*.glb", options={"HIDDEN"})

    def invoke(self, ctx, event):
        st = settings(ctx)
        if st.project:
            try:
                root = interchange.project(bpy.path.abspath(st.project))
                path = root / "prisma/retorno"
                if path.is_dir():
                    self.filepath = str(path / "modelo.glb")
            except (OSError, ValueError):
                pass
        ctx.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def run(self, ctx, st):
        take = ingest(ctx, self.filepath)
        st.section = "ENGINE"
        st.last_take = take.name
        st.audit = st.exchange_info = st.asset = ""
        runtime.focus_panel()
        for area in ctx.screen.areas:
            if area.type == "VIEW_3D":
                window = next((r for r in area.regions if r.type == "WINDOW"), None)
                if window:
                    with ctx.temp_override(area=area, region=window):
                        if bpy.ops.view3d.view_all.poll():
                            bpy.ops.view3d.view_all(center=False)
        self.report({"INFO"}, take.name)


CLASSES = (PRISMA_OT_send_engine, PRISMA_OT_from_engine)


def draw(ui, ctx, st):
    box = ui.box()
    box.label(text="Andromeda Engine", icon="MESH_CUBE")
    box.label(text=tr("Proyecto de destino", "Target project"), icon="FILE_FOLDER")
    box.prop(st, "project", text="", placeholder="project.godot")
    box.prop(st, "asset", text="", placeholder=ctx.scene.name)
    box.prop(st, "selection", text=tr("Solo selección", "Selected only"))
    box.prop(st, "animated", text=tr("Incluir animación", "Include animation"))
    box.prop(st, "illumination", text=tr("Cámaras y luces", "Cameras and lights"))
    box.prop(st, "bake_colors", text=tr("Hornear color de nodos", "Bake procedural color"))
    if st.illumination:
        para(
            box,
            tr(
                "Las luces de área se aproximan con focos en el GLB.",
                "Area lights become approximate spots in the GLB.",
            ),
        )
    row = box.row()
    row.scale_y = 1.3
    row.enabled = bool(st.project)
    action(row, "send_engine", tr("Enviar a Engine", "Send to Engine"), "EXPORT", True)
    if st.exchange_info:
        d = json.loads(st.exchange_info)
        box = ui.box()
        box.label(text=tr("Exportación lista", "Export complete"), icon="CHECKMARK")
        para(box, "res://prisma/" + d["file"])
        box.label(
            text=f"{d['meshes']} " + tr("mallas", "meshes") + f"  ·  {d['joints']} " + tr("huesos", "bones")
        )
        box.label(
            text=f"{d['shapes']} " + tr("gestos", "shapes") + f"  ·  {d['motions']} " + tr("clips", "clips")
        )
        if d.get("baked_colors"):
            box.label(
                text=str(d["baked_colors"]) + tr(" colores horneados", " baked colors"), icon="TEXTURE"
            )
        if d.get("area_spots"):
            box.label(
                text=str(d["area_spots"]) + tr(" focos aproximados", " approximate spots"),
                icon="LIGHT_SPOT",
            )
        box.label(text="SHA-256  ·  " + d["sha256"][:12], icon="LOCKED")
    box = ui.box()
    box.label(text=tr("De vuelta a Prisma", "Back to Prisma"), icon="IMPORT")
    action(box, "from_engine", tr("Recibir GLB", "Import GLB"), "FILE_FOLDER")
    para(
        box,
        tr(
            "Se abre en una escena nueva. Puedes volver a la original en Tomas.",
            "Imports into a new scene. Use Takes to return to the original.",
        ),
    )
    para(
        ui,
        tr(
            "El horneado usa Cycles sobre una copia. Requiere UV y un solo material Principista por malla.",
            "Baking uses Cycles on a copy. A UV map and one Principled material per mesh are required.",
        ),
    )
