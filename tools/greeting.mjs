// SPDX-License-Identifier: GPL-3.0-or-later
// Regenerate the artist-authored example with the monitor's default smoothing.
import { readFileSync } from "node:fs";
import { greeting } from "../scripts/startup/bl_app_templates_system/Andromeda_Prisma/stage/demo.mjs";
import {
  smoother,
  pack,
} from "../scripts/startup/bl_app_templates_system/Andromeda_Prisma/stage/tracking.mjs";
const source = new URL(
  "../scripts/startup/bl_app_templates_system/Andromeda_Prisma/stage/channels.json",
  import.meta.url,
);
const spec = JSON.parse(readFileSync(source, "utf8"));
const clip = greeting(spec);
const filter = smoother();
const frames = clip.frames.map((x) => filter.step(x, 0.45, 1));
process.stdout.write(JSON.stringify(pack(spec, frames, clip.duration, clip.fps)) + "\n");
