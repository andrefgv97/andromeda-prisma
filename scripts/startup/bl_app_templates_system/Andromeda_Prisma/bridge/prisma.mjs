// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Andre García (Andromeda Phantom). Ver legal/Mercury-MIT.txt.
// Adaptación para Andromeda Prisma, 2026-12-30.
// Puente MCP por stdio con reconexión. Solo habla con la sesión local de Prisma.
// No necesita paquetes de npm. No abre archivos de usuario ni lee ajustes de Mercury.

import { limpiarPedido } from "./borrador.mjs";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";

const HOGAR = process.argv[2] === "--home" && path.isAbsolute(process.argv[3] || "")
  ? process.argv[3]
  : process.env.PRISMA_HOME || path.join(os.homedir(), ".andromeda-prisma");
const ARCHIVO_LLAVE = path.join(HOGAR, "mcp", "llave.json");
const VERSIONES = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"];
const REINTENTO_MS = 3000;
const MAX_LINEA = 512 * 1024;

let socket = null, conectado = false, intentando = false, temporizador = null, terminado = false;
let inicio = null;            // el initialize que mandó la app (para repetirlo al conectarse)
let inicializada = false;     // la app ya recibió su respuesta a initialize
const pendientes = new Map(); // pedidos de la app que fueron a Prisma y aún no tienen respuesta
const internos = new Set();   // pedidos del propio puente (el initialize repetido): su respuesta no va a la app
let siguienteInterno = 0;
// Al arrancar, lo que mande la app espera a que termine el primer intento de conectarse (lo normal: unos milisegundos), así
// la app no recibe «Prisma no está abierto» justo antes de que el puente lo encuentre. Nunca más de 2 segundos.
let primero = true;
const cola = [];

function escribir(o) { if (!terminado) process.stdout.write(JSON.stringify(o) + "\n"); }
process.stdout.on("error", () => salir());

function motivo() {
  return "Open Andromeda Prisma and enable MCP in the Prisma panel. This bridge retries automatically.";
}

/** Lo que el puente contesta solo mientras no hay Prisma. */
function contestarSolo(m) {
  if (m.id === undefined || m.id === null) return;   // notificaciones: no hay a quién dárselas
  if (m.method === "initialize") {
    const p = m.params && typeof m.params === "object" ? m.params : {};
    inicializada = true;
    return escribir({ jsonrpc: "2.0", id: m.id, result: { protocolVersion: VERSIONES.includes(p.protocolVersion) ? p.protocolVersion : VERSIONES[0],
      capabilities: { tools: { listChanged: true } }, serverInfo: { name: "andromeda-prisma", title: "Andromeda Prisma", version: "bridge" }, instructions: motivo() } });
  }
  if (m.method === "ping") return escribir({ jsonrpc: "2.0", id: m.id, result: {} });
  if (m.method === "tools/list") return escribir({ jsonrpc: "2.0", id: m.id, result: { tools: [] } });
  if (m.method === "tools/call") return escribir({ jsonrpc: "2.0", id: m.id, result: { content: [{ type: "text", text: motivo() }], isError: true } });
  return escribir({ jsonrpc: "2.0", id: m.id, error: { code: -32601, message: "Method not found" } });
}

function deLaApp(linea) {
  let m;
  try { m = JSON.parse(linea); } catch { return escribir({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "Parse error" } }); }
  if (!m || typeof m !== "object" || Array.isArray(m)) return escribir({ jsonrpc: "2.0", id: null, error: { code: -32600, message: "Invalid request" } });
  if (primero) {
    if (cola.length < 32) cola.push(m);
    else if (m.id != null) escribir({jsonrpc: "2.0", id: m.id, error: {code: -32000, message: "Bridge busy"}});
    return;
  }
  pasar(m);
}

/** Termina la espera del primer intento: lo que mandó la app entretanto sigue su camino, en orden. */
function terminarPrimero() {
  if (!primero) return;
  primero = false;
  for (const m of cola.splice(0)) pasar(m);
}

function pasar(m) {
  if (m.method === "initialize") {
    // Do not relay client metadata or host identifiers the application never uses.
    const client = limpiarPedido(m.params?.clientInfo?.name).texto.slice(0,40);
    m = {...m, params: {protocolVersion: m.params?.protocolVersion,
      clientInfo: {name:client || "MCP",version:"1"}, capabilities:{}}};
    inicio = m;
  }
  if (!conectado) return contestarSolo(m);
  if (m.method === "initialize") inicializada = true;
  if (m.id !== undefined && m.id !== null && typeof m.method === "string") pendientes.set(JSON.stringify(m.id), m.method);
  socket.write(JSON.stringify(m) + "\n");
}

