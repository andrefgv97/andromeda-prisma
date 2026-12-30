# SPDX-License-Identifier: GPL-3.0-or-later
"""The same strict, numeric motion format is accepted from the file picker and local stage."""

import csv
import io
import json
import math
import re
from pathlib import Path

SPEC = json.loads((Path(__file__).resolve().parents[1] / "stage/channels.json").read_text("utf-8"))
FACE = SPEC["face"]
AXES = SPEC["axes"]
BODY = set(SPEC["body"])
LIMIT = SPEC["maxBytes"]
TIMECODE = re.compile(r"(\d{1,2}):(\d\d):(\d\d)[:;](\d{1,2})(?:\.(\d{1,6}))?")


class MotionError(ValueError):
    pass


def require(value, why="Toma no válida."):
    if not value:
        raise MotionError(why)


def real(x):
    return type(x) in (int, float) and -1e9 < x < 1e9 and math.isfinite(x)


def vector(x, n, lo, hi):
    require(isinstance(x, list) and len(x) == n, "Faltan canales de la actuación.")
    require(all(real(v) and lo <= v <= hi for v in x), "Un valor de la actuación está fuera de rango.")


def sample(x):
    require(isinstance(x, dict) and x.keys() == {"t", "f", "h", "b"})
    require(real(x["t"]) and 0 <= x["t"] <= SPEC["maxSeconds"] + 0.001)
    if x["f"] != []:
        vector(x["f"], len(FACE), 0, 1)
    if x["h"] != []:
        vector(x["h"], 3, -3.142, 3.142)
    require(isinstance(x["b"], dict) and set(x["b"]) <= BODY, "Articulación desconocida.")
    for direction in x["b"].values():
        vector(direction, 3, -1.001, 1.001)
        require(0.95 < math.hypot(*direction) < 1.05, "Dirección de hueso no válida.")
    return x


def clip(doc):
    require(isinstance(doc, dict) and doc.keys() == {"format", "fps", "duration", "frames"})
    require(doc["format"] == SPEC["format"], "Versión de actuación no admitida.")
    require(real(doc["fps"]) and 1 <= doc["fps"] <= 60)
    end, frames = doc["duration"], doc["frames"]
    require(real(end) and 0 < end <= SPEC["maxSeconds"] + 0.001, "Elige una toma de hasta 120 s.")
    require(
        isinstance(frames, list) and 2 <= len(frames) <= SPEC["maxSamples"],
        "Se necesitan al menos dos muestras y como máximo 7201.",
    )
    last = -1
    seen = 0
    for frame in frames:
        x = sample(frame)
        require(last < x["t"] <= end + 0.001, "Los tiempos de la actuación deben aumentar.")
        seen += bool(x["f"] or x["h"] or x["b"])
        last = x["t"]
    require(seen >= 2, "No se detectó movimiento suficiente.")
    return doc


def seconds(text, fps):
    m = TIMECODE.fullmatch(text.strip())
    require(m, "Código de tiempo no válido.")
    h, minute, s, f = map(int, m.groups()[:4])
    require(h <= 23 and minute < 60 and s < 60 and f < fps, "Comprueba los fps del CSV.")
    return h * 3600 + minute * 60 + s + (f + float("0." + (m[5] or "0"))) / fps


def live_link(text, fps=60):
    """Live Link Face timecode and ARKit names. Mercury uses a 60 fps time base."""
    require(type(fps) is int and 1 <= fps <= 60)
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        header = [s.strip().lower() for s in next(reader, [])]
        require(3 <= len(header) <= 80 and len(set(header)) == len(header))
        allowed = {k.lower() for k in FACE + AXES} | {"timecode", "blendshapecount"}
        require(set(header) <= allowed and "timecode" in header, "CSV incompatible con Live Link Face.")
        require(any(k.lower() in header for k in FACE), "Faltan canales de expresión.")
        frames = []
        start = None
        for row in reader:
            if not row:
                continue
            require(len(row) == len(header) and len(frames) < SPEC["maxSamples"])
            fields = dict(zip(header, row, strict=True))
            stamp = seconds(fields.pop("timecode"), fps)
            fields.pop("blendshapecount", None)
            nums = {k: float(v) for k, v in fields.items()}
            require(all(real(v) for v in nums.values()))
            if start is None:
                start = stamp
            if stamp < start and start > 86400 - SPEC["maxSeconds"]:
                stamp += 86400
            t = round(stamp - start, 7)
            facial = [nums.get(name.lower(), 0.0) for name in FACE]
            head = [nums.get(name.lower(), 0.0) for name in AXES[:3]]
            frames.append({"t": t, "f": facial, "h": head, "b": {}})
    except (csv.Error, ValueError, OverflowError) as exc:
        if isinstance(exc, MotionError):
            raise
        raise MotionError("Comprueba los valores del CSV.") from exc
    require(len(frames) >= 2, "Se necesitan al menos dos filas.")
    return clip(dict(format=SPEC["format"], fps=fps, duration=frames[-1]["t"], frames=frames))


def unique(items):
    result = dict(items)
    require(len(result) == len(items), "Se repite una clave en la toma.")
    return result


def decode(data, csv_fps=60):
    require(0 < len(data) <= LIMIT, "El límite por toma es de 16 MiB.")
    try:
        text = data.decode("utf-8-sig").lstrip()
        if text.startswith("{"):
            return clip(json.loads(text, object_pairs_hook=unique))
        return live_link(text, csv_fps)
    except (ValueError, RecursionError, UnicodeError) as exc:
        if isinstance(exc, MotionError):
            raise
        raise MotionError("La actuación debe ser un JSON de Prisma o un CSV de Live Link Face.") from exc


def load(path, csv_fps=60):
    path = Path(path)
    require(path.is_file(), "Elige un archivo de actuación.")
    with path.open("rb") as file:
        return decode(file.read(LIMIT + 1), csv_fps)
