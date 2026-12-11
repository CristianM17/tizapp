/* Tizapp: el juego del alumno. Sin framework y sin dependencias.
   - Dibuja lo que llega en el JSON público; las respuestas correctas no están aquí.
   - Cada respuesta se guarda en el teléfono y se envía; si no hay red, se reintenta al final.
   - Modos: individual, salón (una pantalla, equipos por turnos) y vista previa (no guarda nada).
   - Cada nivel se responde con botones o con un minijuego (minijuegos.js); la respuesta que viaja es la misma. */
(function () {
  "use strict";

  const D = window.Dibujos;
  const M = window.Minijuegos;
  const app = document.getElementById("app");
  const partes = location.pathname.split("/").filter(Boolean);
  const VISTA = partes[0] === "vista";
  const ID = decodeURIComponent(partes[1] || "");
  const API = VISTA ? `/api/vista/${encodeURIComponent(ID)}` : `/api/sesion/${encodeURIComponent(ID)}`;
  const CLAVE = `tizapp:${ID}`;
  const LETRAS = ["A", "B", "C", "D"];
  const COLORES_EQUIPO = ["#d1495b", "#00798c", "#6a4c93", "#2e7d32", "#c05621", "#30638e"];

  let juego, sesion, preguntas, salon, evaluacion;
  let estado = null;          // lo que se guarda en el teléfono
  let reloj = null;
  let mini = null;            // el minijuego que está corriendo, si la pregunta se juega así

  // ---------- utilidades ----------

  const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const guardar = () => { try { localStorage.setItem(CLAVE, JSON.stringify(estado)); } catch (e) { /* almacenamiento lleno o bloqueado: se sigue en memoria */ } };
  const leer = () => { try { return JSON.parse(localStorage.getItem(CLAVE)); } catch (e) { return null; } };
  const borrar = () => { try { localStorage.removeItem(CLAVE); } catch (e) { /* nada */ } };

  async function pedir(ruta, cuerpo) {
    const control = new AbortController();
    const limite = setTimeout(() => control.abort(), 12000);
    try {
      const r = await fetch(API + ruta, {
        method: cuerpo ? "POST" : "GET",
        headers: cuerpo ? { "Content-Type": "application/json" } : undefined,
        body: cuerpo ? JSON.stringify(cuerpo) : undefined,
        signal: control.signal,
      });
      const datos = await r.json().catch(() => ({}));
      if (!r.ok) throw Object.assign(new Error(datos.detail || "No se pudo completar"), { codigo: r.status });
      return datos;
    } finally {
      clearTimeout(limite);
    }
  }

  function pintar(html, clase = "") {
    if (mini) { mini.detener(); mini = null; }
    app.className = `app ${clase}`;
    app.innerHTML = html;
    window.scrollTo(0, 0);
    const foco = app.querySelector("[data-foco]");
    if (foco) foco.focus({ preventScroll: true });
  }

  function hablar(texto) {
    if (!("speechSynthesis" in window)) return;
    speechSynthesis.cancel();
    const voz = new SpeechSynthesisUtterance(texto);
    voz.lang = "es-MX";
    voz.rate = 0.92;
    speechSynthesis.speak(voz);
  }
  const callar = () => "speechSynthesis" in window && speechSynthesis.cancel();

  // ---------- sonidos, confeti y estrellas ----------

  let audio = null;
  const conSonido = () => { try { return localStorage.getItem("tizapp:sonido") !== "no"; } catch (e) { return true; } };
  const NOTAS = { bien: [[523, 0], [784, 0.11]], mal: [[196, 0]], toque: [[660, 0]], final: [[523, 0], [659, 0.12], [784, 0.24], [1047, 0.36]] };

  function sonar(tipo) {
    if (!conSonido()) return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      NOTAS[tipo].forEach(([frecuencia, cuando]) => {
        const onda = audio.createOscillator(), volumen = audio.createGain();
        const t = audio.currentTime + cuando;
        onda.type = tipo === "mal" ? "triangle" : "sine";
        onda.frequency.value = frecuencia;
        volumen.gain.setValueAtTime(0.0001, t);
        volumen.gain.exponentialRampToValueAtTime(0.15, t + 0.02);
        volumen.gain.exponentialRampToValueAtTime(0.0001, t + 0.24);
        onda.connect(volumen).connect(audio.destination);
        onda.start(t);
        onda.stop(t + 0.26);
      });
    } catch (e) { /* un teléfono sin audio no detiene el juego */ }
  }

  const botonSonido = () => `<button class="chip" id="sonido" type="button" aria-pressed="${conSonido()}">${D.icono(conSonido() ? "sonido" : "mudo")}<span class="solo-lector">Sonido</span></button>`;
  function activarBotonSonido() {
    const b = document.getElementById("sonido");
    if (!b) return;
    b.onclick = () => {
      try { localStorage.setItem("tizapp:sonido", conSonido() ? "no" : "si"); } catch (e) { /* nada */ }
      b.outerHTML = botonSonido();
      activarBotonSonido();
      sonar("toque");
    };
  }

  function confeti(desde, cuantos = 26) {
    if (M && M.sinMovimiento()) return;
    const r = desde.getBoundingClientRect();
    const capa = document.createElement("div");
    capa.className = "confeti";
    capa.setAttribute("aria-hidden", "true");
    for (let i = 0; i < cuantos; i++) {
      const papel = document.createElement("i");
      papel.style.cssText = `left:${r.left + r.width / 2}px;top:${r.top + r.height / 2}px;--x:${(Math.random() * 2 - 1) * 150}px;--y:${-50 - Math.random() * 170}px;--g:${Math.random() * 540 - 270}deg;--c:var(--c${i % 4});animation-delay:${Math.random() * 90}ms`;
      capa.appendChild(papel);
    }
    document.body.appendChild(capa);
    setTimeout(() => capa.remove(), 1500);
  }

  // Estrellas ganadas hasta ahora. En una evaluación el niño no sabe si acertó, así que no se muestran.
  const seVeElResultado = () => !evaluacion || VISTA;
  const estrellas = () => Object.values(estado.respuestas).filter((r) => r.veredicto && r.veredicto.correcta).length;
  function racha() {
    let seguidas = 0;
    for (const p of preguntas) {
      const r = estado.respuestas[p.id];
      if (!r) break;
      seguidas = r.veredicto && r.veredicto.correcta ? seguidas + 1 : 0;
    }
    return seguidas;
  }

  // Cómo se responde una pregunta: con el minijuego de su nivel, o con botones si no cabe o el niño lo pidió.
  function modoDe(p) {
    const nombre = juego.niveles[p.nivel].minijuego;
    return M && nombre && !estado.conBotones && M.disponible(nombre, p.opciones) ? nombre : "botones";
  }

  // ---------- arranque ----------

  async function iniciar() {
    let datos;
    try {
      datos = await pedir("/juego");
    } catch (e) {
      return pantallaError(e);
    }
    juego = datos.juego;
    sesion = datos.sesion;
    salon = juego.meta.modo === "salon" && !VISTA;
    evaluacion = juego.meta.categoria === "evaluacion";
    preguntas = [];
    juego.niveles.forEach((nivel, n) => nivel.preguntas.forEach((p, i) => preguntas.push({ ...p, nivel: n, primeraDelNivel: i === 0 })));
    document.title = juego.meta.titulo;
    document.body.className = `p-${juego.tema_visual.paleta} e-${juego.tema_visual.escenario}`;

    const previo = VISTA ? null : leer();
    if (previo && previo.jugadores && previo.jugadores.length && !previo.terminado) {
      estado = previo;
      return continuar();
    }
    if (previo && previo.terminado && previo.resultados) {
      estado = previo;
      return pantallaFinal();
    }
    pantallaBienvenida();
  }

  function pantallaError(e) {
    const cerrado = e.codigo === 410;
    const texto = cerrado ? "Este juego ya cerró. Pregúntale a tu profe si hay otro."
      : e.codigo === 404 ? "No encontramos ese juego. Revisa el código con tu profe."
      : "No pudimos cargar el juego. Revisa tu conexión e inténtalo otra vez.";
    pintar(`<div class="centro"><div class="tarjeta">
      <h1>${cerrado ? "Juego cerrado" : "Algo no salió bien"}</h1><p>${texto}</p>
      ${cerrado || e.codigo === 404 ? `<a class="boton" href="/">Escribir otro código</a>` : `<button class="boton" id="reintentar">Intentar de nuevo</button>`}
    </div></div>`);
    const b = document.getElementById("reintentar");
    if (b) b.onclick = () => location.reload();
  }

  // ---------- bienvenida ----------

  function cabecera() {
    return `<header class="portada">${D.escenario(juego.tema_visual.escenario)}<div class="portada-mascota">${D.mascota(juego.tema_visual.mascota)}</div></header>`;
  }

  function pantallaBienvenida(error = "") {
    const total = preguntas.length;
    const resumen = `${juego.niveles.length} ${juego.niveles.length === 1 ? "nivel" : "niveles"} · ${total} preguntas`;
    let formulario;
    if (VISTA) {
      formulario = `<p class="nota">Vista previa: nada de lo que respondas se guarda.</p><button class="boton" id="empezar" data-foco>Probar el juego</button>`;
    } else if (salon) {
      formulario = `<p>Dividan el salón en equipos. Cada pregunta le toca a un equipo, por turnos.</p>
        <div id="equipos" class="equipos">
          ${[0, 1].map((i) => campoEquipo(i)).join("")}
        </div>
        <button class="boton-suave" id="mas" type="button">Agregar otro equipo</button>
        <button class="boton" id="empezar">Empezar</button>`;
    } else {
      formulario = `<label for="nombre">¿Cómo te llamas?</label>
        <input id="nombre" maxlength="40" autocomplete="off" autocapitalize="words" placeholder="Tu nombre" data-foco>
        <button class="boton" id="empezar">Empezar</button>`;
    }
    pintar(`${cabecera()}<main class="contenido"><div class="tarjeta">
        <h1>${esc(juego.meta.titulo)}</h1>
        <p class="nota">${resumen}</p>
        <form id="entrada" class="campo" novalidate>${formulario}<p class="error" role="alert">${esc(error)}</p></form>
      </div></main>`, "bienvenida");

    const mas = document.getElementById("mas");
    if (mas) mas.onclick = () => {
      const caja = document.getElementById("equipos");
      if (caja.children.length < 6) caja.insertAdjacentHTML("beforeend", campoEquipo(caja.children.length));
      if (caja.children.length >= 6) mas.hidden = true;
    };
    document.getElementById("entrada").onsubmit = (e) => { e.preventDefault(); entrar(); };
  }

  const campoEquipo = (i) => `<input class="equipo" maxlength="40" autocomplete="off" aria-label="Nombre del equipo ${i + 1}" placeholder="Equipo ${i + 1}" style="--color:${COLORES_EQUIPO[i]}">`;

  async function entrar() {
    const boton = document.getElementById("empezar");
    boton.disabled = true;
    try {
      if (VISTA) {
        estado = nuevoEstado([{ nombre: "Vista previa", intento: null, preguntas: null }]);
      } else if (salon) {
        const nombres = [...document.querySelectorAll(".equipo")].map((c) => c.value.trim()).filter(Boolean);
        if (nombres.length < 2) throw new Error("Escriban el nombre de al menos dos equipos.");
        const r = await pedir("/participante", { equipos: nombres });
        estado = nuevoEstado(r.equipos);
      } else {
        const nombre = document.getElementById("nombre").value.trim();
        if (!nombre) throw new Error("Escribe tu nombre para empezar.");
        const r = await pedir("/participante", { nombre });
        estado = nuevoEstado([{ nombre: r.nombre, intento: r.intento, preguntas: null, respondidas: r.respondidas }]);
      }
      guardar();
      continuar();
    } catch (e) {
      if (e.codigo === 410) return pantallaError(e);
      pantallaBienvenida(e.name === "AbortError" || e instanceof TypeError ? "No hay conexión. Inténtalo de nuevo." : e.message);
    }
  }

  function nuevoEstado(jugadores) {
    const respuestas = {};
    jugadores.forEach((j, i) => Object.entries(j.respondidas || {}).forEach(([pid, opcion]) => {
      respuestas[pid] = { opcion, tiempo_ms: 0, pistas: 0, jugador: i, enviada: true };
    }));
    return {
      jugadores: jugadores.map((j) => ({ nombre: j.nombre, intento: j.intento, preguntas: j.preguntas || null })),
      respuestas, inicio: Date.now(), terminado: false, resultados: null,
    };
  }

  const jugadorDe = (pid) => {
    if (estado.jugadores.length === 1) return 0;
    const i = estado.jugadores.findIndex((j) => j.preguntas && j.preguntas.includes(pid));
    return i < 0 ? 0 : i;
  };

  function continuar() {
    const siguiente = preguntas.findIndex((p) => !(p.id in estado.respuestas));
    if (siguiente < 0) return terminar();
    iniciarReloj();
    const p = preguntas[siguiente];
    if (p.primeraDelNivel) pantallaNivel(siguiente); else pantallaPregunta(siguiente);
  }

  // ---------- tiempo límite ----------

  function segundosRestantes() {
    const limite = juego.meta.tiempo_limite_seg;
    if (!limite || VISTA) return null;
    return Math.max(0, limite - Math.floor((Date.now() - estado.inicio) / 1000));
  }

  function pintarTiempo() {
    const s = segundosRestantes();
    const caja = document.getElementById("tiempo");
    if (caja && s !== null) {
      caja.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
      caja.parentElement.classList.toggle("poco", s <= 60);
    }
    return s;
  }

  function iniciarReloj() {
    if (reloj || segundosRestantes() === null) return;
    reloj = setInterval(() => {
      if (pintarTiempo() <= 0) { clearInterval(reloj); reloj = null; terminar(true); }
    }, 1000);
  }

  // ---------- nivel ----------

  function pantallaNivel(indice) {
    const nivel = juego.niveles[preguntas[indice].nivel];
    const modo = modoDe(preguntas[indice]);
    callar();
    pintar(`${cabecera()}<main class="contenido"><div class="tarjeta">
        <p class="etiqueta">Nivel ${preguntas[indice].nivel + 1} de ${juego.niveles.length}</p>
        <h1>${esc(nivel.titulo)}</h1>
        ${nivel.explicacion && !evaluacion ? `<p class="explicacion">${esc(nivel.explicacion)}</p>` : ""}
        ${modo === "botones" ? "" : `<div class="como-jugar"><div class="como-mascota">${D.mascota(juego.tema_visual.mascota)}</div><p><b>${M.NOMBRE[modo]}.</b> ${M.COMO[modo]}</p></div>`}
        <button class="boton" id="vamos" data-foco>${modo === "botones" ? "Vamos" : "A jugar"}</button>
      </div></main>`, "nivel");
    document.getElementById("vamos").onclick = () => pantallaPregunta(indice);
  }

  // ---------- pregunta ----------

  function camino(indice) {
    let puntos = "";
    preguntas.forEach((p, i) => {
      const r = estado.respuestas[p.id];
      const clase = i === indice ? "aqui" : r ? "hecha" : "";
      puntos += `${i && p.primeraDelNivel ? '<span class="corte"></span>' : ""}<span class="punto ${clase}">${i === indice ? D.mascota(juego.tema_visual.mascota) : ""}</span>`;
    });
    return `<div class="camino" role="progressbar" aria-valuemin="1" aria-valuemax="${preguntas.length}" aria-valuenow="${indice + 1}" aria-label="Pregunta ${indice + 1} de ${preguntas.length}">${puntos}</div>`;
  }

  function pantallaPregunta(indice) {
    const p = preguntas[indice];
    const quien = jugadorDe(p.id);
    const inicio = Date.now();
    let pistas = 0;
    callar();

    const turno = salon ? `<p class="turno" style="--color:${COLORES_EQUIPO[quien]}">Turno de <b>${esc(estado.jugadores[quien].nombre)}</b></p>` : "";
    const tiempo = segundosRestantes() === null ? "" : `<span class="tiempo">${D.icono("reloj")}<span id="tiempo"></span></span>`;
    const hayPistas = !evaluacion && p.pistas && p.pistas.length;
    const modo = modoDe(p);
    const jugando = modo !== "botones";
    const ganadas = seVeElResultado() ? `<span class="chip" id="estrellas" aria-label="${estrellas()} estrellas">${D.icono("estrella")}<b>${estrellas()}</b></span>` : "";
    pintar(`<header class="barra">${D.escenario(juego.tema_visual.escenario)}
        <div class="barra-fila"><span class="etiqueta">Pregunta ${indice + 1} de ${preguntas.length}</span><span class="barra-chips">${ganadas}${tiempo}${botonSonido()}</span></div>
        ${camino(indice)}
      </header>
      <main class="contenido">${turno}
        <div class="tarjeta">
          <div class="planteo">
            <h2 class="enunciado" id="enunciado" tabindex="-1" data-foco>${esc(p.enunciado)}</h2>
            ${D.ilustracion(p.ilustracion)}
          </div>
          <div class="ayudas">
            ${juego.meta.lectura_en_voz_alta && "speechSynthesis" in window ? `<button class="boton-suave" id="escuchar" type="button">${D.icono("sonido")}Escuchar</button>` : ""}
            ${hayPistas ? `<button class="boton-suave" id="pista" type="button">${D.icono("pista")}Dame una pista</button>` : ""}
          </div>
          <ol class="pistas" id="pistas"></ol>
          <div class="opciones ${p.tipo}${jugando ? ` arena m-${modo}` : ""}" role="group" aria-labelledby="enunciado">
            ${jugando ? `${D.escenario(juego.tema_visual.escenario)}<p class="arena-ayuda">${M.AYUDA[modo]}</p><div class="arena-mascota">${D.mascota(juego.tema_visual.mascota)}</div>` : ""}
            ${p.opciones.map((o, i) => `<button class="opcion t-${o.length <= 3 ? "corto" : o.length <= 6 ? "medio" : "largo"}" data-i="${i}"><span class="letra">${LETRAS[i]}</span><span>${esc(o)}</span></button>`).join("")}
          </div>
          <div id="resultado" class="resultado" role="status"></div>
          ${jugando ? `<button class="enlace" id="conbotones" type="button">Prefiero responder con botones</button>` : ""}
        </div>
      </main>`, jugando ? "pregunta con-juego" : "pregunta");
    pintarTiempo();

    const escuchar = document.getElementById("escuchar");
    if (escuchar) escuchar.onclick = () => hablar(`${p.enunciado}. ${p.opciones.map((o, i) => `${LETRAS[i]}: ${o.replace("/", " sobre ")}`).join(". ")}`);
    const pista = document.getElementById("pista");
    if (pista) pista.onclick = () => {
      document.getElementById("pistas").insertAdjacentHTML("beforeend", `<li>${esc(p.pistas[pistas])}</li>`);
      pistas += 1;
      if (pistas >= p.pistas.length) pista.hidden = true;
    };

    activarBotonSonido();
    if (jugando) {
      // En una evaluación se confirma lo atrapado: la nota mide lo que el niño sabe, no su puntería.
      const arena = app.querySelector(".arena");
      if (arena.getBoundingClientRect().bottom > window.innerHeight) arena.scrollIntoView({ block: "end" });
      mini = M.iniciar(modo, arena, {
        edad: juego.meta.edad,
        confirmar: evaluacion && !VISTA,
        alElegir: (i) => responder(indice, i, Date.now() - inicio, pistas),
      });
      document.getElementById("conbotones").onclick = () => { estado.conBotones = true; guardar(); pantallaPregunta(indice); };
      return;
    }
    app.querySelectorAll(".opcion").forEach((boton) => {
      boton.onclick = () => responder(indice, Number(boton.dataset.i), Date.now() - inicio, pistas);
    });
  }

  async function responder(indice, opcion, tiempo_ms, pistas) {
    const p = preguntas[indice];
    const quien = jugadorDe(p.id);
    const botones = [...app.querySelectorAll(".opcion")];
    botones.forEach((b) => { b.disabled = true; });
    botones[opcion].classList.add("elegida");
    const conbotones = document.getElementById("conbotones");
    if (conbotones) conbotones.hidden = true;
    if (mini) mini.detener(opcion);
    callar();
    sonar("toque");

    const registro = { opcion, tiempo_ms, pistas, jugador: quien, enviada: false };
    estado.respuestas[p.id] = registro;
    guardar();

    const cuerpo = { pregunta_id: p.id, opcion, tiempo_ms, pistas };
    if (!VISTA) cuerpo.intento = estado.jugadores[quien].intento;
    let veredicto = null;
    try {
      veredicto = await pedir("/respuesta", cuerpo);
      registro.enviada = true;
      if (veredicto.correcta !== undefined) registro.veredicto = veredicto;
      guardar();
    } catch (e) {
      if (e.codigo === 410) return pantallaError(e);
      // Sin red: la respuesta ya quedó en el teléfono y viaja con el lote final.
    }

    const caja = document.getElementById("resultado");
    const siguiente = `<button class="boton" id="seguir" data-foco>${indice + 1 < preguntas.length ? "Siguiente" : "Terminar"}</button>`;
    if (veredicto && veredicto.correcta !== undefined && (!evaluacion || VISTA)) {
      botones[veredicto.correcta_idx].classList.add("correcta");
      if (!veredicto.correcta) botones[opcion].classList.add("incorrecta");
      const seguidas = racha();
      const animo = veredicto.correcta && seguidas >= 2 ? `<p class="racha">${seguidas} seguidas. ¡Vas con todo!</p>` : "";
      caja.innerHTML = `<p class="${veredicto.correcta ? "bien" : "mal"}">${D.icono(veredicto.correcta ? "bien" : "mal")}<span>${esc(veredicto.retroalimentacion || (veredicto.correcta ? "Correcto." : "Esa no era."))}</span></p>${animo}${siguiente}`;
      sonar(veredicto.correcta ? "bien" : "mal");
      if (mini) mini.celebrar(veredicto.correcta);
      const marcador = document.getElementById("estrellas");
      if (marcador) {
        marcador.querySelector("b").textContent = estrellas();
        marcador.setAttribute("aria-label", `${estrellas()} estrellas`);
        if (veredicto.correcta) { marcador.classList.add("sube"); confeti(botones[veredicto.correcta_idx]); }
      }
    } else {
      caja.innerHTML = `<p class="guardada">${veredicto ? "Respuesta guardada." : "Respuesta guardada en este teléfono."}</p>${siguiente}`;
    }
    const seguir = document.getElementById("seguir");
    seguir.focus({ preventScroll: true });
    if (seguir.getBoundingClientRect().bottom > window.innerHeight) seguir.scrollIntoView({ block: "end", behavior: "smooth" });
    seguir.onclick = continuar;
  }

  // ---------- final ----------

  let enviando = false;

  async function terminar(porTiempo = false) {
    if (enviando) return;
    enviando = true;
    try { await cerrarPartida(porTiempo); } finally { enviando = false; }
  }

  async function cerrarPartida(porTiempo) {
    if (reloj) { clearInterval(reloj); reloj = null; }
    callar();
    estado.terminado = true;
    estado.porTiempo = porTiempo || estado.porTiempo || false;
    guardar();
    if (VISTA) {
      const propias = preguntas.map((p) => ({ pregunta_id: p.id, opcion: estado.respuestas[p.id]?.opcion ?? null, ...(estado.respuestas[p.id]?.veredicto || { correcta: false, retroalimentacion: "" }) }));
      estado.resultados = [{ aciertos: propias.filter((d) => d.correcta).length, total: preguntas.length, detalle: propias }];
      return pantallaFinal();
    }
    pintar(`<div class="centro"><p class="aviso">Guardando tus respuestas…</p></div>`);
    try {
      const resultados = [];
      for (let i = 0; i < estado.jugadores.length; i++) {
        const respuestas = Object.entries(estado.respuestas)
          .filter(([, r]) => r.jugador === i)
          .map(([pregunta_id, r]) => ({ pregunta_id, opcion: r.opcion, tiempo_ms: r.tiempo_ms, pistas: r.pistas }));
        resultados.push(await pedir("/lote", { intento: estado.jugadores[i].intento, respuestas }));
      }
      estado.resultados = resultados;
      guardar();
      pantallaFinal();
    } catch (e) {
      if (e.codigo === 410) { estado.resultados = null; return pantallaPendiente(true); }
      pantallaPendiente(false);
    }
  }

  function pantallaPendiente(cerrado) {
    pintar(`${cabecera()}<main class="contenido"><div class="tarjeta">
        <h1>${cerrado ? "El juego cerró" : "Tus respuestas están a salvo"}</h1>
        <p>${cerrado ? "El juego cerró antes de que llegaran tus últimas respuestas. Avísale a tu profe."
                     : "No hay conexión en este momento. Quedaron guardadas en este teléfono: no cierres esta página."}</p>
        ${cerrado ? "" : `<button class="boton" id="enviar" data-foco>Enviar ahora</button>`}
      </div></main>`, "final");
    const enviar = document.getElementById("enviar");
    if (enviar) {
      enviar.onclick = () => terminar();
      window.addEventListener("online", () => terminar(), { once: true });
    }
  }

  function pantallaFinal() {
    const res = estado.resultados;
    let cuerpo;
    if (estado.jugadores.length > 1) {
      const tabla = estado.jugadores
        .map((j, i) => ({ nombre: j.nombre, color: COLORES_EQUIPO[i], ...res[i] }))
        .sort((a, b) => b.aciertos / (b.total || 1) - a.aciertos / (a.total || 1));
      cuerpo = `<h1>¡Terminaron!</h1><ol class="marcador">${tabla.map((t) =>
        `<li style="--color:${t.color}"><b>${esc(t.nombre)}</b><span>${t.aciertos} de ${t.total}</span></li>`).join("")}</ol>`;
    } else {
      const r = res[0];
      const nombre = VISTA ? "" : `, ${esc(estado.jugadores[0].nombre)}`;
      cuerpo = `<h1>¡Terminaste${nombre}!</h1>
        ${estado.porTiempo ? `<p class="nota">Se acabó el tiempo.</p>` : ""}
        <p class="puntaje"><b>${r.aciertos}</b> de ${r.total} respuestas correctas</p>
        <div class="estrellas" aria-hidden="true">${preguntas.map((p) => {
          const d = r.detalle.find((x) => x.pregunta_id === p.id);
          return `<span class="${d && d.correcta ? "si" : "no"}"></span>`;
        }).join("")}</div>`;
    }
    const repaso = res.length === 1 ? `<h2>Repaso</h2><ol class="repaso">${res[0].detalle.map((d) => {
      const p = preguntas.find((x) => x.id === d.pregunta_id);
      const tuya = d.opcion === null || d.opcion === undefined ? "Sin responder" : p.opciones[d.opcion];
      return `<li class="${d.correcta ? "bien" : "mal"}"><p>${esc(p.enunciado)}</p>
        <p class="nota">Tu respuesta: <b>${esc(tuya)}</b>${d.correcta || d.correcta_idx === undefined ? "" : ` · Correcta: <b>${esc(p.opciones[d.correcta_idx])}</b>`}</p>
        ${!d.correcta && d.retroalimentacion ? `<p class="nota">${esc(d.retroalimentacion)}</p>` : ""}</li>`;
    }).join("")}</ol>` : "";
    pintar(`${cabecera()}<main class="contenido"><div class="tarjeta">${cuerpo}
        <p class="nota">${VISTA ? "Así lo verán tus alumnos." : "Ya puedes cerrar esta página."}</p>
        <button class="boton-suave" id="otra">${VISTA ? "Probar otra vez" : "Jugar otra vez"}</button>
      </div>${repaso ? `<div class="tarjeta">${repaso}</div>` : ""}</main>`, "final");
    document.getElementById("otra").onclick = () => { borrar(); estado = null; pantallaBienvenida(); };
    if (!estado.celebrado) {
      estado.celebrado = true;
      guardar();
      sonar("final");
      confeti(app.querySelector(".portada-mascota"), 40);
    }
  }

  iniciar();
})();
