// SPDX-License-Identifier: GPL-3.0-or-later
// No media or raw landmark arrays are returned to Blender.
import {
  FaceLandmarker,
  PoseLandmarker,
  HandLandmarker,
  FilesetResolver,
} from "./vendor/mp/vision_bundle.mjs";
import factory from "./vendor/mp/wasm/vision_wasm_module_internal.js";
import { frameFrom } from "./tracking.mjs";

const local = (rel) => new URL(rel, import.meta.url).href;
const getSpec = fetch(local("channels.json")).then((r) => r.json());
const configuration = FilesetResolver.forVisionTasks(local("vendor/mp/wasm"), true);
const engines = new Map();
const options = {
  face: [
    FaceLandmarker,
    "face_landmarker",
    { numFaces: 1, outputFaceBlendshapes: true, outputFacialTransformationMatrixes: true },
  ],
  body: [PoseLandmarker, "pose_landmarker_lite", { numPoses: 1, outputSegmentationMasks: false }],
  hands: [HandLandmarker, "hand_landmarker", { numHands: 2 }],
};

async function init(names) {
  for (const name of names) {
    if (engines.has(name)) continue;
    const [Task, model, opts] = options[name];
    // The loader consumes ModuleFactory when creating each graph. Reuse the cached ES module.
    self.ModuleFactory = factory;
    const task = await Task.createFromOptions(await configuration, {
      ...opts,
      runningMode: "VIDEO",
      baseOptions: { modelAssetPath: local("vendor/models/" + model + ".task"), delegate: "CPU" },
    });
    engines.set(name, task);
  }
}

let ms = 0;
let previousPose = null,
  previousHands = null,
  pass = 0;
async function detect(id, names, t, bitmap, realtime = false) {
  try {
    ms = Math.max(ms + 1, Math.round(t * 1000));
    const run = (name) => (names.includes(name) ? engines.get(name).detectForVideo(bitmap, ms) : null);
    const face = run("face");
    // On a live multi-part performance, stagger the two heavier estimators when
    // a complete pass would exceed the frame budget. Files use all detectors.
    const stagger = realtime && names.length === 3 && pass > 0 && slow;
    if (!stagger || pass % 2 === 0) previousPose = run("body");
    if (!stagger || pass % 2 === 1) previousHands = run("hands");
    const body = previousPose,
      hands = previousHands;
    pass++;
    const sample = frameFrom(await getSpec, t, face, body, hands);
    self.postMessage({
      id,
      sample,
      detected: [!!face?.faceLandmarks.length, !!body?.landmarks.length, hands?.landmarks.length || 0],
    });
  } finally {
    bitmap.close();
  }
}

let slow = false;
async function stream(data) {
  const reader = data.stream.getReader();
  let last = -1;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      const t = (performance.timeOrigin + performance.now() - data.origin) * 0.001;
      if (t - last < 0.031) {
        value.close();
        continue;
      }
      last = t;
      const start = performance.now();
      await detect(data.id, data.names, t, value, true);
      if (pass > 1 && performance.now() - start > 65) slow = true;
    }
    self.postMessage({ id: data.id, end: true });
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
self.onmessage = async ({ data }) => {
  const { id, bitmap, t, names } = data;
  try {
    if (data.stream) {
      await stream(data);
    } else if (bitmap) {
      await detect(id, names, t, bitmap);
    } else {
      await init(names);
      self.postMessage({ id, ready: true });
    }
  } catch (error) {
    self.postMessage({ id, error: String(error.message || error).slice(0, 240) });
  }
};
