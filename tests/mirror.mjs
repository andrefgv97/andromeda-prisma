// SPDX-License-Identifier: GPL-3.0-or-later
// Optional interoperability test. Supply a trusted local copy of the Mercury Espejo module.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const { enCSV, COLUMNAS } = await import(pathToFileURL(process.argv[2]));
const spec = JSON.parse(
  readFileSync(
    new URL(
      "../scripts/startup/bl_app_templates_system/Andromeda_Prisma/stage/channels.json",
      import.meta.url,
    ),
  ),
);
assert.deepEqual(COLUMNAS, [...spec.face, ...spec.axes]);
const G = { parpadeo: 0, abre: 1, sonrie: 2, alza: 3 };
const cuadros = Array.from({ length: 13 }, (_, k) => {
  const a = 1 - Math.abs(k - 6) / 6;
  return {
    t: k / 12,
    d: [a, 0.8 * a, 0.72 * a, 0],
    i: [0, 0.8 * a, 0, a],
    giro: [0.18 * a, -0.3 * a, -0.12 * a],
    mira: [0.1 * a, 0],
    mueve: [0, 0],
    lengua: [0, 0, 0],
  };
});
const csv = enCSV({ cuadros, dura: 1 }, G, 4);
assert.equal(csv.trim().split("\n").length, 62);
process.stdout.write(csv);
