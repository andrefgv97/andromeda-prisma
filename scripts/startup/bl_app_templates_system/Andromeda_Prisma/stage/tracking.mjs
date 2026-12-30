// SPDX-License-Identifier: GPL-3.0-or-later
// Camera space uses +X to the actor's left, +Y up and +Z toward the viewer.
export const clip = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
export const unit = (v) => {
  const n = Math.hypot(...v);
  return n > 1e-7 && Number.isFinite(n) ? v.map((x) => x / n) : null;
};
const xyz = (p) => [p.x, -p.y, -p.z];
const between = (a, b) => unit(b.map((x, k) => x - a[k]));
const middle = (a, b) => a.map((v, k) => (v + b[k]) / 2);

export function angles(matrix) {
  const m = matrix.data;
  // MediaPipe uses OpenGL, column-major. Decompose rotations in yaw, pitch, roll order.
  const pitch = Math.asin(clip(m[9], -1, 1));
  return [Math.atan2(m[8], m[10]), pitch, Math.atan2(m[1], m[5])];
}

export function frameFrom(spec, t, face, body, hands) {
  const frame = { t, f: [], h: [], b: {} };
  const coefficients = face?.faceBlendshapes?.[0]?.categories;
  if (coefficients?.length) {
    const values = new Map(
      coefficients.map(({ categoryName, score }) => [categoryName.toLowerCase(), clip(score)]),
    );
    frame.f = spec.face.map((k) => values.get(k.toLowerCase()) || 0);
    const matrix = face.facialTransformationMatrixes?.[0];
    if (matrix) frame.h = angles(matrix);
  }
  const sides = ["L", "R"],
    joints = frame.b,
    world = body?.worldLandmarks?.[0],
    flat = body?.landmarks?.[0];
  const put = (key, dir) => {
    if (dir) joints[key] = dir;
  };
  const visible = (i) =>
    flat?.[i] &&
    (flat[i].visibility ?? 1) > 0.55 &&
    flat[i].x > -0.06 &&
    flat[i].x < 1.06 &&
    flat[i].y > -0.08 &&
    flat[i].y < 1.08;
  if (world && flat) {
    const pts = world.map(xyz);
    const link = (name, i, j) => {
      if (visible(i) && visible(j)) put(name, between(pts[i], pts[j]));
    };
    link("Shoulders", 12, 11);
    link("Hips", 24, 23);
    if (joints.Hips && joints.Shoulders) {
      put("Spine", between(middle(pts[23], pts[24]), middle(pts[11], pts[12])));
    }
    for (let s = 0; s < 2; s++) {
      for (const [name, a, b] of [
        ["UpperArm", 11, 13],
        ["LowerArm", 13, 15],
        ["UpperLeg", 23, 25],
        ["LowerLeg", 25, 27],
        ["Foot", 27, 31],
      ]) {
        link(name + "." + sides[s], a + s, b + s);
      }
    }
  }
  // Pair hands to *visible* pose wrists first, then use the unmirrored handedness label.
  const used = new Set();
  const matches = (hands?.landmarks || [])
    .map((points, k) => {
      const scores = [15, 16].map((i) =>
        visible(i) ? Math.hypot(flat[i].x - points[0].x, flat[i].y - points[0].y) : Infinity,
      );
      const label = hands.handedness?.[k]?.[0]?.categoryName;
      const distance = Math.min(...scores);
      const side =
        distance < 0.23 ? scores.indexOf(distance) : label ? +(label === "Left") : +(points[0].x < 0.5);
      return { side, distance, k };
    })
    .sort((a, b) => a.distance - b.distance);
  for (const { side, k } of matches) {
    if (used.has(side)) continue;
    used.add(side);
    const pts = hands.worldLandmarks?.[k]?.map(xyz);
    if (!pts) continue;
    const suffix = "." + sides[side];
    put("Hand" + suffix, between(pts[0], pts[9]));
    put("Palm" + suffix, between(pts[5], pts[17]));
    // If the elbow drifts off-screen, solve a short two-link reach to the visible hand.
    if (!joints["LowerArm" + suffix] && visible(11) && visible(12)) {
      const a = flat[11 + side],
        w = hands.landmarks[k][0];
      const width = Math.max(0.08, Math.hypot(flat[11].x - flat[12].x, flat[11].y - flat[12].y));
      const dx = (w.x - a.x) / width,
        dy = (a.y - w.y) / width,
        d = clip(Math.hypot(dx, dy), 0.12, 1.12);
      const bend = Math.acos(clip(d / 1.14, -1, 1)),
        angle = Math.atan2(dy, dx),
        sign = side === 0 ? 1 : -1;
      const arm = angle - sign * bend,
        forearm = angle + sign * bend;
      put("UpperArm" + suffix, unit([Math.cos(arm), Math.sin(arm), 0.035]));
      put("LowerArm" + suffix, unit([Math.cos(forearm), Math.sin(forearm), 0.4]));
    }
    for (const [f, name] of ["Thumb", "Index", "Middle", "Ring", "Little"].entries()) {
      for (let j = 1; j <= 3; j++) {
        const index = 4 * f + j;
        put(name + j + suffix, between(pts[index], pts[index + 1]));
      }
    }
  }
  return frame;
}