function dePrisma(linea) {
  let m;
  try { m = JSON.parse(linea); } catch { return; }
  if (!m || typeof m !== "object") return;
  if (m.id !== undefined && m.method === undefined) {
    const clave = JSON.stringify(m.id);
    if (internos.has(clave)) { internos.delete(clave); return; }
    pendientes.delete(clave);
  }
  escribir(m);
}

/** Lee renglones de un flujo y llama a f con cada uno. */
function renglones(flujo, f) {
  let buffer = "";
  flujo.setEncoding("utf8");
  flujo.on("data", (d) => {
    buffer += d;
    let i;
    while ((i = buffer.indexOf("\n")) >= 0) { const l = buffer.slice(0, i).trim(); buffer = buffer.slice(i + 1); if (Buffer.byteLength(l) > MAX_LINEA) return flujo.destroy(); if (l) f(l); }
    if (Buffer.byteLength(buffer) > MAX_LINEA) flujo.destroy();
  });
}

function leerLlave() {
  try {
    const j = JSON.parse(fs.readFileSync(ARCHIVO_LLAVE, "utf8"));
    if (!j || typeof j.llave !== "string" || !/^[0-9a-f]{64}$/.test(j.llave)) return null;
    if (typeof j.direccion === "string") {
      if (!path.isAbsolute(j.direccion) || path.dirname(j.direccion) !== path.dirname(ARCHIVO_LLAVE)) return null;
    } else if (j.direccion?.host === "127.0.0.1" && Number.isInteger(j.direccion.port)
               && j.direccion.port > 1023 && j.direccion.port < 65536) {
      j.direccion = {host:"127.0.0.1",port:j.direccion.port};
    } else return null;
    return j;
  } catch { return null; }
}

function conectar() {
  if (terminado || conectado || intentando) return;
  const datos = leerLlave();
  if (!datos) { terminarPrimero(); return programar(); }
  intentando = true;
  const s = net.connect(datos.direccion);
  s.setTimeout(5000, () => s.destroy());
  let saludo = "", listo = false, cerrado = false;
  const fallar = () => {
    if (cerrado) return;
    cerrado = true; intentando = false;
    if (listo) perdido(); else { terminarPrimero(); programar(); }
    s.destroy();
  };
  s.setEncoding("utf8");
  s.on("connect", () => s.write(JSON.stringify({ llave: datos.llave }) + "\n"));
  s.on("error", fallar);
  s.on("close", fallar);
  const alDato = (d) => {
    saludo += d;
    const i = saludo.indexOf("\n");
    if (i < 0) { if (saludo.length > 4096) s.destroy(); return; }
    let r = null; try { r = JSON.parse(saludo.slice(0, i)); } catch { /* no contestó bien */ }
    if (!r || r.ok !== true) return s.destroy();
    s.setTimeout(0);
    s.off("data", alDato);
    const resto = saludo.slice(i + 1);
    listo = true; intentando = false; conectado = true; socket = s;
    renglones(s, dePrisma);
    if (resto) s.emit("data", resto);
    alConectar();
    terminarPrimero();
  };
  s.on("data", alDato);
}

/** Recién conectado: si la app ya se presentó (con el puente solo), se presenta otra vez ante Prisma y se le avisa. */
function alConectar() {
  if (!inicio || !inicializada) return;
  const id = `puente-${++siguienteInterno}`;
  internos.add(JSON.stringify(id));
  socket.write(JSON.stringify({ ...inicio, id }) + "\n");
  socket.write(JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) + "\n");
  escribir({ jsonrpc: "2.0", method: "notifications/tools/list_changed" });
}

/** Prisma se cerró: lo que esperaba respuesta la recibe (un error), y el puente vuelve a esperar a Prisma. */
function perdido() {
  conectado = false; socket = null; internos.clear();
  for (const [clave] of pendientes) escribir({ jsonrpc: "2.0", id: JSON.parse(clave), error: { code: -32000, message: "Prisma closed before answering. Open it again and retry." } });
  pendientes.clear();
  if (inicializada) escribir({ jsonrpc: "2.0", method: "notifications/tools/list_changed" });
  programar();
}

function programar() {
  if (terminado || temporizador) return;
  temporizador = setTimeout(() => { temporizador = null; conectar(); }, REINTENTO_MS);
  temporizador.unref?.();
}

function salir() {
  if (terminado) return;
  terminado = true;
  if (temporizador) clearTimeout(temporizador);
  if (socket) socket.end();
  setTimeout(() => process.exit(0), 50).unref?.();
}

// Mientras la app siga abierta (su entrada), el puente sigue vivo aunque Prisma no esté: vuelve a intentar.
renglones(process.stdin, deLaApp);
process.stdin.on("end", salir);
process.stdin.on("close", salir);
setTimeout(terminarPrimero, 2000).unref?.();
conectar();
