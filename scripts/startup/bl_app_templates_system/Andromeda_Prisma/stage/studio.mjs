// SPDX-License-Identifier: GPL-3.0-or-later
import { icon } from "./icons.mjs";
import { createViewer } from "./viewer.mjs";
import { camera, openClip, seek, movie, Tracker, stopMedia } from "./feed.mjs";
import { clip, pack, sampleAt, smoother, compact, liveLink, seen } from "./tracking.mjs";
import { greeting } from "./demo.mjs";
import { film } from "./film.mjs";

const $ = (id) => document.getElementById(id),
  all = (q) => [...document.querySelectorAll(q)];
const ui = {};
for (const el of all("[id]")) ui[el.id] = el;
const engines = all("[data-engine]"),
  spec = await (await fetch("channels.json")).json();
const selected = (el) => el.getAttribute("aria-pressed") === "true";
const pressed = (el, value) => el.setAttribute("aria-pressed", String(value));
const enabled = () => engines.filter(selected).map((el) => el.dataset.engine);
const clock = () => performance.now() / 1000;
const stamp = (t) =>
  [Math.floor(t / 60), Math.floor(t) % 60].map((x) => String(x).padStart(2, "0")).join(":");
const sleepFrame = () => new Promise((resolve) => requestAnimationFrame(resolve));
let viewer = null,
  mode = "loading",
  take = null,
  original = null,
  demo = true,
  dirty = false;
let position = 0,
  playing = false,
  frameID = 0,
  live = null,
  ctrl = null,
  neutral = null;
let share = false,
  bridge = false,
  sendingPose = false,
  sendAt = -5,
  transfer = false;
let toast,
  previewFrame = 0,
  mirrored = false,
  slots = [];
