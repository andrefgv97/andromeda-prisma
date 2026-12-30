// SPDX-License-Identifier: GPL-3.0-or-later
// Camera lifecycle adapted for the browser from Mercury's mirror. See legal/Mercury-MIT.txt.
const aborted = () => new DOMException("Cancelado", "AbortError");
function timed(work, signal, message, timeout = 12000) {
  return new Promise((resolve, reject) => {
    let timer;
    const cancel = () => end(reject, aborted());
    function end(fn, value) {
      clearTimeout(timer);
      signal.removeEventListener("abort", cancel);
      fn(value);
    }
    signal.addEventListener("abort", cancel, { once: true });
    timer = setTimeout(() => end(reject, new Error(message)), timeout);
    work.then(
      (data) => end(resolve, data),
      (e) => end(reject, e),
    );
    if (signal.aborted) cancel();
  });
}

export function mediaEvent(video, event, signal) {
  function ready(fn, value) {
    video.removeEventListener(event, ok);
    video.removeEventListener("error", error);
    signal.removeEventListener("abort", cancel);
    fn(value);
  }
  let ok, error, cancel;
  return timed(
    new Promise((resolve, reject) => {
      ok = () => ready(resolve);
      cancel = () => ready(reject, aborted());
      error = () =>
        ready(reject, new Error("No se pudo decodificar este vídeo. Prueba con WebM o MP4 H.264."));
      video.addEventListener(event, ok, { once: true });
      video.addEventListener("error", error, { once: true });
      signal.addEventListener("abort", cancel, { once: true });
    }),
    signal,
    "El vídeo no entregó una imagen a tiempo.",
  );
}

export const stopMedia = (stream) => stream?.getTracks().forEach((track) => track.stop());

export async function camera(video, id, signal, lost) {
  if (!navigator.mediaDevices?.getUserMedia)
    throw Error("Se necesita un navegador con acceso a la cámara en localhost.");
  let stream = null,
    expired = false;
  const release = () => {
    expired = true;
    stopMedia(stream);
    if (video.srcObject === stream) video.srcObject = null;
  };
  signal.addEventListener("abort", release, { once: true });
  async function request(device) {
    const ask = navigator.mediaDevices.getUserMedia({
      video: {
        width: { ideal: 1280 },
        height: { ideal: 720 },
        frameRate: { ideal: 30 },
        ...(device ? { deviceId: { exact: device } } : {}),
      },
      audio: false,
    });
    ask.then(
      (feed) => {
        if (expired || signal.aborted) stopMedia(feed);
      },
      () => {},
    );
    return timed(ask, signal, "No se recibió el permiso de cámara. Vuelve a intentarlo.", 45000);
  }
  try {
    stream = await request(id);
    const list = (await navigator.mediaDevices.enumerateDevices().catch(() => [])).filter(
      (x) => x.kind === "videoinput" && x.deviceId,
    );
    const desktop = /desk view|vista cenital|vista del? escritorio/i;
    const standard = list.find((item) => !desktop.test(item.label));
    if (!id && desktop.test(stream.getVideoTracks()[0]?.label) && standard) {
      stopMedia(stream);
      stream = await request(standard.deviceId);
    }
    signal.throwIfAborted();
    const track = stream.getVideoTracks()[0];
    track.addEventListener(
      "ended",
      () => {
        if (!expired) {
          release();
          lost();
        }
      },
      { once: true },
    );
    const first = mediaEvent(video, "loadeddata", signal);
    video.srcObject = stream;
    await Promise.all([first, video.play()]);
    signal.throwIfAborted();
    return { stream, list, id: track.getSettings().deviceId };
  } catch (error) {
    release();
    if (error.name === "NotAllowedError")
      throw Error("El navegador no dio permiso para usar la cámara. Puedes abrir un vídeo.");
    if (error.name === "NotFoundError")
      throw Error("No encontré una cámara disponible. Prueba con un vídeo.");
    if (error.name === "NotReadableError")
      throw Error("La cámara está ocupada. Cierra la otra aplicación e inténtalo otra vez.");
    throw error;
  }
}

