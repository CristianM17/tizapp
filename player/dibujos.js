/* Dibujos del juego. Todo es SVG generado con datos: el agente describe y aquí se pinta.
   Lo usan el juego (juego.js) y la hoja imprimible (hoja.html). */
(function () {
  "use strict";

  const svg = (vista, contenido, extra = "") =>
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${vista}" ${extra}>${contenido}</svg>`;

  // ---------- Ilustraciones de las preguntas ----------

  function fraccionCirculo({ partes, resaltadas }) {
    const cx = 60, cy = 60, r = 52;
    if (partes === 1) {
      return svg("0 0 120 120", `<circle cx="${cx}" cy="${cy}" r="${r}" class="${resaltadas ? "d-lleno" : "d-vacio"}"/>`);
    }
    let trozos = "";
    for (let i = 0; i < partes; i++) {
      const a0 = (i / partes) * 2 * Math.PI - Math.PI / 2;
      const a1 = ((i + 1) / partes) * 2 * Math.PI - Math.PI / 2;
      const p = (a) => `${(cx + r * Math.cos(a)).toFixed(2)} ${(cy + r * Math.sin(a)).toFixed(2)}`;
      const largo = a1 - a0 > Math.PI ? 1 : 0;
      trozos += `<path d="M${cx} ${cy} L${p(a0)} A${r} ${r} 0 ${largo} 1 ${p(a1)} Z" class="${i < resaltadas ? "d-lleno" : "d-vacio"}"/>`;
    }
    return svg("0 0 120 120", trozos);
  }

  function fraccionBarra({ partes, resaltadas }) {
    const ancho = 232 / partes;
    let trozos = "";
    for (let i = 0; i < partes; i++) {
      trozos += `<rect x="${(4 + i * ancho).toFixed(2)}" y="4" width="${ancho.toFixed(2)}" height="48" class="${i < resaltadas ? "d-lleno" : "d-vacio"}"/>`;
    }
    return svg("0 0 240 56", trozos);
  }

  const OBJETOS = {
    manzana: `<path d="M12 8c-5-3-10 1-9 7 1 5 4 8 9 6 5 2 8-1 9-6 1-6-4-10-9-7z"/><path d="M12 8c0-3 1-5 3-6" fill="none" stroke-width="1.6"/>`,
    estrella: `<path d="M12 2l3 6.6 7.2.8-5.4 4.9 1.5 7.1L12 17.8l-6.3 3.6 1.5-7.1L1.8 9.4 9 8.6z"/>`,
    oveja: `<circle cx="8" cy="11" r="4.5"/><circle cx="13" cy="9" r="4.5"/><circle cx="17" cy="12" r="4.5"/><circle cx="12" cy="14" r="5"/><ellipse cx="5.5" cy="13" rx="3" ry="3.6" class="d-cara"/>`,
    pelota: `<circle cx="12" cy="12" r="9.5"/><path d="M3 10c6 3 12 3 18 0M12 2.5c-3 6-3 13 0 19" fill="none" stroke-width="1.4"/>`,
    flor: `<circle cx="12" cy="6" r="4"/><circle cx="18" cy="12" r="4"/><circle cx="12" cy="18" r="4"/><circle cx="6" cy="12" r="4"/><circle cx="12" cy="12" r="3" class="d-cara"/>`,
  };

  function conjunto({ objeto, cantidad, resaltados }) {
    const porFila = cantidad <= 5 ? cantidad : cantidad <= 12 ? Math.ceil(cantidad / 2) : Math.ceil(cantidad / 3);
    const filas = Math.ceil(cantidad / porFila);
    let items = "";
    for (let i = 0; i < cantidad; i++) {
      const x = (i % porFila) * 30 + 3, y = Math.floor(i / porFila) * 30 + 3;
      items += `<g transform="translate(${x} ${y})" class="${i < resaltados ? "d-obj d-obj-si" : "d-obj"}">${OBJETOS[objeto] || OBJETOS.pelota}</g>`;
    }
    return svg(`0 0 ${porFila * 30} ${filas * 30}`, items);
  }

  function recta({ desde, hasta, divisiones, punto }) {
    const x0 = 16, x1 = 284, y = 34;
    let marcas = "";
    for (let i = 0; i <= divisiones; i++) {
      const x = x0 + ((x1 - x0) * i) / divisiones;
      const borde = i === 0 || i === divisiones;
      marcas += `<line x1="${x.toFixed(1)}" y1="${borde ? y - 12 : y - 7}" x2="${x.toFixed(1)}" y2="${borde ? y + 12 : y + 7}" class="d-linea"/>`;
    }
    let marca = "";
    if (punto !== null && punto !== undefined && hasta !== desde) {
      const x = x0 + ((x1 - x0) * (punto - desde)) / (hasta - desde);
      marca = `<circle cx="${x.toFixed(1)}" cy="${y}" r="7" class="d-lleno"/>`;
    }
    const n = (v) => String(v).replace(".", ",");
    return svg("0 0 300 66",
      `<line x1="${x0}" y1="${y}" x2="${x1}" y2="${y}" class="d-linea"/>${marcas}${marca}
       <text x="${x0}" y="62" class="d-texto" text-anchor="middle">${n(desde)}</text>
       <text x="${x1}" y="62" class="d-texto" text-anchor="middle">${n(hasta)}</text>`);
  }

  function describir(d) {
    if (!d) return "";
    if (d.tipo === "fraccion") return `${d.forma === "circulo" ? "Un círculo" : "Una barra"} en ${d.partes} partes iguales, ${d.resaltadas} coloreadas.`;
    if (d.tipo === "conjunto") return `${d.cantidad} dibujos, ${d.resaltados} resaltados.`;
    return `Una recta de ${d.desde} a ${d.hasta} dividida en ${d.divisiones} partes.`;
  }

  function ilustracion(d) {
    if (!d) return "";
    let dibujo = "";
    if (d.tipo === "fraccion") dibujo = d.forma === "circulo" ? fraccionCirculo(d) : fraccionBarra(d);
    else if (d.tipo === "conjunto") dibujo = conjunto(d);
    else if (d.tipo === "recta") dibujo = recta(d);
    return `<figure class="dibujo dibujo-${d.tipo} dibujo-${d.forma || d.tipo}" role="img" aria-label="${describir(d)}">${dibujo}</figure>`;
  }

  // ---------- Mascotas ----------

  const OJOS = `<circle cx="25" cy="30" r="3.2" fill="#1d2b2a"/><circle cx="39" cy="30" r="3.2" fill="#1d2b2a"/><circle cx="26" cy="29" r="1" fill="#fff"/><circle cx="40" cy="29" r="1" fill="#fff"/>`;
  const MASCOTAS = {
    oveja: `<g fill="#fdfbf6" stroke="#d9d2c3" stroke-width="1.5"><circle cx="18" cy="24" r="10"/><circle cx="32" cy="16" r="11"/><circle cx="46" cy="24" r="10"/><circle cx="14" cy="38" r="9"/><circle cx="50" cy="38" r="9"/><circle cx="22" cy="48" r="9"/><circle cx="42" cy="48" r="9"/></g>
            <ellipse cx="32" cy="34" rx="14" ry="16" fill="#4b4a52"/><ellipse cx="15" cy="30" rx="5" ry="3" fill="#4b4a52" transform="rotate(-25 15 30)"/><ellipse cx="49" cy="30" rx="5" ry="3" fill="#4b4a52" transform="rotate(25 49 30)"/>
            <circle cx="26" cy="31" r="3.4" fill="#fff"/><circle cx="38" cy="31" r="3.4" fill="#fff"/><circle cx="26.6" cy="31.4" r="1.6" fill="#1d2b2a"/><circle cx="38.6" cy="31.4" r="1.6" fill="#1d2b2a"/>
            <path d="M28 40q4 3 8 0" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/>`,
    zorro: `<path d="M10 10l12 14H8zM54 10L42 24h14z" fill="#d9652b"/><path d="M8 24q24-16 48 0-4 26-24 32Q12 50 8 24z" fill="#e97a3a"/>
            <path d="M8 26q10 6 14 18 4 8 10 12-18-6-24-30zM56 26q-10 6-14 18-4 8-10 12 18-6 24-30z" fill="#fff8ef"/>
            ${OJOS}<path d="M28 44h8l-4 5z" fill="#1d2b2a"/>`,
    colibri: `<path d="M44 26l18-6-17 12z" fill="#1d2b2a"/><ellipse cx="30" cy="34" rx="18" ry="15" fill="#1ba79a"/><path d="M14 30q-12-14-8-22 12 4 18 16z" fill="#12857b"/><path d="M22 44q-10 12-16 12 2-10 8-18z" fill="#12857b"/>
              <ellipse cx="34" cy="40" rx="9" ry="7" fill="#d8f3ee"/><circle cx="38" cy="28" r="3.2" fill="#1d2b2a"/><circle cx="39" cy="27" r="1" fill="#fff"/>`,
    robot: `<line x1="32" y1="4" x2="32" y2="12" stroke="#58697a" stroke-width="3"/><circle cx="32" cy="5" r="3.5" fill="#e4572e"/><rect x="10" y="12" width="44" height="40" rx="9" fill="#c9d6e2" stroke="#58697a" stroke-width="2"/>
            <rect x="4" y="26" width="6" height="12" rx="2" fill="#58697a"/><rect x="54" y="26" width="6" height="12" rx="2" fill="#58697a"/>
            <circle cx="24" cy="29" r="6" fill="#fff"/><circle cx="40" cy="29" r="6" fill="#fff"/><circle cx="24" cy="29" r="3" fill="#1d2b2a"/><circle cx="40" cy="29" r="3" fill="#1d2b2a"/>
            <rect x="22" y="40" width="20" height="5" rx="2.5" fill="#58697a"/>`,
    gato: `<path d="M10 8l12 12H8zM54 8L42 20h14z" fill="#7d8597"/><ellipse cx="32" cy="34" rx="24" ry="21" fill="#9aa3b5"/><path d="M16 11l5 7h-7zM48 11l-5 7h7z" fill="#f4b6c2"/>
           ${OJOS}<path d="M30 38h4l-2 3z" fill="#f4b6c2"/><path d="M32 41q-3 4-6 2M32 41q3 4 6 2M10 36h10M10 41l10-2M54 36H44M54 41l-10-2" fill="none" stroke="#4b4a52" stroke-width="1.3" stroke-linecap="round"/>`,
  };
  const mascota = (nombre) => svg("0 0 64 64", MASCOTAS[nombre] || MASCOTAS.robot, 'class="mascota" aria-hidden="true"');

  // ---------- Escenarios (franja superior) ----------

  const ESCENARIOS = {
    granja: `<path d="M0 60q80-40 170-12t230-14v46H0z" class="e-1"/><path d="M0 72q120-30 240-8t160-10v26H0z" class="e-2"/><g class="e-3"><rect x="300" y="30" width="34" height="26"/><path d="M296 32l21-16 21 16z"/></g>`,
    selva: `<path d="M0 80V40q30-30 60 0 30-34 70-2 30-30 70 0 36-30 70 2 30-28 70 0 30-24 60-2v42z" class="e-1"/><path d="M0 80V58q50-22 100 0t100 0 100 0 100 0v22z" class="e-2"/>`,
    espacio: `<g class="e-3"><circle cx="40" cy="20" r="2"/><circle cx="120" cy="44" r="1.5"/><circle cx="210" cy="16" r="2.2"/><circle cx="290" cy="38" r="1.6"/><circle cx="360" cy="22" r="2"/><circle cx="170" cy="62" r="1.4"/></g><circle cx="330" cy="70" r="34" class="e-1"/><path d="M0 80q100-18 200-6t200-4v10z" class="e-2"/>`,
    mar: `<path d="M0 46q25-14 50 0t50 0 50 0 50 0 50 0 50 0 50 0 50 0v34H0z" class="e-1"/><path d="M0 62q25-12 50 0t50 0 50 0 50 0 50 0 50 0 50 0 50 0v18H0z" class="e-2"/>`,
    ciudad: `<g class="e-1"><rect x="20" y="30" width="40" height="50"/><rect x="80" y="14" width="46" height="66"/><rect x="150" y="38" width="36" height="42"/><rect x="210" y="22" width="52" height="58"/><rect x="286" y="40" width="40" height="40"/><rect x="340" y="26" width="44" height="54"/></g><rect x="0" y="70" width="400" height="10" class="e-2"/>`,
  };
  const escenario = (nombre) => svg("0 0 400 80", ESCENARIOS[nombre] || ESCENARIOS.granja, 'class="escenario" preserveAspectRatio="none" aria-hidden="true"');

  const ICONOS = {
    sonido: `<path d="M4 9v6h4l5 4V5L8 9zM16 8.5a5 5 0 010 7M18.5 6a8.5 8.5 0 010 12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`,
    pista: `<path d="M9 18h6M10 21h4M12 3a6 6 0 00-3.5 10.9c.6.5 1 1.2 1 2V16h5v-.1c0-.8.4-1.5 1-2A6 6 0 0012 3z" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`,
    bien: `<path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>`,
    mal: `<path d="M6 6l12 12M18 6L6 18" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/>`,
    mudo: `<path d="M4 9v6h4l5 4V5L8 9zM17 9.5l5 5M22 9.5l-5 5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`,
    estrella: `<path d="M12 2.8l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 17.2l-5.7 3.1 1.2-6.4-4.7-4.4 6.4-.8z" fill="currentColor"/>`,
    reloj: `<circle cx="12" cy="13" r="8" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 9v4l3 2M9 2h6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>`,
  };
  const icono = (nombre) => svg("0 0 24 24", ICONOS[nombre], 'class="icono" aria-hidden="true"');

  window.Dibujos = { ilustracion, mascota, escenario, icono };
})();