const token = location.hash.slice(1);
if (token) history.replaceState(null, "", location.pathname);
const auth = { Authorization: "Bearer " + token, "Content-Type": "application/json" };
const signalError = (e) => {
  if (e?.name !== "AbortError") message(e?.message || String(e), true);
};
function message(text, problem = false) {
  clearTimeout(toast);
  ui.message.textContent = text;
  ui.message.classList.toggle("problem", problem);
  ui.message.hidden = false;
  toast = setTimeout(
    () => {
      ui.message.hidden = true;
    },
    problem ? 7500 : 3950,
  );
}
async function confirm(title, body) {
  ui.question.textContent = title;
  ui.detail.textContent = body;
  ui.confirm.returnValue = "";
  ui.confirm.showModal();
  return new Promise((resolve) =>
    ui.confirm.addEventListener("close", () => resolve(ui.confirm.returnValue === "yes"), { once: true }),
  );
}
function save(blob, name) {
  const url = URL.createObjectURL(blob),
    a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 45000);
}
async function syncSession() {
  if (!token) return;
  let ok;
  try {
    const r = await fetch("/session", { headers: auth, signal: AbortSignal.timeout(2400) });
    if (r.ok) ok = await r.json();
  } catch {}
  const connected = bridge;
  bridge = !!ok?.blend;
  share = bridge && !!ok.live;
  if ((connected && !bridge) || (!share && document.hidden)) leaving();
  ui.connection.hidden = false;
  ui.connection.textContent = bridge
    ? share
      ? "Personaje en directo en Blender."
      : "Blender conectado · Revisa allí la toma."
    : "Sesión cerrada. Exporta el JSON para conservar los gestos.";
  ui.send.hidden = !bridge;
  ui.send.disabled = mode !== "ready" || transfer;
  setTimeout(syncSession, bridge ? 1700 : 5500);
}
function streamPose(sample) {
  if (!share || sendingPose || clock() - sendAt < 0.048) return;
  sendingPose = true;
  sendAt = clock();
  fetch("/pose", {
    method: "POST",
    headers: auth,
    body: JSON.stringify(compact({ ...sample, t: 0 })),
    signal: AbortSignal.timeout(1000),
  })
    .then((r) => {
      if (!r.ok) share = false;
    })
    .catch(() => {
      share = false;
    })
    .finally(() => {
      sendingPose = false;
    });
}
function setMode(next) {
  mode = next;
  viewer?.interactive(["camera", "record", "process"].includes(next) ? 1 : 0);
  const ready = mode === "ready",
    capture = ["camera", "record"].includes(mode),
    busy = !ready && !capture;
  const locked = busy || capture;
  ui.playback.hidden = !ready;
  ui.rolling.hidden = !capture;
  ui.busy.hidden = !busy;
  ui.camera.disabled = !ready;
  ui.upload.disabled = !ready;
  ui.camera.hidden = capture;
  ui.upload.hidden = capture;
  ui.devices.hidden = !capture || ui.devices.options.length < 2;
  ui.devices.disabled = mode === "record";
  ui.hint.textContent = capture
    ? "Cámara en vivo · Sin micrófono"
    : "O arrastra un vídeo y elige un fragmento.";
  ui.send.hidden = !bridge;
  ui.send.disabled = !ready || transfer;
  ui.export.disabled = !ready;
  ui.record.classList.toggle("recording", mode === "record");
  ui.record.replaceChildren(
    icon(mode === "record" ? "stop" : "record"),
    mode === "record" ? "Detener" : "Grabar toma",
  );
  ui.off.disabled = mode === "record";
  ui.neutral.hidden = !capture || !enabled().includes("face");
  ui.neutral.disabled = mode === "record";
  ui.qualityOption.hidden = ui.saveOption.hidden = !capture || !window.MediaRecorder;
  ui.quality.disabled = mode === "record";
  ui.saveVideo.disabled = mode === "record";
  ui.saveVideo.checked = capture && ui.saveVideo.checked;
  ui.pip.hidden = !capture && next !== "process";
  ui.fps.hidden = !capture;
  ui.mode.textContent = {
    ready: demo ? "Demo" : "Toma",
    loading: "Preparando",
    start: "Preparando",
    camera: "En directo",
    record: "Grabando",
    process: "Analizando",
    film: "Exportando",
  }[mode];
  ui.dot.classList.toggle("recording", mode === "record");
  ui.dot.classList.toggle("on", mode === "camera" || (!demo && ready));
  ui.demo.hidden = ui.discard.hidden = demo || !ready;
  ui.takeName.textContent =
    ready || next === "film"
      ? demo
        ? "Saludo orbital"
        : "Mi actuación"
      : capture
        ? "Cámara local"
        : "Preparando la toma";
  ui.stats.textContent = ready ? take.frames.length + " muestras" : "";
  ui.defaults.disabled = locked;
  for (const button of engines) {
    button.disabled = locked;
    if (!capture && next !== "process") button.classList.remove("detected");
  }
  ui.gain.disabled = ui.smooth.disabled = busy || next === "record";
}
function startBusy(label, next = "start") {
  pause();
  ctrl = new AbortController();
  ui.job.textContent = label;
  ui.progress.removeAttribute("value");
  ui.message.hidden = true;
  setMode(next);
  return ctrl.signal;
}
function clearMedia() {
  ctrl?.abort();
  ctrl = null;
  if (live?.movie) live.movie.finish().catch(() => {});
  live = null;
  ui.source.pause();
  ui.source.srcObject = null;
  ui.source.removeAttribute("src");
  ui.source.load();
  ui.pip.hidden = true;
  ui.devices.replaceChildren();
  reflect(false);
}
function abort() {
  clearMedia();
  if (viewer && take) {
    setMode("ready");
    go(position);
  }
}
ui.cancel.onclick = abort;
ui.off.onclick = () => {
  if (mode === "camera") abort();
};
ui.help.onclick = () => ui.guidance.showModal();
ui.orient.onclick = () => viewer?.reset();
ui.expand.onclick = async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await ui.view.requestFullscreen();
  } catch {
    message("Este navegador no permite ampliar la vista.");
  }
};
if (!document.fullscreenEnabled) ui.expand.hidden = true;
function reflect(on) {
  mirrored = on;
  document.body.classList.toggle("mirrored", on);
  pressed(ui.mirror, on);
  ui.mirror.title = on ? "Mostrar la imagen original" : "Reflejar las dos vistas";
}
ui.mirror.onclick = () => {
  reflect(!mirrored);
  message(mirrored ? "Vista en espejo. La toma conserva tu izquierda y derecha." : "Vista sin reflejo.");
};
for (const button of all("[data-shot]")) {
  button.onclick = () => {
    for (const b of all("[data-shot]")) pressed(b, b === button);
    viewer?.frame(button.dataset.shot);
  };
}

