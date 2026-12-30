# SPDX-License-Identifier: GPL-3.0-or-later
"""Andromeda Prisma for Blender 5.3. Independent template or extension."""

bl_info = {
    "name": "Andromeda Prisma",
    "author": "Andromeda Prisma",
    "version": (0, 1, 0),
    "blender": (5, 3, 1),
    "location": "View3D > Sidebar > Prisma",
    "description": "Actuación, herramientas de escena y propuestas locales con revisión humana",
    "category": "3D View",
}


def components():
    from . import exchange, operators, panels, runtime
    from .performance import bpy_ui

    return (
        runtime,
        panels,
        (
            runtime.PRISMA_PG_Session,
            *operators.CLASSES,
            *exchange.CLASSES,
            *bpy_ui.CLASSES,
            *panels.CLASSES,
        ),
    )


def register():
    import bpy

    if hasattr(bpy.types.WindowManager, "prisma"):
        raise RuntimeError("Prisma ya está activo. Usa solo la plantilla o la extensión.")
    runtime, panels, classes = components()
    for cls in classes:
        bpy.utils.register_class(cls)
    runtime.install(__name__.startswith(("bl_app_templates_system.", "bl_app_templates_user.")))
    bpy.types.TOPBAR_MT_editor_menus.append(panels.top_menu)
    bpy.types.VIEW3D_HT_header.append(panels.header)


def unregister():
    import bpy

    runtime, panels, classes = components()
    bpy.types.VIEW3D_HT_header.remove(panels.header)
    bpy.types.TOPBAR_MT_editor_menus.remove(panels.top_menu)
    runtime.uninstall()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
