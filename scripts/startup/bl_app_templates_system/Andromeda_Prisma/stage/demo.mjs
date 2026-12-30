// SPDX-License-Identifier: GPL-3.0-or-later
// A small, hand-keyed original performance. No camera, footage or network required.
import { clip, unit, pack } from "./tracking.mjs";

export function greeting(spec) {
  const frames = [];
  const ease = (x) => {
    const u = clip(x);
    return u * u * (3 - 2 * u);
  };
  for (let i = 0; i <= 144; i++) {
    const t = i / 24;
    const raise = ease((t - 0.12) / 0.78) * (1 - ease((t - 3.32) / 0.91));
    const swing = Math.sin((t - 0.88) * 5.87) * ease((t - 0.73) / 0.35) * (1 - ease((t - 3) / 0.55));
    const wink = (center, span = 0.085) => Math.exp(-(((t - center) / span) ** 2));
    const bow = wink(4.64, 0.42);
    const grin = raise * (0.57 + 0.15 * Math.sin(4 * t));
    const facial = {
      EyeBlinkLeft: wink(0.43) + wink(2.52, 0.117) + wink(4.6),
      EyeBlinkRight: wink(0.43) + wink(4.6),
      BrowOuterUpLeft: 0.1 + 0.31 * raise,
      BrowOuterUpRight: 0.09 + 0.38 * grin,
      MouthSmileLeft: grin,
      MouthSmileRight: 0.94 * grin,
      BrowInnerUp: bow * 0.39,
      JawOpen: raise * (0.17 + 0.093 * Math.sin(5 * t)) + 0.17 * bow,
      EyeLookOutLeft: 0.32 * wink(1, 0.46),
      EyeLookInRight: 0.29 * wink(1, 0.46),
    };
    const f = spec.face.map((name) => clip(facial[name] || 0));
    const h = [
      0.174 * raise + 0.09 * bow,
      -0.24 * bow + 0.058 * raise,
      -0.107 * raise + 0.045 * raise * swing,
    ];
    const elbow = -1.206 + 1.007 * raise;
    const wrist = -1.348 + raise * (2.78 + 0.293 * swing);
    const hand = wrist + 0.14 * swing;
    const polar = (angle, depth) => unit([Math.cos(angle), Math.sin(angle), depth]);
    const b = {
      Hips: [1, 0, 0],
      Shoulders: unit([1, 0.063 * raise, 0.119 * raise]),
      Spine: unit([-0.04 * raise, 1, 0.394 * bow]),
      "UpperArm.L": polar(elbow, -0.065 - 0.09 * raise),
      "LowerArm.L": polar(wrist, 0.28 + 0.192 * raise),
      "Hand.L": polar(hand, 0.16),
      "Palm.L": polar(hand + Math.PI / 2, 0),
      "UpperArm.R": unit([-0.36 - 0.06 * raise, -1, -0.04]),
      "LowerArm.R": unit([-0.2, -1, 0.27 + 0.12 * raise]),
      "Hand.R": unit([-0.05, -1, 0.12]),
    };
    for (const [i, name] of ["Thumb", "Index", "Middle", "Ring", "Little"].entries()) {
      for (let j = 1; j <= 3; j++) {
        const spread = [0.66, 0.268, 0.022, -0.236, -0.416][i] * raise;
        b[name + j + ".L"] = polar(hand - spread, 0.16 + (i === 0 ? 0.28 : 0) + j * 0.045);
      }
    }
    frames.push({ t, f, h, b });
  }
  return pack(spec, frames, 6, 24);
}