function drawTrack() {
  if (!take || ui.playback.hidden) return;
  const c = ui.track,
    r = Math.min(2, window.devicePixelRatio || 1);
  const w = Math.max(1, c.clientWidth),
    h = c.clientHeight;
  if (c.width !== Math.round(w * r) || c.height !== Math.round(h * r)) {
    c.width = Math.round(w * r);
    c.height = Math.round(h * r);
  }
  const g = c.getContext("2d");
  g.setTransform(r, 0, 0, r, 0, 0);
  g.clearRect(0, 0, w, h);
  const count = Math.max(2, Math.floor(w / 4.5)),
    p = position / take.duration;
  g.lineWidth = 2.5;
  g.lineCap = "round";
  for (let i = 0; i < count; i++) {
    const f = i / (count - 1),
      x = 2 + (w - 4) * f,
      v = slots[Math.round(f * (slots.length - 1))] || 0;
    g.strokeStyle = f <= p ? "#b89aff" : "#564979";
    g.beginPath();
    g.moveTo(x, h / 2 - (1 + v * 15));
    g.lineTo(x, h / 2 + (1 + v * 15));
    g.stroke();
  }
  const x = clip(p * w, 2, w - 2);
  g.beginPath();
  g.moveTo(x, 2);
  g.lineTo(x, h - 2);
  g.strokeStyle = "#c5fbff";
  g.lineWidth = 2;
  g.stroke();
  g.fillStyle = "#c5fbff";
  g.fillRect(x - 3, 1, 6, 4);
}
new ResizeObserver(drawTrack).observe(ui.seek);

function go(t) {
  if (!take || !viewer) return;
  position = clip(t, 0, take.duration);
  ui.time.value = String(position);
  ui.at.textContent = stamp(position);
  const frame = sampleAt(take, position);
  viewer.pose(frame);
  if (playing || mode === "ready") streamPose(frame);
  drawTrack();
}
function pause() {
  cancelAnimationFrame(frameID);
  playing = false;
  ui.play.replaceChildren(icon("play"));
}
function toggle() {
  if (mode !== "ready") return;
  if (playing) {
    pause();
    return;
  }
  if (position >= take.duration - 0.01) position = 0;
  playing = true;
  ui.play.replaceChildren(icon("pause"));
  const begin = clock() - position;
  function tick() {
    if (!playing) return;
    let t = clock() - begin;
    if (t >= take.duration) {
      if (!selected(ui.loop)) {
        go(take.duration);
        pause();
        return;
      }
      t %= take.duration;
    }
    go(t);
    frameID = requestAnimationFrame(tick);
  }
  tick();
}
ui.play.onclick = toggle;
ui.loop.onclick = () => pressed(ui.loop, !selected(ui.loop));
ui.time.oninput = () => {
  pause();
  go(+ui.time.value);
};
window.addEventListener("keydown", (e) => {
  if (
    e.code !== "Space" ||
    e.repeat ||
    document.querySelector("dialog[open]") ||
    e.target.matches("button,select,input")
  )
    return;
  e.preventDefault();
  toggle();
});

