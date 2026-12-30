// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Andre García (Andromeda Phantom). Ver legal/Mercury-MIT.txt.
// Adaptación para Andromeda Prisma, 2026-12-30.
// Solo se prepara un pedido local. No lo enviamos a un modelo ni llamamos a la web.
export const MAX_PEDIDO = 8000;

// Lo que no se ve y puede esconderle instrucciones al modelo a quien revisa el pedido: caracteres de control, de formato
// (de ancho cero, de dirección, etiquetas) y los que Unicode dice que se ignoran al dibujar.
const INVISIBLE = /[\p{Cc}\p{Cf}\p{Default_Ignorable_Code_Point}]/u;
// Pictogramas: dentro de un emoji compuesto (una familia, una profesión, un corazón rojo) la unión de ancho cero y el
// selector de emoji sí son parte de lo que se ve.
const PICTO = /[\p{Extended_Pictographic}\p{Emoji_Modifier}\u{FE0F}\u{20E3}]/u;
const TECLA = /^[0-9#*]$/;

/** El pedido sin lo que no se ve: { texto, ocultos } (cuántos caracteres invisibles se quitaron). */
export function limpiarPedido(raw) {
  const cps = Array.from(String(raw ?? "").replace(/\r\n?|[\u2028\u2029]/g, "\n"));
  const fuera = [];
  let ocultos = 0;
  for (let i = 0; i < cps.length; i++) {
    const c = cps[i];
    if (c === "\n" || c === "\t") { fuera.push(c); continue; }
    const antes = fuera[fuera.length - 1];
    if (c === "\u200D" && antes && PICTO.test(antes) && cps[i + 1] && PICTO.test(cps[i + 1])) { fuera.push(c); continue; }
    if (c === "\uFE0F" && antes && (PICTO.test(antes) || TECLA.test(antes))) { fuera.push(c); continue; }
    if (INVISIBLE.test(c)) { ocultos++; continue; }
    fuera.push(c);
  }
  return { texto: fuera.join("").replace(/[ \t]+\n/g, "\n").trim(), ocultos };
}

export function crearBorrador(raw) {
  const {texto, ocultos} = limpiarPedido(raw);
  if (!texto || Array.from(texto).length > MAX_PEDIDO) throw new Error("Escribe de 1 a 8000 caracteres");
  return {texto, ocultos, app: "mercury-arcana://nuevo?" + new URLSearchParams({pedido: texto})};
}
