// SPDX-License-Identifier: GPL-3.0-or-later
// A small WebM writer for a single VP8/VP9 video track. No recording of the camera,
// audio, logs or source filenames. Clusters start on a keyframe for seeking.
const bytes = (number, width = 1) => {
  if (!Number.isSafeInteger(number) || number < 0) throw Error("Tamaño de vídeo no válido.");
  while (number >= 2 ** (8 * width)) width++;
  const result = new Uint8Array(width);
  for (let i = width - 1; i >= 0; i--) {
    result[i] = number % 256;
    number = Math.floor(number / 256);
  }
  return result;
};

function size(n) {
  let places = 1;
  while (n >= 2 ** (7 * places) - 1) places++;
  const result = bytes(n, places);
  result[0] |= 1 << (8 - places);
  return result;
}
function element(id, ...payload) {
  const body = new Blob(payload);
  return new Blob([bytes(id), size(body.size), body]);
}
const uint = (id, n) => element(id, bytes(n));
function float64(n) {
  const out = new ArrayBuffer(8);
  new DataView(out).setFloat64(0, n);
  return out;
}

export function webm(frames, { width, height, codec, fps, duration }) {
  const header = element(
    0x1a45dfa3,
    uint(0x4286, 1),
    uint(0x42f7, 1),
    uint(0x42f2, 4),
    uint(0x42f3, 8),
    element(0x4282, "webm"),
    uint(0x4287, 4),
    uint(0x4285, 2),
  );
  const info = element(
    0x1549a966,
    uint(0x2ad7b1, 1000000),
    element(0x4d80, "Andromeda Prisma"),
    element(0x5741, "Andromeda Prisma"),
    element(0x4489, float64(duration * 1000)),
  );
  const track = element(
    0x1654ae6b,
    element(
      0xae,
      uint(0xd7, 1),
      uint(0x73c5, 1),
      uint(0x83, 1),
      uint(0x9c, 0),
      element(0x86, codec === "vp8" ? "V_VP8" : "V_VP9"),
      uint(0x23e383, Math.round(1e9 / fps)),
      element(0xe0, uint(0xb0, width), uint(0xba, height)),
    ),
  );
  const clusters = [],
    cues = [];
  let start = -1,
    last = -1,
    blocks = [],
    offset = info.size + track.size;
  function finish() {
    if (!blocks.length) return;
    const cluster = element(0x1f43b675, uint(0xe7, start), ...blocks);
    cues.push(element(0xbb, uint(0xb3, start), element(0xb7, uint(0xf7, 1), uint(0xf1, offset))));
    clusters.push(cluster);
    offset += cluster.size;
    blocks = [];
  }
  if (!frames.length || !frames[0].key) throw Error("El codificador no entregó el primer fotograma.");
  for (const { t, key, data } of frames) {
    if (key) {
      finish();
      start = t;
    }
    if (t <= last || t - start > 32767) throw Error("La secuencia de vídeo está incompleta.");
    last = t;
    blocks.push(element(0xa3, bytes(0x81), bytes(t - start, 2), bytes(key ? 0x80 : 0), data));
  }
  finish();
  const segment = element(0x18538067, info, track, ...clusters, element(0x1c53bb6b, ...cues));
  return new Blob([header, segment], { type: "video/webm" });
}

// Encode the 3D canvas at explicit timestamps even if rendering falls below real time.
export async function film(canvas, duration, render, signal) {
  if (!globalThis.VideoEncoder || !globalThis.VideoFrame) return null;
  const fps = 24,
    count = Math.ceil(fps * duration - 1e-7);
  const ratio = Math.min(1, 1920 / Math.max(canvas.width, canvas.height));
  const even = (n) => Math.max(2, 2 * Math.floor((n * ratio) / 2));
  const width = even(canvas.width),
    height = even(canvas.height);
  const frames = [];
  let setting = null,
    error;
  for (const codec of ["vp8", "vp09.00.40.08"]) {
    const config = {
      codec,
      width,
      height,
      framerate: fps,
      bitrate: 4200000,
      latencyMode: "realtime",
      hardwareAcceleration: "no-preference",
    };
    try {
      if ((await VideoEncoder.isConfigSupported(config)).supported) {
        setting = config;
        break;
      }
    } catch {}
  }
  if (!setting) return null;
  // Pin dimensions even if the window changes during export.
  const surface = document.createElement("canvas");
  surface.width = width;
  surface.height = height;
  const ctx = surface.getContext("2d", { alpha: false });
  const encoder = new VideoEncoder({
    output(chunk) {
      const data = new Uint8Array(chunk.byteLength);
      chunk.copyTo(data);
      frames.push({ t: Math.round(chunk.timestamp / 1000), key: chunk.type === "key", data });
    },
    error(reason) {
      error = reason;
    },
  });
  try {
    encoder.configure(setting);
    for (let i = 0; i < count; i++) {
      signal.throwIfAborted();
      if (error) throw error;
      render(i / fps, (i + 1) / count);
      ctx.drawImage(canvas, 0, 0, width, height);
      const timestamp = Math.round((1e6 * i) / fps);
      const next = Math.round(1e6 * Math.min(duration, (i + 1) / fps));
      const frame = new VideoFrame(surface, { timestamp, duration: Math.max(1, next - timestamp) });
      try {
        encoder.encode(frame, { keyFrame: i % (fps * 2) === 0 });
      } finally {
        frame.close();
      }
      if (encoder.encodeQueueSize > 5) await encoder.flush();
      await new Promise((resolve) => setTimeout(resolve, 0));
    }
    await encoder.flush();
    signal.throwIfAborted();
    if (frames.length !== count) throw Error("El codificador omitió fotogramas. Prueba un encuadre menor.");
    return webm(frames, { width, height, codec: setting.codec, fps, duration });
  } finally {
    if (encoder.state !== "closed") encoder.close();
  }
}
