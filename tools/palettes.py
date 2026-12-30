#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Translate public Andromeda Linux KDE palettes to the small set used by Prisma."""

import argparse
import configparser
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "scripts/startup/bl_app_templates_system/Andromeda_Prisma/themes/palettes.json"
ORDER = ("cosmico", "mercury", "mercuryclaro", "consola", "cristal", "metal", "lino", "papel")
FIELDS = {
    "window": ("Window", "BackgroundNormal"),
    "view": ("View", "BackgroundNormal"),
    "surface": ("Window", "BackgroundAlternate"),
    "header": ("Header", "BackgroundNormal"),
    "button": ("Button", "BackgroundNormal"),
    "hover": ("Button", "BackgroundAlternate"),
    "accent": ("View", "DecorationFocus"),
    "highlight": ("View", "DecorationHover"),
    "selection": ("Selection", "BackgroundNormal"),
    "selected": ("Selection", "ForegroundNormal"),
    "text": ("Window", "ForegroundNormal"),
    "muted": ("Window", "ForegroundInactive"),
    "good": ("Window", "ForegroundPositive"),
    "alert": ("Window", "ForegroundNegative"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    share = parser.parse_args().repo / "system_files/usr/share"
    result = {}
    for theme in ORDER:
        data = json.loads((share / "andromeda/temas" / f"{theme}.json").read_text())
        config = configparser.ConfigParser(interpolation=None)
        config.read(share / "color-schemes" / (data["colores"] + ".colors"))
        palette = {}
        for key, (section, field) in FIELDS.items():
            color = config["Colors:" + section][field]
            palette[key] = "#" + "".join(f"{int(c):02x}" for c in color.split(",")[:3])
        result[theme] = {"name": data["nombre"], "kde": data["colores"], **palette}
    OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