function smoothClip(raw, base) {
  const filter = smoother();
  filter.neutral(base);
  const samples = raw.frames.map((x) => filter.step(x, +ui.smooth.value / 100, +ui.gain.value / 100));
  return pack(spec, samples, raw.duration, raw.fps);
}
function showClip(raw, isDemo = false, base = null, at = 0) {
  pause();
  original = raw;
  demo = isDemo;
  neutral = base;
  take = smoothClip(raw, base);
  ui.time.max = String(take.duration);
  ui.duration.textContent = stamp(take.duration);
  // The strip displays movement energy between consecutive samples, not an audio waveform.
  const energy = take.frames.map((x, i, frames) => {
    const p = frames[Math.max(0, i - 1)];
    let d = 0;
    const delta = (a, b = []) => a.reduce((v, k, j) => v + (k - (b[j] ?? k)) ** 2, 0);
    d += delta(x.f, p.f) + delta(x.h, p.h) * 3;
    for (const [key, direction] of Object.entries(x.b)) d += delta(direction, p.b[key]) * 0.13;
    return Math.sqrt(d);
  });
  const top = Math.max(0.001, [...energy].sort((a, b) => a - b)[Math.floor(energy.length * 0.97)]);
  slots = Array.from({ length: 520 }, (_, i) => {
    const key = (take.duration * i) / 519;
    let lo = 0,
      hi = take.frames.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (take.frames[mid].t < key) lo = mid + 1;
      else hi = mid;
    }
    return clip((energy[lo] / top) ** 0.65);
  });
  setMode("ready");
  go(at);
}
function sliders() {
  for (const input of [ui.gain, ui.smooth]) {
    $(input.id + "Text").textContent = input.value + " %";
    input.style.setProperty("--value", (+input.value / +input.max) * 100 + "%");
  }
  if (mode === "ready") {
    pause();
    cancelAnimationFrame(previewFrame);
    previewFrame = requestAnimationFrame(() => {
      if (mode === "ready") {
        showClip(original, demo, neutral, position);
        if (!demo) dirty = true;
      }
    });
  }
}
ui.gain.oninput = ui.smooth.oninput = sliders;
ui.defaults.onclick = () => {
  ui.gain.value = "100";
  ui.smooth.value = "45";
  engines.forEach((el) => pressed(el, true));
  sliders();
};
engines.forEach(
  (button) =>
    (button.onclick = () => {
      if (selected(button) && enabled().length === 1) {
        message("Elige al menos una parte del cuerpo.");
        return;
      }
      pressed(button, !selected(button));
      if (!demo) message("El cambio se aplicará a la próxima captura.");
    }),
);
async function mayReplace() {
  return (
    !dirty ||
    confirm("¿Reemplazar la toma?", "Esta toma aún no se ha exportado. Puedes cancelar para guardarla antes.")
  );
}
ui.discard.onclick = ui.demo.onclick = async () => {
  if (!(await mayReplace())) return;
  showClip(greeting(spec), true, null, 1.35);
  dirty = false;
};

function detected(flags) {
  engines.forEach((el, i) => el.classList.toggle("detected", !!flags[i]));
}
async function enableCamera(id = "") {
  if (mode !== "ready") return;
  const signal = startBusy("Esperando permiso de cámara…");
  try {
    const media = await camera(ui.source, id, signal, () => {
      if (mode === "record" && live?.samples?.length > 1) finishRecording();
      else abort();
      message("La cámara se desconectó.", true);
    });
    ui.job.textContent = "Preparando seguimiento…";
    const names = enabled(),
      tracker = new Tracker(signal);
    await tracker.request(names);
    signal.throwIfAborted();
    ui.devices.replaceChildren(
      ...media.list.map(
        (d, j) => new Option(d.label || "Cámara " + (j + 1), d.deviceId, false, media.id === d.deviceId),
      ),
    );
    const session = (live = {
      ...media,
      tracker,
      names,
      filter: smoother(),
      zero: null,
      last: null,
      signal,
      start: clock(),
      samples: [],
    });
    ui.elapsed.textContent = "00:00 / 02:00";
    ui.fps.textContent = "En directo";
    ui.neutral.replaceChildren(icon("target"), "Calibrar rostro en reposo");
    reflect(true);
    setMode("camera");
    let rate = clock(),
      frames = 0,
      previous = -1,
      hits = 0,
      drawing = false,
      latest = null,
      lastDraw = null;
    function draw() {
      drawing = false;
      if (signal.aborted || session !== live || !latest) return;
      const now = clock();
      if (lastDraw !== null && now - lastDraw > 0.21) viewer.interactive(2);
      lastDraw = now;
      viewer.pose(latest);
    }
    function receive({ sample, detected: flags }) {
      if (signal.aborted || session !== live) return;
      session.last = sample;
      detected(flags);
      const filtered = session.filter.step(sample, +ui.smooth.value / 100, +ui.gain.value / 100);
      latest = filtered;
      streamPose(filtered);
      if (!drawing) {
        drawing = true;
        requestAnimationFrame(draw);
      }
      hits += seen(sample) ? 1 : 0;
      frames++;
      if (clock() - rate >= 1) {
        ui.fps.textContent = hits ? Math.round(frames / (clock() - rate)) + " fps" : "Sin detección";
        frames = hits = 0;
        rate = clock();
      }
      const now = session.start + sample.t;
      if (mode === "record" && now >= session.from) {
        const t = now - session.from;
        if (t <= spec.maxSeconds) session.samples.push(compact({ ...sample, t }));
        ui.elapsed.textContent = stamp(t) + " / 02:00";
        if (t >= spec.maxSeconds) finishRecording();
      }
    }
    async function loop() {
      if (signal.aborted || session !== live) return;
      const now = clock();
      try {
        if (ui.source.readyState >= 2 && ui.source.currentTime !== previous) {
          previous = ui.source.currentTime;
          receive(await tracker.process(ui.source, names, now - session.start));
        }
        if (!signal.aborted) setTimeout(loop, Math.max(5, 32 - (clock() - now) * 1000));
      } catch (error) {
        if (!signal.aborted) {
          abort();
          signalError(error);
        }
      }
    }
    if (!tracker.begin(media.stream, names, session.start, receive, loop)) loop();
  } catch (error) {
    if (!signal.aborted) {
      abort();
      signalError(error);
    }
  }
}
ui.camera.onclick = () => enableCamera();
ui.devices.onchange = () => {
  const id = ui.devices.value;
  abort();
  enableCamera(id);
};
ui.neutral.onclick = () => {
  if (!live) return;
  if (!live.zero && !live.last?.f?.length) {
    message("Mira a la cámara hasta que el indicador de Cara se encienda.");
    return;
  }
  live.zero = live.zero ? null : live.last;
  live.filter.neutral(live.zero);
  ui.neutral.replaceChildren(icon("target"), live.zero ? "Quitar calibración" : "Calibrar rostro en reposo");
  message(live.zero ? "Postura neutra guardada para esta sesión." : "Calibración restablecida.");
};
ui.record.onclick = async () => {
  if (mode === "record") {
    finishRecording();
    return;
  }
  const session = live;
  if (mode !== "camera" || !(await mayReplace()) || live !== session || mode !== "camera") return;
  try {
    session.refine = ui.quality.checked;
    session.save = ui.saveVideo.checked;
    session.movie = session.save || session.refine ? movie(session.stream) : null;
    session.from = clock();
    session.samples = [];
    session.cutoff = setTimeout(() => {
      if (live === session && mode === "record") finishRecording();
    }, spec.maxSeconds * 1000);
    session.signal.addEventListener("abort", () => clearTimeout(session.cutoff), { once: true });
    setMode("record");
  } catch (error) {
    signalError(error);
  }
};
function finishRecording() {
  if (!live || mode !== "record") return;
  const session = live;
  const seconds = clock() - session.from;
  const recorder = session.movie;
  const captured = recorder?.finish();
  session.movie = null;
  clearMedia();
  try {
    const raw = pack(
      spec,
      session.samples,
      seconds,
      Math.max(1, Math.round(session.samples.length / seconds)),
    );
    showClip(raw, false, session.zero);
    dirty = true;
    message("Toma lista. La cámara se apagó.");
  } catch (error) {
    abort();
    signalError(error);
  }
  const current = original;
  if (captured)
    captured
      .then((blob) => {
        if (!blob.size) throw Error("No se pudo finalizar el vídeo.");
        if (session.save) save(blob, "Camara-Prisma." + recorder.extension);
        if (session.refine && mode === "ready" && original === current)
          processFile(blob, { base: session.zero });
      })
      .catch(signalError);
}

