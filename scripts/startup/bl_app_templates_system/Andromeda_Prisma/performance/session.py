# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in loopback stage. Blender consumes a bounded pipe on its main event loop."""

import contextlib
import json
import os
import re
import subprocess
import time
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path

import bpy

from ..local_model import interpreter
from . import motion, retarget


@dataclass
class LiveTarget:
    scene: object
    rig: object
    masks: tuple
    binding: tuple | None
    shapes: list
    driven: set = field(default_factory=set)
    facial: bool = False

    def available(self):
        try:
            return (
                self.scene == bpy.context.scene
                and bpy.context.mode == "OBJECT"
                and not bpy.app.is_job_running("RENDER")
                and not (bpy.context.screen and bpy.context.screen.is_animation_playing)
                and (self.rig is None or self.scene.objects.get(self.rig.name) == self.rig)
                and all(self.scene.objects.get(obj.name) == obj for obj in self.masks)
            )
        except ReferenceError:
            return False

    def apply(self, frame):
        # Leave untouched controls intact. Reset previously captured channels on tracking loss.
        self.driven.update(frame["b"])
        if frame["h"]:
            self.driven.add("Head")
        if "Shoulders" in self.driven:
            self.driven.add("Spine")
        if self.binding and self.driven:
            for role, bone, q in retarget.rotations(self.binding, frame):
                if role in self.driven:
                    if bone.rotation_mode != "QUATERNION":
                        bone.rotation_mode = "QUATERNION"
                    bone.rotation_quaternion = q
        self.facial = self.facial or bool(frame["f"])
        if self.facial:
            for i, key in self.shapes:
                key.value = frame["f"][i] if frame["f"] else 0


class Session:
    def __init__(self):
        self.process = None
        self.url = ""
        self.start_time = 0
        self.buffer = bytearray()
        self.pending = None
        self.direct = None
        self.open_browser = False
        self.generation = 0

    def start(self, launch=True):
        if self.process:
            if launch and self.url:
                self.open()
            return
        folder = Path(__file__).resolve().parents[1] / "stage"
        if not (folder / "vendor/mp/vision_bundle.mjs").is_file():
            raise motion.MotionError(
                "Ejecuta python tools/prepare_stage.py o instala el paquete completo de Prisma."
            )
        self.start_time = time.monotonic()
        self.open_browser = launch
        self.process = subprocess.Popen(
            [str(interpreter()), "-I", "-S", "-u", str(Path(__file__).with_name("relay.py")), "--bridge"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
            env={
                k: v
                for k, v in os.environ.items()
                if k in ("SYSTEMROOT", "SystemRoot", "WINDIR", "TMP", "TEMP", "LC_ALL")
            },
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            os.set_blocking(self.process.stdout.fileno(), False)
        except OSError:
            self.stop()
            raise
        self.generation += 1

    def open(self):
        if self.url and not webbrowser.open_new_tab(self.url):
            raise motion.MotionError("Copia el enlace local y ábrelo en tu navegador.")

    def stop(self, clear=False):
        self.direct = None
        child = self.process
        if child:
            with contextlib.suppress(OSError):
                child.stdin.close()
            with contextlib.suppress(OSError):
                child.stdout.close()
            if child.poll() is None:
                with contextlib.suppress(OSError):
                    child.terminate()
                try:
                    child.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
        self.process = None
        self.buffer.clear()
        self.url = ""
        self.open_browser = False
        if clear:
            self.pending = None
        self.generation += 1

    def monitor(self, scene=None, arm=None, masks=()):
        if scene:
            self.direct = LiveTarget(
                scene,
                arm,
                tuple(masks),
                retarget.binding(arm) if arm else None,
                [pair for mask in masks for pair in retarget.face_keys(mask).items()],
            )
        else:
            self.direct = None
        if self.process:
            self.process.stdin.write(b"1\n" if scene else b"0\n")
        self.generation += 1

    def pose(self, frame):
        if not self.direct:
            return
        if self.direct.available():
            self.direct.apply(frame)
        else:
            self.monitor()

    def put(self, doc):
        self.pending = doc
        self.generation += 1

    def tick(self):
        if not self.process:
            return False
        if self.process.poll() is not None or (not self.url and time.monotonic() - self.start_time > 22):
            self.stop()
            raise motion.MotionError("El visor local se cerró. Verifica los archivos de Actuación.")
        if self.direct and not self.direct.available():
            self.monitor()
        # Read at most a few MiB per tick. No Python worker thread touches Blender data.
        first = len(self.buffer)
        for _ in range(192):
            try:
                chunk = os.read(self.process.stdout.fileno(), 65536)
            except BlockingIOError:
                break
            if not chunk:
                break
            self.buffer.extend(chunk)
            if len(self.buffer) - first >= 2097152:
                break
        if len(self.buffer) > motion.LIMIT + 2097152:
            self.stop()
            raise motion.MotionError("El visor superó el límite de datos.")
        last = 0
        latest = None
        received = False
        while (end := self.buffer.find(b"\n", first)) != -1:
            line = bytes(self.buffer[last:end])
            first = last = end + 1
            kind, raw = line[:1], line[1:]
            if kind == b"R" and not self.url:
                message = json.loads(raw)
                port = message["port"]
                secret = message["secret"]
                if (
                    type(port) is not int
                    or not 0 < port <= 65535
                    or not re.fullmatch("[A-Za-z0-9_-]{43}", secret)
                ):
                    self.stop()
                    raise motion.MotionError("El visor no abrió una sesión válida.")
                self.url = f"http://127.0.0.1:{port}/#{secret}"
                self.generation += 1
            elif kind == b"T":
                self.put(motion.decode(raw))
                received = True
            elif kind == b"P" and self.direct:
                latest = raw
        if last:
            del self.buffer[:last]
        if latest:
            try:
                self.pose(motion.sample(json.loads(latest)))
            except (ReferenceError, ValueError, RuntimeError):
                self.monitor()
        if self.open_browser and self.url:
            self.open_browser = False
            self.open()
        return received


SESSION = Session()
