// SPDX-License-Identifier: GPL-3.0-or-later
const lines = {
  lock: "M6 10h12v10H6z M8 10V7a4 4 0 0 1 8 0v3m-4 4v2",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 4 2.8q-1 .4-1 2 M12 17v.3",
  center: "M3 9V4h5m8 0h5v5m0 6v5h-5m-8 0H3v-5 M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0",
  expand: "M3 9V3h6m6 0h6v6m0 6v6h-6M9 21H3v-6",
  mirror: "M12 3v18 M8.5 5 2 18h6.5zm7 0L22 18h-6.5z",
  camera: "M2 6.5Q2 5 4 5h10q2 0 2 2v10q0 2-2 2H4q-2 0-2-2zm14 4L22 7v10l-6-3.5",
  cameraOff: "M3 3l18 18M2 7v10q0 2 2 2h10m2-7V7q0-2-2-2h-4m6 5 6-3v10",
  upload: "M12 16V3m-5 5 5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5",
  download: "M12 3v13m-5-5 5 5 5-5M4 16v3q0 2 2 2h12q2 0 2-2v-3",
  face: "M20 11c0 6-4 10-8 10s-8-4-8-10q0-8 8-8t8 8 M8.5 10v1m7-1v1m-6 4q2.5 2 5 0",
  body: "M15 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0M3 8l9 3 9-3m-9 3v4l-5 7m5-7 5 7",
  hand: "M7 13V5.5q0-3 3-1V12m0-6V3.5q1.5-3 3 0V12m0-6q1.5-3 3-.4v7m0-4q1.7-3 3 0v7c0 8-9 8-12 4l-4-6q-1-3 2-2l2 2",
  reset: "M4 10a8 8 0 1 1 2 8 M4 4v6h6",
  wave: "M2 10v4m4-8v12m4-15v18m4-14v10m4-12v14m4-9v4",
  spark: "M11 3Q10 11 3 12q7 1 8 9 1-8 8-9-7-1-8-9M20 2v5m-2.5-2.5h5",
  trash: "M3 6h18m-15 0 1 14h10l1-14M9 6V3h6v3m-5 4v6m4-6v6",
  play: "M7 4.5 20 12 7 19.5Z",
  pause: "M6 5h4v14H6zM14 5h4v14h-4z",
  loop: "M8 3 4 7l4 4M4 7h11a6 6 0 0 1 6 6m-5 0 4 4-4 4m4-4H9a6 6 0 0 1-6-6",
  record: "M19 12a7 7 0 1 1-14 0 7 7 0 1 1 14 0",
  stop: "M5 5h14v14H5z",
  shield: "M12 2 4 5v6q0 7 8 11 8-4 8-11V5zm-3 10 2 2 4-5",
  send: "M3 4 22 12 3 20l2.5-8Zm3 8h10",
  target: "M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0M12 1v5m0 12v5M1 12h5m12 0h5m-9 0a2 2 0 1 0-4 0 2 2 0 1 0 4 0",
  chevron: "m6 9 6 6 6-6",
  close: "M5 5l14 14M19 5 5 19",
  prism: "M12 2 2 17l10 5 10-5-10-15v20M2 17l10-4 10 4",
  film: "M3 4h18v16H3zM7 4v16M17 4v16M3 9h4m10 0h4M3 15h4m10 0h4",
};
export function icon(name) {
  const ns = "http://www.w3.org/2000/svg",
    svg = document.createElementNS(ns, "svg"),
    path = document.createElementNS(ns, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", lines[name]);
  svg.append(path);
  return svg;
}
for (const item of document.querySelectorAll("[data-i]")) item.replaceWith(icon(item.dataset.i));