async function selectSegment(length, signal) {
  const { segment, preview, markIn, markOut, span } = ui;
  const total = Math.floor(length * 1000) / 1000;
  const setTime = (field, t) => {
    field.value = String(Math.round(clip(t, 0, total) * 1000) / 1000);
  };
  markOut.max = markIn.max = String(total);
  setTime(markIn, 0);
  setTime(markOut, Math.min(total, spec.maxSeconds));
  function update() {
    const start = markIn.valueAsNumber,
      end = markOut.valueAsNumber;
    const duration = Math.round((end - start) * 1000) / 1000;
    const valid =
      markIn.validity.valid && markOut.validity.valid && duration >= 0.09 && duration <= spec.maxSeconds;
    ui.useSegment.disabled = !valid;
    ui.selection.classList.toggle("problem", !valid);
    ui.selection.textContent = valid
      ? duration.toFixed(2).replace(".", ",") + " s seleccionados · Hasta 2 minutos por toma."
      : "Elige un intervalo de 0,09 a 120 segundos dentro del vídeo.";
    span.hidden = !valid;
    if (valid) {
      span.style.left = (100 * start) / total + "%";
      span.style.width = (100 * duration) / total + "%";
    }
  }
  function fromCursor(field) {
    preview.pause();
    setTime(field, preview.currentTime);
    if (
      field === markIn &&
      !(
        markOut.valueAsNumber > markIn.valueAsNumber &&
        markOut.valueAsNumber - markIn.valueAsNumber <= spec.maxSeconds
      )
    ) {
      setTime(markOut, markIn.valueAsNumber + spec.maxSeconds);
    }
    update();
  }
  ui.startHere.onclick = () => fromCursor(markIn);
  ui.endHere.onclick = () => fromCursor(markOut);
  for (const field of [markIn, markOut]) {
    field.oninput = update;
    field.onchange = () => {
      preview.pause();
      if (field.validity.valid && Number.isFinite(field.valueAsNumber))
        preview.currentTime = field.valueAsNumber;
    };
  }
  ui.pip.hidden = true;
  preview.src = ui.source.currentSrc;
  preview.muted = true;
  segment.returnValue = "";
  const close = () => segment.close("cancel");
  signal.throwIfAborted();
  update();
  try {
    signal.addEventListener("abort", close, { once: true });
    segment.showModal();
    await new Promise((resolve) => segment.addEventListener("close", resolve, { once: true }));
    signal.throwIfAborted();
    if (segment.returnValue !== "use" || ui.useSegment.disabled) return null;
    return {
      start: markIn.valueAsNumber,
      duration: Math.round((markOut.valueAsNumber - markIn.valueAsNumber) * 1000) / 1000,
    };
  } finally {
    signal.removeEventListener("abort", close);
    preview.pause();
    preview.removeAttribute("src");
    preview.load();
    if (!signal.aborted) ui.pip.hidden = false;
  }
}

