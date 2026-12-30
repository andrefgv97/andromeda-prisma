#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional browser → Blender integration test. No recorded media is included in the repository."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def wait_for(path, process, timeout=55):
    deadline = time.monotonic() + timeout
    while not path.is_file() and time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("El proceso de Blender se cerró.")
        time.sleep(0.05)
    if not path.is_file():
        raise RuntimeError("Se agotó la espera de Blender.")


def verify(options, base, process):
    wait_for(base / "ready", process)
    url = (base / "ready").read_text("ascii")
    origin = "http://" + urlsplit(url).netloc + "/"
    flags = [
        "--disable-dev-shm-usage",
        "--use-angle=swiftshader",
        "--enable-unsafe-swiftshader",
        "--use-fake-device-for-media-stream",
        "--use-fake-ui-for-media-stream",
    ]
    if options.camera:
        flags.append("--use-file-for-fake-video-capture=" + str(options.camera.resolve()))
    with sync_playwright() as engine:
        browser = engine.chromium.launch(headless=True, executable_path=options.chromium, args=flags)
        page = browser.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        page.set_default_timeout(75000)
        errors = []
        unexpected = []
        page.on("pageerror", lambda error: errors.append(str(error)[:100]))

        def local_only(route):
            if route.request.url.startswith((origin, "blob:", "data:")):
                route.continue_()
            else:
                unexpected.append(urlsplit(route.request.url).hostname)
                route.abort()

        page.route("**/*", local_only)

        def send(index):
            page.wait_for_selector("#playback", state="visible", timeout=150000)
            with page.expect_response(lambda r: r.url == origin + "motion") as response:
                page.click("#send")
            assert response.value.status == 202
            wait_for(base / str(index), process)
            print("Navegador → Prisma", index, flush=True)

        try:
            page.goto(url)
            page.wait_for_selector("#send", state="visible")
            assert page.url == origin and "145" in page.locator("#stats").inner_text()
            if options.screenshot:
                page.screenshot(path=str(options.screenshot))
            page.wait_for_selector('#connection:has-text("en directo")')
            with page.expect_response(lambda r: r.url == origin + "pose") as response:
                page.locator("#time").evaluate(
                    '(el) => { el.value = "1.36"; el.dispatchEvent(new Event("input")) }'
                )
            assert response.value.status == 202
            wait_for(base / "live", process)
            print("Sonrisa en directo en Lira", flush=True)
            page.click("#export")
            with page.expect_download() as download:
                page.click("[data-file=json]")
            assert len(json.loads(download.value.path().read_bytes())["frames"]) == 145
            index = 1
            send(index)
            if options.video:
                page.set_input_files("#file", str(options.video.resolve()))
                page.wait_for_selector("#segment", state="visible")
                end = float(page.locator("#markOut").get_attribute("max"))
                assert end >= 0.5
                page.fill("#markOut", str(end))
                if end > 120:
                    assert page.is_disabled("#useSegment")
                page.fill("#markIn", str(max(0, end - 1)))
                page.click("#useSegment")
                page.wait_for_selector("#busy", state="hidden", timeout=150000)
                assert page.locator("#takeName").inner_text() == "Mi actuación"
                assert page.evaluate("!document.querySelector('#preview').getAttribute('src')")
                assert page.evaluate("!document.querySelector('#source').getAttribute('src')")
                index += 1
                send(index)
            if options.camera:
                page.click("#camera")
                page.wait_for_selector("#targets .detected")
                page.check("#quality")
                page.click("#record")
                if options.video:
                    page.click('#confirm button[value="yes"]')
                page.wait_for_selector("#elapsed:text-matches('00:0[2-9]')")
                page.click("#record")
                page.wait_for_selector("#busy", state="visible")
                page.wait_for_selector("#busy", state="hidden", timeout=150000)
                assert page.evaluate("document.getElementById('source').srcObject === null")
                assert page.locator("#takeName").inner_text() == "Mi actuación"
                index += 1
                send(index)
            assert not errors and not unexpected, (errors, unexpected)
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default=os.environ.get("BLENDER", "blender"))
    parser.add_argument("--chromium", default=shutil.which("chromium"))
    parser.add_argument(
        "--video", type=Path, help="Vídeo de prueba local, con una persona visible al final"
    )
    parser.add_argument("--camera", type=Path, help="Fichero Y4M para la cámara simulada de Chromium")
    parser.add_argument(
        "--screenshot", type=Path, help="Guardar únicamente la pantalla de la demo sintética"
    )
    opts = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="prisma-stage-") as tmp:
        base = Path(tmp)
        (base / "config").mkdir()
        cmd = [
            opts.blender,
            "-b",
            "-noaudio",
            "--app-template",
            "Andromeda_Prisma",
            "--disable-autoexec",
            "--python-exit-code",
            "17",
            "--python",
            str(ROOT / "tests/blender_stage_host.py"),
        ]
        env = {
            **os.environ,
            "PRISMA_HOME": str(base),
            "BLENDER_USER_CONFIG": str(base / "config"),
            "PRISMA_PROFILE": "1",
            "BLENDER_SYSTEM_SCRIPTS": str(ROOT / "scripts"),
        }
        with subprocess.Popen(cmd, cwd=ROOT, env=env) as proc:
            try:
                verify(opts, base, proc)
            finally:
                (base / "stop").touch()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
            assert proc.returncode == 0
    print("PRISMA STAGE OK")


if __name__ == "__main__":
    main()