export async function openClip(video, file, signal) {
  const url = URL.createObjectURL(file);
  signal.addEventListener(
    "abort",
    () => {
      video.pause();
      video.removeAttribute("src");
      video.load();
      URL.revokeObjectURL(url);
    },
    { once: true },
  );
  const first = mediaEvent(video, "loadeddata", signal);
  video.src = url;
  await first;
  if (!Number.isFinite(video.duration)) {
    const seeked = mediaEvent(video, "seeked", signal);
    video.currentTime = 1e6;
    await seeked;
  }
  if (!Number.isFinite(video.duration) || video.duration < 0.09)
    throw Error("No se pudo leer la duración de este vídeo.");
  return video.duration;
}

export async function seek(video, t, signal) {
  if (Math.abs(video.currentTime - t) < 0.0001 && video.readyState >= 2) return;
  const done = mediaEvent(video, "seeked", signal);
  video.currentTime = t;
  await done;
}

export class Tracker {
  constructor(signal) {
    this.signal = signal;
    this.seq = 0;
    this.worker = new Worker("worker.mjs", { type: "module" });
    signal.addEventListener("abort", () => this.worker.terminate(), { once: true });
  }
  request(names, t = 0, bitmap = null) {
    this.signal.throwIfAborted();
    const id = ++this.seq;
    return timed(
      new Promise((resolve, reject) => {
        this.worker.onmessage = ({ data }) => {
          if (data.id !== id) return;
          if (data.error) reject(Error("El seguimiento falló. " + data.error));
          else resolve(data);
        };
        this.worker.onerror = (e) => reject(Error(e.message || "No se pudo iniciar el seguimiento local."));
        this.worker.postMessage({ names, t, bitmap, id }, bitmap ? [bitmap] : []);
      }),
      this.signal,
      "El detector local tardó demasiado. Elige menos partes del cuerpo.",
      45000,
    );
  }
  // Transfer frames, not the device or permission, to the worker. This keeps sampling
  // at the detector's speed even when software rendering is slower than capture.
  begin(stream, names, start, onFrame, fallback) {
    if (!globalThis.MediaStreamTrackProcessor) return false;
    try {
      const processor = new MediaStreamTrackProcessor({
        track: stream.getVideoTracks()[0],
        maxBufferSize: 1,
      });
      const id = ++this.seq;
      this.worker.onmessage = ({ data }) => {
        if (data.id !== id || this.signal.aborted) return;
        if (data.error || data.end) {
          fallback();
          return;
        }
        onFrame(data);
      };
      this.worker.postMessage(
        { id, stream: processor.readable, names, origin: performance.timeOrigin + start * 1000 },
        [processor.readable],
      );
      return true;
    } catch {
      return false;
    }
  }
  async process(video, names, t) {
    const scale = Math.min(1, 960 / Math.max(video.videoWidth, video.videoHeight));
    const bitmap = await createImageBitmap(video, {
      resizeWidth: Math.max(1, Math.round(video.videoWidth * scale)),
      resizeHeight: Math.max(1, Math.round(video.videoHeight * scale)),
      resizeQuality: "medium",
    });
    if (this.signal.aborted) {
      bitmap.close();
      throw aborted();
    }
    return this.request(names, t, bitmap);
  }
}

export function movie(stream) {
  if (!window.MediaRecorder)
    throw Error("Este navegador no permite grabar vídeo. Puedes guardar los gestos.");
  const mimeType = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/mp4"].find((k) =>
    MediaRecorder.isTypeSupported(k),
  );
  if (!mimeType) throw Error("No se encontró un codificador de vídeo.");
  const chunks = [];
  const recorder = new MediaRecorder(stream, { mimeType, videoBitsPerSecond: 4500000 });
  const done = new Promise((resolve, reject) => {
    recorder.ondataavailable = (e) => {
      if (e.data.size) chunks.push(e.data);
    };
    recorder.onerror = () => reject(Error("El navegador no pudo guardar el vídeo."));
    recorder.onstop = () => resolve(new Blob(chunks, { type: mimeType.split(";")[0] }));
  });
  done.catch(() => {});
  recorder.start(700);
  return {
    finish() {
      if (recorder.state !== "inactive") recorder.stop();
      return done;
    },
    extension: mimeType.includes("mp4") ? "mp4" : "webm",
  };
}
