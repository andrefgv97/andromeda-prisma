// SPDX-License-Identifier: GPL-3.0-or-later
import * as T from "./vendor/three/build/three.module.js";
import { GLTFLoader } from "./vendor/three/examples/jsm/loaders/GLTFLoader.js";
import { clip } from "./tracking.mjs";

const V = (...v) => new T.Vector3(...v),
  Q = () => new T.Quaternion();
const identity = Q(),
  up = V(0, 1, 0),
  right = V(1, 0, 0);
const pi = Math.PI,
  tau = pi * 2;

// Soft boxes for the enamel, metal and glass. Generated locally in linear HDR.
function softboxes() {
  const w = 256,
    h = 128,
    buf = new Float32Array(w * h * 4);
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const u = x / w,
        v = y / h;
      const panel = (a, b, c, d) => Math.exp(-(((u - a) / c) ** 8 + ((v - b) / d) ** 8));
      const key = panel(0.83, 0.68, 0.047, 0.151) * 4.1;
      const crown = panel(0.49, 0.89, 0.37, 0.042) * 3;
      const rim = panel(0.16, 0.59, 0.029, 0.17) * 6.5;
      const blue = panel(0.64, 0.58, 0.023, 0.129) * 2.7;
      const floor = 0.14 + 0.18 * v;
      const white = key + crown + floor;
      buf.set(
        [white + rim * 0.58, white + rim * 0.34 + blue * 0.5, white * 1.1 + rim + blue, 1],
        4 * (y * w + x),
      );
    }
  const t = new T.DataTexture(buf, w, h, T.RGBAFormat, T.FloatType);
  t.mapping = T.EquirectangularReflectionMapping;
  t.needsUpdate = true;
  return t;
}

function backdrop(w, h, full) {
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const g = canvas.getContext("2d");
  g.fillStyle = "#100e24";
  g.fillRect(0, 0, w, h);
  function light(x, y, r, a, b) {
    const grad = g.createRadialGradient(x, y, 0, x, y, r);
    grad.addColorStop(0, a);
    grad.addColorStop(1, b);
    g.fillStyle = grad;
    g.fillRect(0, 0, w, h);
  }
  const cx = w * 0.5,
    cy = h * (full ? 0.415 : 0.404),
    r = Math.min(w, h);
  light(0.41 * w, 0.49 * h, 0.74 * r, "#4a3594", "#33227a00");
  light(0.82 * w, 0.44 * h, 0.68 * r, "#24497caf", "#25206200");
  light(0.23 * w, 1.18 * h, 0.81 * r, "#59316a9f", "#33194c00");
  light(0.46 * w, 0.07 * h, 0.74 * r, "#30245f99", "#30245f00");
  let seed = 1571;
  const rand = () => (seed = Math.imul(seed, 16807) >>> 0) / 4294967296;
  function star(x, y, sz, c) {
    g.fillStyle = c;
    g.beginPath();
    for (let j = 0; j < 8; j++) {
      const a = (tau * j) / 8,
        rr = sz * (j % 2 ? 0.24 : 1);
      g.lineTo(x + rr * Math.cos(a) * 0.8, y + rr * Math.sin(a));
    }
    g.fill();
  }
  for (let i = 0; i < (w * h) / 1540; i++) {
    const x = w * rand(),
      y = h * rand(),
      f = rand();
    g.fillStyle = "rgba(202,216,255," + (0.15 + 0.7 * rand()) + ")";
    g.beginPath();
    g.arc(x, y, 0.36 + 1.24 * f ** 6, 0, tau);
    g.fill();
    if (i % 37 === 0) star(x, y, 2.9 + 4 * rand(), "#fffff0ad");
  }
  g.save();
  g.translate(cx, cy);
  for (let k = 0; k < 3; k++) {
    const rx = r * [0.52, 0.639, 0.448][k],
      ry = r * [0.271, 0.32, 0.445][k],
      rot = [-0.39, -0.39, 0.3][k];
    g.save();
    g.rotate(rot);
    g.strokeStyle = ["#c5b1ff48", "#b7a1ff27", "#d7cdff18"][k];
    g.lineWidth = Math.max(1, r / 840);
    g.beginPath();
    g.ellipse(0, 0, rx, ry, 0, 0, tau);
    g.stroke();
    if (k !== 2) {
      const param = [0.37, 2.98][k],
        x = Math.cos(param) * rx,
        y = Math.sin(param) * ry;
      g.translate(x, y);
      g.rotate(-rot);
      g.strokeStyle = "#e4d6ff57";
      g.beginPath();
      g.arc(0, 0, r * 0.016, 0, tau);
      g.stroke();
      star(0, 0, r * 0.012, k ? "#ffe4a7" : "#adf6ff");
    }
    g.restore();
  }
  g.restore();
  if (full) {
    g.save();
    g.translate(w / 2, h * 0.944);
    g.scale(1, 0.165);
    const shade = g.createRadialGradient(0, 0, 0, 0, 0, h * 0.25);
    shade.addColorStop(0, "#050411cc");
    shade.addColorStop(1, "#08061c00");
    g.fillStyle = shade;
    g.fillRect(-h / 2, -h / 2, h, h);
    g.restore();
  }
  const tex = new T.CanvasTexture(canvas);
  tex.colorSpace = T.SRGBColorSpace;
  return tex;
}

