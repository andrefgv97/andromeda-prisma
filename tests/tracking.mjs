// SPDX-License-Identifier: GPL-3.0-or-later
// Procedural fixtures only. No images, model weights or browser required.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { greeting } from "../scripts/startup/bl_app_templates_system/Andromeda_Prisma/stage/demo.mjs";
import {
  absent,
  angles,
  frameFrom,
  liveLink,
  pack,
  sampleAt,
  seen,
  smoother,
  unit,
} from "../scripts/startup/bl_app_templates_system/Andromeda_Prisma/stage/tracking.mjs";

const spec = JSON.parse(
  readFileSync(
    new URL(
      "../scripts/startup/bl_app_templates_system/Andromeda_Prisma/stage/channels.json",
      import.meta.url,
    ),
    "utf8",
  ),
);
const near = (value, expected) => assert.ok(Math.abs(value - expected) < 1e-4, [value, expected].join(" ≠ "));
function vector(actual, expected) {
  assert.equal(actual.length, expected.length);
  expected.forEach((x, i) => near(actual[i], x));
}
const demo = greeting(spec);
assert.equal(demo.frames.length, 145);
assert.equal(demo.format, "prisma.performance/1");
assert.equal(demo.duration, 6);
const active = sampleAt(demo, 1.36);
assert.ok(active.f[spec.face.indexOf("MouthSmileLeft")] > 0.3);
assert.ok(active.b["LowerArm.L"][1] > 0.7);
for (const f of demo.frames) {
  assert.equal(f.f.length, 52);
  assert.equal(f.h.length, 3);
  for (const [name, dir] of Object.entries(f.b)) {
    assert.ok(spec.body.includes(name));
    near(Math.hypot(...dir), 1);
  }
}
const csv = liveLink(spec, demo).trim().split("\n");
assert.equal(csv.length, 362);
assert.deepEqual(csv[0].split(","), ["Timecode", "BlendShapeCount", ...spec.face, ...spec.axes]);
assert.ok(csv[1].startsWith("00:00:00:00.000,61,"));
assert.ok(csv.at(-1).startsWith("00:00:06:00.000,61,"));
assert.equal(csv.filter((x) => /NaN|undefined|Infinity/.test(x)).length, 0);
assert.equal(unit([0, 0, 0]), null);
assert.equal(seen(frameFrom(spec, 0, null, null, null)), false);
assert.throws(() => pack(spec, [absent(0), absent(1)], 1, 24));
const motion = (t, dir) => ({ ...absent(t), b: { "Hand.L": dir } });
const start = motion(0, [1, 0, 0]),
  end = motion(1, [-1, 0, 0]);
const take = pack(spec, [start, start, end, motion(121, [1, 0, 0])], 121, 72);
assert.equal(take.frames.length, 2);
assert.equal(take.duration, 120);
assert.equal(take.fps, 60);
near(Math.hypot(...sampleAt(take, 0.5).b["Hand.L"]), 1);

const matrix = { data: [0, 0, -1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 1] };
vector(angles(matrix), [Math.PI / 2, 0, 0]);
const face = {
  facialTransformationMatrixes: [matrix],
  faceBlendshapes: [
    {
      categories: [
        { categoryName: "jawOpen", score: 0.6 },
        { categoryName: "eyeBlinkRight", score: 1.1 },
        { categoryName: "_neutral", score: 0.5 },
      ],
    },
  ],
};
const point = (x = 0.5, y = 0.5, z = 0, visibility = 1) => ({ x, y, z, visibility });
const joints = Array.from({ length: 33 }, () => point(0.5, 0.5, 0, 0));
joints[11] = point(0.6, 0.4);
joints[12] = point(0.4, 0.4);
joints[23] = point(0.56, 0.6);
joints[24] = point(0.44, 0.6);
joints[13] = point(0.8, 0.5);
joints[15] = point(0.8, 0.25);
const body = { landmarks: [joints], worldLandmarks: [joints] };
const palm = Array.from({ length: 21 }, (_, i) => point(0.8 + i * 0.001, 0.25 - i * 0.007));
const hands = { landmarks: [palm], worldLandmarks: [palm], handedness: [[{ categoryName: "Left" }]] };
const sample = frameFrom(spec, 0, face, body, hands);
near(sample.f[spec.face.indexOf("JawOpen")], 0.6);
near(sample.f[spec.face.indexOf("EyeBlinkRight")], 1);
vector(sample.h, [Math.PI / 2, 0, 0]);
vector(sample.b.Spine, [0, 1, 0]);
vector(sample.b.Shoulders, [1, 0, 0]);
vector(sample.b["LowerArm.L"], [0, 1, 0]);
assert.ok(sample.b["Index3.L"] && !sample.b["Index3.R"]);
joints[13].visibility = 0.02;
assert.equal(frameFrom(spec, 0, null, body, null).b["LowerArm.L"], undefined);
const reach = frameFrom(spec, 0, null, body, hands);
near(Math.hypot(...reach.b["LowerArm.L"]), 1);
assert.ok(frameFrom(spec, 0, null, null, hands).b["Hand.R"]);
const filter = smoother();
filter.step(sample);
assert.ok(seen(filter.step(absent(0.1))));
assert.ok(!seen(filter.step(absent(0.25))));
filter.neutral(sample);
const rest = filter.step(sample);
assert.ok(rest.f.every((v) => v === 0));
vector(rest.h, [0, 0, 0]);
assert.ok(!seen(filter.step(absent(2))));
console.log("PRISMA TRACKING OK", demo.frames.length, "samples", csv.length - 1, "CSV rows");
