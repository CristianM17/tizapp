/* Tablero del profe: muestra en Deska cómo va una sesión de Tizapp. Solo lee. */
(function () {
  "use strict";

  const CADA_MS = 5000;
  const CLAVE = "tablero";
  const caja = document.getElementById("panel");

  // Fuera de Deska el SDK no existe: este reemplazo mínimo permite abrir index.html en un
  // navegador para desarrollar. Dentro de Deska nunca se usa.
  const enDeska = Boolean(window.deska);
  const memoria = {};
  const deska = window.deska || {
    visible: true,
    ready: async () => ({ panel: { dev: true } }),
    setTitle: async (t) => { document.title = t; return true; },
    on: () => {},
    storage: { get: async (k) => memoria[k] ?? null, set: async (k, v) => { memoria[k] = v; return true; }, remove: async (k) => { delete memoria[k]; return true; } },
  };

  let token = null;
  let base = String(window.TIZAPP_BASE || "").replace(/\/+$/, "");
  let reloj = null;
  let ultimoTitulo = "";
  let ultimo = null;          // último tablero recibido
  let fallos = 0;

  function el(etiqueta, clase, texto) {
    const nodo = document.createElement(etiqueta);
    if (clase) nodo.className = clase;
    if (texto !== undefined) nodo.textContent = texto;
    return nodo;
  }

  async function titulo(texto) {
    const corto = String(texto).replace(/\s+/g, " ").trim().slice(0, 60);
    if (!corto || corto === ultimoTitulo) return;
    ultimoTitulo = corto;
    try { await deska.setTitle(corto); } catch (e) { /* el título es un adorno: no detiene el panel */ }
  }

  /* El profesor pega lo que le dio el bot: el código solo o el enlace completo. */
  function leerCodigo(texto) {
    const limpio = String(texto || "").trim();
    const partes = limpio.split(/[/?#\s]+/).filter(Boolean);
    const codigo = partes[partes.length - 1] || "";
    let origen = null;
    if (!enDeska && /^https?:\/\//i.test(limpio)) {
      try { origen = new URL(limpio).origin; } catch (e) { origen = null; }
    }
    return { codigo: /^[A-Za-z0-9_-]{8,80}$/.test(codigo) ? codigo : "", origen };
  }

  function pedirCodigo(mensaje) {
    detener();
    titulo("Tablero del profe");
    caja.replaceChildren();
    caja.append(el("h1", "", "Tablero del profe"));
    caja.append(el("p", "suave", "Escribe /tablero en el chat de Tizapp y pega aquí el código que te responde."));
    const formulario = el("form");
    const etiqueta = el("label", "", "Código del tablero");
    etiqueta.htmlFor = "codigo";
    const entrada = el("input");
    entrada.id = "codigo";
    entrada.autocomplete = "off";
    entrada.spellcheck = false;
    const boton = el("button", "", "Ver mi clase");
    boton.type = "submit";
    formulario.append(etiqueta, entrada, boton);
    if (mensaje) formulario.append(el("p", "aviso mal", mensaje));
    formulario.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      const leido = leerCodigo(entrada.value);
      if (!leido.codigo) { pedirCodigo("Ese código no parece completo. Cópialo tal como lo envió el bot."); return; }
      token = leido.codigo;
      if (leido.origen) base = leido.origen;
      try { await deska.storage.set(CLAVE, { token, base: leido.origen || null }); } catch (e) { /* sin guardar, igual se muestra */ }
      empezar();
    });
    caja.append(formulario);
    entrada.focus();
  }

  function falta(cierraEn) {
    if (!cierraEn) return null;
    const s = Math.round((new Date(cierraEn).getTime() - Date.now()) / 1000);
    if (s <= 0) return "0:00";
    return s >= 600 ? `${Math.round(s / 60)} min` : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }

  function cifra(valor, texto) {
    const c = el("div", "cifra");
    c.append(el("b", "", String(valor)), el("span", "", texto));
    return c;
  }

  function barra(parte, total, clase) {
    const b = el("div", "barra" + (clase ? " " + clase : ""));
    const relleno = el("i");
    relleno.style.width = (total ? Math.round((100 * parte) / total) : 0) + "%";
    b.append(relleno);
    return b;
  }

  function pintar(t, aviso) {
    const abierta = t.estado === "abierta";
    const de = t.esperados || t.entraron;
    caja.replaceChildren();

    const cabeza = el("div", "cabeza");
    cabeza.append(el("h1", "", t.titulo), el("span", "chip" + (abierta ? " abierta" : ""), abierta ? "En curso" : "Cerrada"));
    caja.append(cabeza);

    const cifras = el("div", "cifras");
    cifras.append(cifra(t.entraron, t.modo === "salon" ? "equipos" : "entraron"), cifra(`${t.terminaron} de ${de}`, "terminaron"));
    const resta = abierta ? falta(t.cierra_en) : null;
    cifras.append(resta ? cifra(resta, "para el cierre") : cifra(abierta ? "—" : "Listo", abierta ? "sin límite" : "reporte enviado"));
    caja.append(cifras);

    const quienes = el("section");
    quienes.append(el("h2", "", t.modo === "salon" ? "Equipos" : "Alumnos"));
    if (!t.participantes.length) {
      quienes.append(el("p", "suave", `Aún no entra nadie. Comparte el código ${t.codigo} o el QR.`));
    } else {
      const lista = el("ul");
      for (const p of t.participantes) {
        const fila = el("li", "fila" + (p.completo ? " listo" : ""));
        const nombre = el("span", "nombre", p.nombre);
        nombre.title = p.nombre;
        fila.append(nombre, barra(p.respondidas, p.total), el("span", "cuenta", p.completo ? "Terminó" : `${p.respondidas} de ${p.total}`));
        lista.append(fila);
      }
      quienes.append(lista);
    }
    caja.append(quienes);

    const dificiles = t.subtemas.filter((s) => s.errores > 0).sort((a, b) => b.errores / b.respuestas - a.errores / a.respuestas).slice(0, 3);
    if (dificiles.length) {
      const temas = el("section");
      temas.append(el("h2", "", "Donde más se equivocan"));
      const lista = el("ul");
      for (const s of dificiles) {
        const fila = el("li", "fila");
        fila.append(el("span", "nombre", s.subtema), barra(s.errores, s.respuestas, "error"), el("span", "cuenta", `${s.errores} de ${s.respuestas}`));
        lista.append(fila);
      }
      temas.append(lista);
      caja.append(temas);
    }

    if (aviso) caja.append(el("p", "aviso", aviso));

    const pie = el("div", "pie");
    pie.append(el("span", "", abierta ? "Se actualiza cada 5 segundos" : "Sesión cerrada: el Excel está en tu chat"));
    const cambiar = el("button", "enlace", "Cambiar código");
    cambiar.type = "button";
    cambiar.addEventListener("click", async () => {
      token = null;
      try { await deska.storage.remove(CLAVE); } catch (e) { /* nada que hacer */ }
      pedirCodigo();
    });
    pie.append(cambiar);
    caja.append(pie);
    titulo(t.titulo_corto || t.titulo);
  }

  async function consultar() {
    if (!token) return;
    let respuesta;
    try {
      respuesta = await fetch(`${base}/api/tablero/${encodeURIComponent(token)}`, { cache: "no-store" });
    } catch (e) {
      fallos += 1;
      if (ultimo) pintar(ultimo, "Sin conexión con Tizapp. Sigo intentando.");
      else if (fallos >= 2) pedirCodigo("No pude conectarme con Tizapp. Revisa tu conexión y vuelve a pegar el código.");
      return;
    }
    if (respuesta.status === 404) {
      token = null;
      try { await deska.storage.remove(CLAVE); } catch (e) { /* nada que hacer */ }
      pedirCodigo("Ese código no existe o ya venció. Pide uno nuevo con /tablero.");
      return;
    }
    if (!respuesta.ok) {
      if (ultimo) pintar(ultimo, "Tizapp no respondió bien. Sigo intentando.");
      return;
    }
    fallos = 0;
    ultimo = await respuesta.json();
    pintar(ultimo);
    if (ultimo.estado !== "abierta") detener();   // cerrada: ya no cambia
  }

  function detener() {
    if (reloj) { clearInterval(reloj); reloj = null; }
  }

  function empezar() {
    detener();
    if (!token) return;
    if (!ultimo) { caja.replaceChildren(el("p", "suave", "Buscando tu clase…")); }
    consultar();
    reloj = setInterval(() => { if (deska.visible !== false) consultar(); }, CADA_MS);
  }

  // Deska avisa cuando el panel deja de verse: no se consulta mientras esté oculto.
  deska.on("visibility", ({ visible }) => {
    if (!token || (ultimo && ultimo.estado !== "abierta")) return;
    if (visible) empezar(); else detener();
  });

  (async function iniciar() {
    await deska.ready();
    let guardado = null;
    try { guardado = await deska.storage.get(CLAVE); } catch (e) { guardado = null; }
    if (guardado && guardado.token) {
      token = guardado.token;
      if (!enDeska && guardado.base) base = guardado.base;
      empezar();
    } else {
      pedirCodigo();
    }
  })();
})();