export async function createViewer(canvas, spec) {
  const scene = new T.Scene();
  const renderer = new T.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: false,
    powerPreference: "high-performance",
    preserveDrawingBuffer: true,
  });
  const originalRatio = Math.min(1.65, window.devicePixelRatio || 1);
  renderer.setPixelRatio(originalRatio);
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  scene.environment = softboxes();
  scene.environmentIntensity = 0.52;
  const cam = new T.OrthographicCamera(-3, 3, 3, -3, 0.1, 100);
  const turn = new T.Group();
  scene.add(turn);
  const [bind, gltf] = await Promise.all([
    fetch("bind.json").then((r) => r.json()),
    new GLTFLoader().loadAsync("Lira.glb"),
  ]);
  turn.add(gltf.scene);
  turn.updateMatrixWorld(true);
  const bones = [],
    faceParts = [],
    surfaces = [];
  const gl = renderer.getContext();
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  // No fingerprints are stored. Use a cheaper local shader on software rasterizers.
  const software =
    info &&
    /swiftshader|llvmpipe|software raster|softpipe/i.test(gl.getParameter(info.UNMASKED_RENDERER_WEBGL));
  const keys = Object.fromEntries(spec.face.map((key, i) => [key.toLowerCase(), i]));
  gltf.scene.traverse((obj) => {
    if (obj.isSkinnedMesh) {
      obj.frustumCulled = false;
      const mat = obj.material;
      const fast = new T.MeshPhongMaterial({
        color: mat.color,
        emissive: mat.emissive,
        emissiveIntensity: mat.emissiveIntensity,
        shininess: 35,
        specular: new T.Color(0.32, 0.29, 0.4),
        side: mat.side,
      });
      surfaces.push({ obj, mat, fast });
    }
    if (obj.morphTargetDictionary) {
      const entries = Object.entries(obj.morphTargetDictionary).map(([key, index]) => [
        keys[key.toLowerCase()],
        index,
      ]);
      faceParts.push({ obj, entries });
    }
  });
  for (const [name, setup] of Object.entries(bind)) {
    const bone = gltf.scene.getObjectByName(T.PropertyBinding.sanitizeNodeName(name));
    if (!bone?.isBone) throw Error("Falta el hueso " + name);
    const rest = bone.getWorldQuaternion(Q());
    bones.push({
      bone,
      name,
      parent: setup.parent,
      axis: V(...setup.axis),
      rest,
      inv: rest.clone().invert(),
      local: bone.quaternion.clone(),
    });
  }
  const light = (rgb, lux, x, y, z) => {
    const lamp = new T.DirectionalLight(rgb, lux);
    lamp.position.set(x, y, z);
    scene.add(lamp);
  };
  light(0xffefe7, 2.04, -4, 6, 4);
  light(0xb6dfff, 1.37, 4, 2, 2);
  light(0x9375ff, 3.12, -3, 1.5, -4);
  light(0xffd789, 1.98, 1, 4, -2);
  scene.add(new T.HemisphereLight(0xd0d3ff, 0x904079, 0.56));
  let scale = "medium",
    yaw = 0,
    pitch = 0,
    width = 0,
    height = 0,
    dirty = true;
  function draw() {
    if (!dirty) return;
    dirty = false;
    renderer.render(scene, cam);
  }
  function resize() {
    width = Math.max(canvas.clientWidth, 1);
    height = Math.max(canvas.clientHeight, 1);
    const ratio = width / height,
      full = scale === "full",
      face = scale === "face";
    const size = Math.max(full ? 5.49 : face ? 2.54 : 3.79, (full ? 4.29 : face ? 2.55 : 3.46) / ratio);
    const cy = full ? 2.47 : face ? 3.829 : 3.26;
    cam.top = size / 2;
    cam.bottom = -cam.top;
    cam.left = (-size * ratio) / 2;
    cam.right = -cam.left;
    cam.position.set(0, cy, 14);
    cam.lookAt(0, cy, 0);
    cam.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    scene.background?.dispose();
    scene.background = backdrop(Math.round(width * 1.36), Math.round(height * 1.36), full);
    turn.position.set(0, cy, 0);
    gltf.scene.position.set(0, -cy, 0);
    dirty = true;
    draw();
  }
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();
  function pose(frame) {
    const { h, b, f } = frame;
    const deltas = new Map();
    for (const node of bones) {
      const { name, bone, rest, inv, axis, parent, local } = node;
      const base = deltas.get(parent) || identity;
      let target = base;
      if (name === "Head" && h.length) {
        target = Q().setFromEuler(new T.Euler(-h[1], h[0], h[2], "YXZ"));
      } else if (name === "Spine" && b.Shoulders) {
        const x = V(...b.Shoulders).normalize();
        const y = b.Spine ? V(...b.Spine) : up.clone().applyQuaternion(base);
        const z = x.clone().cross(y);
        if (z.lengthSq() > 1e-6) {
          z.normalize();
          y.crossVectors(z, x);
          target = Q().setFromRotationMatrix(new T.Matrix4().makeBasis(x, y, z));
        }
      } else if (b[name]) {
        const source = (name === "Hips" ? right : axis).clone().applyQuaternion(base);
        target = Q()
          .setFromUnitVectors(source.normalize(), V(...b[name]).normalize())
          .multiply(base);
        const palm = b["Palm." + name.at(-1)];
        if (name.startsWith("Hand.") && palm) {
          const goal = V(...b[name]).normalize();
          const old = V(name.endsWith("L") ? 1 : -1, 0, 0)
            .applyQuaternion(target)
            .cross(goal);
          const next = V(...palm).cross(goal);
          if (old.lengthSq() > 1e-6 && next.lengthSq() > 1e-6) {
            const angle = Math.atan2(goal.dot(old.clone().cross(next)), old.dot(next));
            target.premultiply(Q().setFromAxisAngle(goal, angle));
          }
        }
      }
      deltas.set(name, target);
      bone.quaternion
        .copy(local)
        .multiply(inv)
        .multiply(base.clone().invert())
        .multiply(target)
        .multiply(rest)
        .normalize();
    }
    for (const { obj, entries } of faceParts) {
      for (const [idx, slot] of entries) obj.morphTargetInfluences[slot] = f[idx] || 0;
    }
    dirty = true;
    draw();
  }
  let drag = null;
  const orient = () => {
    turn.rotation.set(pitch, yaw, 0, "YXZ");
    dirty = true;
    draw();
  };
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    drag = { x: e.clientX, y: e.clientY, yaw, pitch };
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!drag) return;
    yaw = drag.yaw + (e.clientX - drag.x) * 0.009;
    pitch = clip(drag.pitch + (e.clientY - drag.y) * 0.006, -0.57, 0.57);
    orient();
  });
  canvas.addEventListener("lostpointercapture", () => {
    drag = null;
  });
  const reset = () => {
    pitch = yaw = 0;
    orient();
  };
  canvas.addEventListener("dblclick", reset);
  function interactive(level) {
    const low = level && (level === 2 || software);
    for (const { obj, mat, fast } of surfaces) obj.material = low ? fast : mat;
    const ratio =
      level === 0
        ? originalRatio
        : Math.min(originalRatio, Math.sqrt((low ? 120000 : 650000) / Math.max(1, width * height)));
    if (Math.abs(ratio - renderer.getPixelRatio()) > 0.02) renderer.setPixelRatio(ratio);
  }
  return {
    pose,
    reset,
    interactive,
    frame(next) {
      scale = next;
      resize();
    },
    dispose() {
      observer.disconnect();
      renderer.dispose();
    },
  };
}
