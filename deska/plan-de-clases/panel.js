/* Plan de clases: las clases que el profesor quiere evaluar con Tizapp.
   Los agentes de Deska las agregan y las leen con las acciones de panel.json; el profesor copia el
   pedido y lo envía al bot. Este panel no usa la red: Deska no lo permite en un panel con acciones. */
(function () {
  "use strict";

  const CLAVE = "clases";
  const TOPE = 60;
  const DIAS = { lunes: "Lunes", martes: "Martes", miercoles: "Miércoles", jueves: "Jueves", viernes: "Viernes", sabado: "Sábado" };
  const caja = document.getElementById("panel");

  // Fuera de Deska el SDK no existe: este reemplazo mínimo permite abrir index.html en un
  // navegador para desarrollar. Dentro de Deska nunca se usa.
  const memoria = {};
  const deska = window.deska || {
    ready: async () => ({ panel: { dev: true } }),
    setTitle: async (t) => { document.title = t; return true; },
    on: () => {},
    storage: { get: async (k) => memoria[k] ?? null, set: async (k, v) => { memoria[k] = v; return true; } },
    clipboard: { write: async (t) => { await navigator.clipboard.writeText(t); return true; } },
    agent: { respond: async () => true },
  };

  let agentes = null;      // true o false cuando Deska dice si los agentes pueden usar el panel
  let aviso = null;        // { texto, mal }
  let ultimoTitulo = "";
  let cola = Promise.resolve();
  let pintado = null;      // lo último que se pintó, para no repintar sin cambios
  const CADA_MS = 2000;

  function el(etiqueta, clase, texto) {
    const nodo = document.createElement(etiqueta);
    if (clase) nodo.className = clase;
    if (texto !== undefined) nodo.textContent = texto;
    return nodo;
  }

  const limpio = (texto) => String(texto ?? "").replace(/\s+/g, " ").trim();
  const pedido = (c) => `Evaluación sobre ${c.tema} para niños de ${c.edad} años`.slice(0, 200);

  async function leer() {
    const guardado = await deska.storage.get(CLAVE);
    return Array.isArray(guardado) ? guardado : [];
  }

  // Los cambios van en fila: dos acciones seguidas no se pisan.
  function enFila(tarea) {
    const turno = cola.then(tarea, tarea);
    cola = turno.catch(() => {});
    return turno;
  }

  async function guardar(clases) {
    await deska.storage.set(CLAVE, clases);
    pintar(clases);
  }

  function nueva(datos) {
    const tema = limpio(datos.tema).slice(0, 120);
    const edad = Math.round(Number(datos.edad));
    if (!tema || !Number.isFinite(edad) || edad < 5 || edad > 16) return null;
    return { tema, edad, dia: DIAS[datos.dia] ? datos.dia : "", pedida: false };
  }

  /* Lo que hacen los agentes. Devuelve la respuesta con la forma que pide Deska. */
  async function accion(nombre, entrada) {
    const clases = await leer();
    if (nombre === "ver_plan") {
      return { clases: clases.map((c) => ({ tema: c.tema, edad: c.edad, dia: c.dia || "", pedido: pedido(c), pedida: Boolean(c.pedida) })) };
    }
    if (nombre === "agregar_clase") {
      const clase = nueva(entrada || {});
      if (!clase || clases.length >= TOPE) return { ok: false, error: "invalid" };
      await guardar([...clases, clase]);
      return { ok: true, revision: String(clases.length + 1) };
    }
    if (nombre === "marcar_pedida") {
      const tema = limpio((entrada || {}).tema).toLowerCase();
      const i = clases.findIndex((c) => !c.pedida && c.tema.toLowerCase() === tema);
      if (i < 0) return { ok: false, error: "not_found" };
      const siguiente = clases.slice();
      siguiente[i] = { ...siguiente[i], pedida: true };
      await guardar(siguiente);
      return { ok: true, revision: String(Date.now()) };
    }
    return { ok: false, error: "invalid" };
  }

  // Se registra antes de ready(): una llamada puede llegar apenas arranca la página.
  deska.on("agent.action", ({ callId, action, input }) => {
    enFila(async () => {
      let respuesta;
      try { respuesta = await accion(action, input); }
      catch (e) { respuesta = action === "ver_plan" ? { clases: [] } : { ok: false, error: "failed" }; }
      try { await deska.agent.respond(callId, respuesta); }
      catch (e) { console.warn(action, e && e.code); }
    });
  });

  deska.on("agent.connected", ({ tasks }) => { agentes = tasks > 0; refrescar(); });
  // Cuando el panel no está a la vista, Deska atiende al agente con una copia oculta de la página.
  // Esa copia escribe en el mismo almacenamiento, así que la copia visible vuelve a leerlo: cuando
  // Deska avisa, cuando el panel vuelve a verse y cada dos segundos mientras esté a la vista.
  deska.on("storage", refrescar);
  deska.on("visibility", ({ visible }) => { if (visible) refrescar(); });
  setInterval(() => { if (deska.visible !== false) refrescar(); }, CADA_MS);

  function refrescar() {
    enFila(async () => {
      const clases = await leer();
      if (JSON.stringify([clases, agentes, aviso]) !== pintado) pintar(clases);
    });
  }

  async function titulo(texto) {
    const corto = limpio(texto).slice(0, 60);
    if (!corto || corto === ultimoTitulo) return;
    ultimoTitulo = corto;
    try { await deska.setTitle(corto); } catch (e) { /* el título es un adorno */ }
  }

  function cambiar(i, cambio) {
    return enFila(async () => {
      const clases = await leer();
      if (!clases[i]) return;
      const siguiente = clases.slice();
      if (cambio === null) siguiente.splice(i, 1); else siguiente[i] = { ...siguiente[i], ...cambio };
      await guardar(siguiente);
    });
  }

  function fila(c, i) {
    const li = el("li", "clase" + (c.pedida ? " pedida" : ""));
    li.append(el("div", "tema", c.tema));
    li.append(el("div", "dato", [`${c.edad} años`, DIAS[c.dia]].filter(Boolean).join(" · ")));
    if (!c.pedida) li.append(el("div", "pedido", pedido(c)));
    const acciones = el("div", "acciones");
    if (!c.pedida) {
      const copiar = el("button", "", "Copiar pedido");
      copiar.type = "button";
      copiar.addEventListener("click", async () => {
        try {
          await deska.clipboard.write(pedido(c));
          aviso = { texto: "Copiado. Pégalo en el chat de Tizapp en Telegram." };
        } catch (e) {
          aviso = { texto: "No pude copiarlo. Selecciona el texto del recuadro y cópialo.", mal: true };
        }
        enFila(async () => pintar(await leer()));
      });
      acciones.append(copiar);
    }
    const marcar = el("button", "enlace", c.pedida ? "Volver a pendiente" : "Ya lo pedí");
    marcar.type = "button";
    marcar.addEventListener("click", () => cambiar(i, { pedida: !c.pedida }));
    const quitar = el("button", "enlace", "Quitar");
    quitar.type = "button";
    quitar.addEventListener("click", () => cambiar(i, null));
    acciones.append(marcar, quitar);
    li.append(acciones);
    return li;
  }

  function formulario() {
    const f = el("form");
    const campo = (id, etiqueta, nodo) => {
      const l = el("label", "oculto", etiqueta);
      l.htmlFor = id; nodo.id = id; nodo.setAttribute("aria-label", etiqueta);
      f.append(l, nodo);
      return nodo;
    };
    const tema = campo("tema", "Tema de la clase", el("input"));
    tema.placeholder = "Tema: fracciones equivalentes"; tema.maxLength = 120; tema.autocomplete = "off";
    const edad = campo("edad", "Edad de los alumnos", el("input"));
    edad.type = "number"; edad.min = "5"; edad.max = "16"; edad.placeholder = "Edad";
    const dia = campo("dia", "Día", el("select"));
    dia.append(new Option("Día", ""), ...Object.entries(DIAS).map(([v, t]) => new Option(t, v)));
    const boton = el("button", "", "Agregar clase");
    boton.type = "submit";
    f.append(boton);
    f.addEventListener("submit", (evento) => {
      evento.preventDefault();
      const clase = nueva({ tema: tema.value, edad: edad.value, dia: dia.value });
      if (!clase) { aviso = { texto: "Escribe el tema y una edad entre 5 y 16 años.", mal: true }; enFila(async () => pintar(await leer())); return; }
      aviso = null;
      enFila(async () => {
        const clases = await leer();
        if (clases.length >= TOPE) { aviso = { texto: "El plan está lleno. Quita las clases que ya pediste.", mal: true }; pintar(clases); return; }
        tema.value = ""; edad.value = ""; dia.value = "";
        await guardar([...clases, clase]);
      });
    });
    return f;
  }

  function pintar(clases) {
    const pendientes = clases.filter((c) => !c.pedida).length;
    // Lo que el profesor iba escribiendo en el formulario no se pierde al repintar.
    const escrito = ["tema", "edad", "dia"].map((id) => { const n = document.getElementById(id); return n ? n.value : ""; });
    const conFoco = document.activeElement && document.activeElement.id;
    pintado = JSON.stringify([clases, agentes, aviso]);
    caja.replaceChildren();
    const cabeza = el("div", "cabeza");
    cabeza.append(el("h1", "", "Plan de clases"));
    if (agentes !== null) cabeza.append(el("span", "chip" + (agentes ? " si" : ""), agentes ? "Agentes: sí" : "Agentes: no"));
    caja.append(cabeza);
    caja.append(el("p", "suave", "Pídele a un agente de Deska que agregue aquí las clases de tu semana, o agrégalas tú. Copia cada pedido y envíalo al bot de Tizapp."));
    if (aviso) caja.append(el("p", "aviso" + (aviso.mal ? " mal" : ""), aviso.texto));
    if (clases.length) {
      const lista = el("ul");
      clases.forEach((c, i) => lista.append(fila(c, i)));
      caja.append(lista);
    } else {
      caja.append(el("p", "aviso", "Aún no hay clases en el plan."));
    }
    caja.append(formulario());
    ["tema", "edad", "dia"].forEach((id, i) => { document.getElementById(id).value = escrito[i]; });
    if (conFoco && document.getElementById(conFoco)) document.getElementById(conFoco).focus();
    caja.append(el("p", "pie", clases.length ? `${pendientes} por pedir de ${clases.length}` : "Tizapp arma el juego; tú apruebas."));
    // Deska ya antepone el nombre del panel al título.
    titulo(pendientes ? `${pendientes} por pedir` : "Plan de clases");
  }

  (async function iniciar() {
    const inicio = await deska.ready();
    if (inicio && inicio.agent && typeof inicio.agent.tasks === "number") agentes = inicio.agent.tasks > 0;
    enFila(async () => pintar(await leer()));
  })();
})();