const mix = (a, b, alpha) => a.map((x, i) => x + (b[i] - x) * alpha);
export const absent = (t) => ({ t, f: [], h: [], b: {} });
export const seen = (x) => x.f.length > 0 || x.h.length > 0 || Object.keys(x.b).length > 0;

// Time-based adaptive low pass, following the local "mimo" idea of Mercury's mirror.
// Single-frame dropouts do not throw limbs to their rest positions.
export function smoother() {
  let last = absent(-1),
    valid = new Map(),
    zero = null;
  function step(raw, amount = 0.48, strength = 1) {
    const { t } = raw;
    if (t < last.t || t - last.t > 0.6) {
      last = absent(-1);
      valid.clear();
    }
    const dt = clip(t - last.t, 0.002, 0.3);
    const damp = (name, old, target, fast = false) => {
      if (!target?.length) return t - (valid.get(name) ?? -2) < 0.19 ? old : undefined;
      valid.set(name, t);
      if (!old?.length || amount <= 0.001) return target;
      const distance = Math.max(...old.map((v, k) => Math.abs(v - target[k])));
      const response = 1.55 + 19 * (1 - amount) ** 2 + (fast ? 9 : 0) + Math.min(12, (distance / dt) * 0.72);
      return mix(old, target, 1 - Math.exp(-2 * Math.PI * response * dt));
    };
    const out = absent(t);
    const facial = raw.f.map((x, i) => {
      const base = zero?.f?.[i] || 0;
      return clip(((x - base) * strength) / Math.max(0.35, 1 - base));
    });
    out.f = damp("face", last.f, facial, true) || [];
    out.h =
      damp(
        "head",
        last.h,
        raw.h.map((v, i) => clip(v - (zero?.h?.[i] || 0), -2, 2)),
      ) || [];
    const keys = new Set([...Object.keys(raw.b), ...Object.keys(last.b)]);
    for (const name of keys) {
      const d = damp(name, last.b[name], raw.b[name]);
      if (d) out.b[name] = unit(d) || raw.b[name] || last.b[name];
    }
    last = out;
    return out;
  }
  return {
    step,
    neutral(frame = null) {
      zero = frame;
      last = absent(-1);
      valid.clear();
    },
  };
}

export const round = (x) => Math.round(x * 1e5) / 1e5;
export function compact(x) {
  return {
    t: round(x.t),
    f: x.f.map(round),
    h: x.h.map(round),
    b: Object.fromEntries(Object.entries(x.b).map(([k, d]) => [k, d.map(round)])),
  };
}
export function pack(spec, raw, end, fps) {
  const frames = [];
  for (const x of raw) {
    const sample = compact(x);
    if (sample.t > (frames.at(-1)?.t ?? -1) && sample.t <= spec.maxSeconds && frames.length < spec.maxSamples)
      frames.push(sample);
  }
  if (frames.filter(seen).length < 2)
    throw Error("No encontré una actuación. Acércate a la cámara o prueba otro vídeo.");
  const duration = round(clip(Math.max(end, frames.at(-1).t), 0.001, spec.maxSeconds));
  return { format: spec.format, fps: clip(fps, 1, 60), duration, frames };
}
export function sampleAt(take, t) {
  const a = take.frames;
  let lo = 0,
    hi = a.length - 1;
  while (lo < hi) {
    const m = (lo + hi) >> 1;
    if (a[m].t < t) lo = m + 1;
    else hi = m;
  }
  const b = a[lo],
    p = a[Math.max(0, lo - 1)];
  if (b.t <= p.t) return b;
  const r = clip((t - p.t) / (b.t - p.t)),
    out = absent(t);
  const lerp = (x, y) => (x?.length && y?.length ? mix(x, y, r) : r < 0.5 ? x : y);
  out.f = lerp(p.f, b.f);
  out.h = lerp(p.h, b.h);
  for (const name of new Set([...Object.keys(p.b), ...Object.keys(b.b)])) {
    const d = lerp(p.b[name], b.b[name]);
    if (d) out.b[name] = unit(d) || b.b[name] || p.b[name];
  }
  return out;
}

export function liveLink(spec, take) {
  const columns = [...spec.face, ...spec.axes];
  const lines = [["Timecode", "BlendShapeCount", ...columns].join(",")];
  const pad = (n) => String(n).padStart(2, "0");
  for (let k = 0; k <= Math.round(take.duration * 60); k++) {
    const current = sampleAt(take, k / 60);
    const face = Object.fromEntries(spec.face.map((name, i) => [name, current.f[i] || 0]));
    const head = current.h.length ? current.h : [0, 0, 0];
    const eyes = ["Left", "Right"].flatMap((s) => [
      ((face["EyeLookIn" + s] - face["EyeLookOut" + s]) * (s === "Left" ? 1 : -1)) / 1.78,
      (face["EyeLookDown" + s] - face["EyeLookUp" + s]) / 1.64,
      0,
    ]);
    const tc =
      ["00", pad(Math.floor(k / 3600)), pad(Math.floor(k / 60) % 60), pad(k % 60)].join(":") + ".000";
    lines.push(
      [tc, columns.length, ...[...Object.values(face), ...head, ...eyes].map((n) => n.toFixed(6))].join(","),
    );
  }
  return lines.join("\n") + "\n";
}