async function processFile(file, recorded = null) {
  if (!file || mode !== "ready" || (!recorded && !(await mayReplace())) || mode !== "ready") return;
  if (!file.type.startsWith("video/") && !/\.(mp4|m4v|mov|webm|ogv|mkv)$/i.test(file.name)) {
    message("Elige un vídeo que tu navegador pueda reproducir.", true);
    return;
  }
  const signal = startBusy("Abriendo vídeo…", "process");
  try {
    const length = await openClip(ui.source, file, signal);
    const part = recorded
      ? { start: 0, duration: Math.min(length, spec.maxSeconds) }
      : await selectSegment(length, signal);
    if (!part) {
      abort();
      return;
    }
    const { start, duration } = part;
    ui.job.textContent = "Preparando seguimiento…";
    const names = enabled(),
      tracker = new Tracker(signal);
    await tracker.request(names);
    const fps = 24,
      count = Math.ceil(duration * fps);
    const samples = [],
      filter = smoother();
    filter.neutral(recorded?.base);
    let lastProgress = 0,
      firstSeen = null,
      paintAt = 0;
    for (let i = 0; i < count; i++) {
      signal.throwIfAborted();
      const t = Math.min(i / fps, duration - 0.001);
      await seek(ui.source, start + t, signal);
      const { sample, detected: flags } = await tracker.process(ui.source, names, t);
      signal.throwIfAborted();
      if (firstSeen === null && seen(sample)) firstSeen = t;
      samples.push(compact(sample));
      if (clock() - lastProgress > 0.07 || i === count - 1) {
        const ratio = (i + 1) / count;
        ui.progress.value = ratio;
        ui.job.textContent = "Analizando · " + Math.round(ratio * 100) + " %";
        detected(flags);
        lastProgress = clock();
        const smoothed = filter.step(sample, +ui.smooth.value / 100, +ui.gain.value / 100);
        if (clock() - paintAt > 0.35) {
          viewer.interactive(2);
          viewer.pose(smoothed);
          paintAt = clock();
        }
        streamPose(smoothed);
        await sleepFrame();
      }
    }
    signal.throwIfAborted();
    const raw = pack(spec, samples, duration, fps);
    clearMedia();
    showClip(raw, false, recorded?.base || null, firstSeen || 0);
    dirty = true;
    message("Análisis completo. Reproduce la toma para revisarla.");
  } catch (error) {
    if (!signal.aborted) {
      abort();
      signalError(error);
    }
  }
}
ui.upload.onclick = () => ui.file.click();
ui.file.onchange = () => {
  const file = ui.file.files[0];
  ui.file.value = "";
  processFile(file);
};
const drop = document.querySelector(".drop");
for (const e of ["dragover", "dragenter"])
  window.addEventListener(e, (event) => {
    event.preventDefault();
    if (mode === "ready" && event.dataTransfer.types.includes("Files")) drop.hidden = false;
  });
window.addEventListener("dragleave", (e) => {
  if (!e.relatedTarget) drop.hidden = true;
});
window.addEventListener("drop", (e) => {
  e.preventDefault();
  drop.hidden = true;
  processFile(e.dataTransfer.files[0]);
});
function serialize() {
  const data = JSON.stringify(take);
  if (data.length > spec.maxBytes) throw Error("La toma supera 16 MiB. Usa un fragmento más corto.");
  return data;
}
ui.send.onclick = async () => {
  if (mode !== "ready" || transfer || !bridge) return;
  transfer = true;
  ui.send.disabled = true;
  const current = take;
  try {
    const r = await fetch("/motion", {
      method: "POST",
      headers: auth,
      body: serialize(),
      signal: AbortSignal.timeout(30000),
    });
    if (!r.ok) throw Error("No se entregó la toma. Guarda el JSON para abrirlo en Prisma.");
    if (current === take) message("Enviada. Pulsa «Crear toma» en Actuación de Blender.");
  } catch (error) {
    signalError(error);
  } finally {
    transfer = false;
    ui.send.disabled = mode !== "ready";
  }
};
ui.export.onclick = () => {
  if (mode !== "ready") return;
  pause();
  document.querySelector("[data-file=film]").hidden =
    (!window.MediaRecorder || !ui.actor.captureStream) && (!window.VideoEncoder || !window.VideoFrame);
  document.querySelector("[data-file=csv]").disabled = !take.frames.some((f) => f.f.length);
  ui.formats.showModal();
};
for (const choice of all("[data-file]")) {
  choice.onclick = async () => {
    ui.formats.close();
    try {
      if (choice.dataset.file === "json") {
        save(new Blob([serialize()], { type: "application/json" }), "Toma.prisma.json");
        dirty = false;
      } else if (choice.dataset.file === "csv") {
        save(new Blob([liveLink(spec, take)], { type: "text/csv" }), "Toma.csv");
      } else {
        const signal = startBusy("Grabando a Lira…", "film");
        const before = position;
        let stream = null,
          record = null;
        try {
          go(0);
          await sleepFrame();
          signal.throwIfAborted();
          const output = await film(
            ui.actor,
            take.duration,
            (t, progress) => {
              go(t);
              ui.progress.value = progress;
              ui.job.textContent = "Renderizando · " + Math.round(progress * 100) + " %";
            },
            signal,
          );
          signal.throwIfAborted();
          if (output) {
            save(output, "Lira.webm");
            return;
          }
          if (!window.MediaRecorder || !ui.actor.captureStream) throw Error("Prueba a exportar en Chromium.");
          // Compatibility path for browsers without a supported WebCodecs encoder.
          stream = ui.actor.captureStream(24);
          record = movie(stream);
          const track = stream.getVideoTracks()[0];
          const from = clock();
          go(0);
          track.requestFrame?.();
          await sleepFrame();
          while (clock() - from < take.duration) {
            signal.throwIfAborted();
            const t = clock() - from;
            go(t);
            track.requestFrame?.();
            ui.progress.value = clip(t / take.duration);
            await sleepFrame();
          }
          signal.throwIfAborted();
          go(take.duration);
          track.requestFrame?.();
          await sleepFrame();
          await sleepFrame();
          const blob = await record.finish();
          if (!blob.size) throw Error("No se pudo grabar la vista.");
          signal.throwIfAborted();
          save(blob, "Lira." + record.extension);
        } finally {
          record?.finish().catch(() => {});
          stopMedia(stream);
          if (!signal.aborted) {
            setMode("ready");
            go(before);
            ctrl = null;
          }
        }
      }
    } catch (error) {
      signalError(error);
    }
  };
}

function leaving() {
  if (mode === "record") {
    finishRecording();
  } else if (live || mode === "start") abort();
  pause();
}
document.addEventListener("visibilitychange", () => {
  if (document.hidden && !share) leaving();
});
window.addEventListener("pagehide", () => {
  pause();
  clearMedia();
});
window.addEventListener("beforeunload", (event) => {
  if (dirty || mode === "record") {
    event.preventDefault();
    event.returnValue = true;
  }
});
sliders();
setMode("loading");
try {
  viewer = await createViewer(ui.actor, spec);
  ui.loading.hidden = true;
  showClip(greeting(spec), true, null, 1.35);
  syncSession();
} catch (error) {
  ui.loading.querySelector("span").textContent =
    "Se necesita WebGL 2 para mostrar a Lira. Revisa la aceleración gráfica.";
  signalError(error);
}
