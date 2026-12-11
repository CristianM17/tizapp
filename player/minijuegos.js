/* Tizapp: minijuegos. Otra forma de dar la misma respuesta.
   Las opciones siguen siendo los botones de siempre (con teclado o lector de pantalla se eligen igual),
   pero aquí se mueven por una escena y el niño juega para alcanzarlas:
   - atrapar: caen del cielo y se mueve la mascota para recibir la correcta.
   - globos:  suben flotando y se toca el globo que la lleva.
   Lo que se envía al servidor es lo mismo que con botones: el número de la opción. */
(function () {
  "use strict";

  // Una opción más larga que esto no cabe en la pieza que se mueve: ese nivel se juega con botones.
  const LIMITE = { atrapar: 16, globos: 12 };
  const NOMBRE = { atrapar: "Atrapa la respuesta", globos: "Revienta el globo" };
  const COMO = {
    atrapar: "Las respuestas caen del cielo. Mueve a tu mascota con el dedo y recibe la correcta. Esquiva las demás.",
    globos: "Las respuestas suben en globos. Toca el globo que lleva la correcta antes de que se escape.",
  };
  const AYUDA = { atrapar: "Arrastra para mover a tu mascota", globos: "Toca el globo correcto" };

  const sinMovimiento = () => !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
  const disponible = (nombre, opciones) =>
    Object.prototype.hasOwnProperty.call(LIMITE, nombre) && !sinMovimiento() && opciones.every((o) => String(o).length <= LIMITE[nombre]);
  const ritmo = (edad) => (edad <= 7 ? 0.75 : edad <= 10 ? 1 : 1.2);
  const poner = (e, x, y) => { e.style.transform = `translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,0)`; };
  const barajar = (lista) => {
    const a = lista.slice();
    for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
    return a;
  };

  // ---------- atrapar ----------

  function atrapar(k) {
    const { piezas, mascota, arena } = k;
    const n = piezas.length;
    let W = arena.clientWidth, H = arena.clientHeight;
    const lado = mascota.offsetWidth || 64;
    const alto = Math.max(...piezas.map((p) => p.h));
    const hueco = Math.max(alto + 34, (H + alto) / n);        // distancia entre una pieza y la siguiente
    let mx = W / 2, objetivo = W / 2, movido = false, ultimo = W / 2;

    const carril = (p) => {
      const min = p.w / 2 + 6, max = Math.max(min, W - p.w / 2 - 6);
      let cx = min;
      for (let intento = 0; intento < 8; intento++) {
        cx = min + Math.random() * (max - min);
        if (Math.abs(cx - ultimo) > W * 0.2) break;           // que no caiga donde cayó la anterior
      }
      ultimo = cx;
      p.x = cx - p.w / 2;
    };
    const mover = (x) => {
      objetivo = Math.max(lado / 2, Math.min(W - lado / 2, x));
      if (!movido) { movido = true; arena.classList.add("jugando"); }
    };

    barajar(piezas).forEach((p, j) => { carril(p); p.y = 14 - j * hueco; });
    k.escuchar(arena, "pointerdown", (e) => mover(e.clientX - arena.getBoundingClientRect().left));
    k.escuchar(arena, "pointermove", (e) => mover(e.clientX - arena.getBoundingClientRect().left));
    k.escuchar(document, "keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      mover(objetivo + (e.key === "ArrowLeft" ? -1 : 1) * W * 0.16);
    });
    k.escuchar(window, "resize", () => { W = arena.clientWidth; H = arena.clientHeight; });

    return {
      alTocar: () => {},                                      // tocar una pieza solo lleva a la mascota hacia allá
      soltar(i) {
        const p = piezas.find((x) => x.i === i);
        p.y = Math.min(...piezas.map((x) => x.y)) - hueco;
        carril(p);
      },
      paso(dt) {
        const manos = H - lado - 10;
        mx += Math.max(-640 * dt, Math.min(640 * dt, objetivo - mx));
        poner(mascota, mx - lado / 2, 0);
        const caida = H * 0.2 * k.ritmo;
        for (const p of piezas) {
          p.y += caida * dt;
          if (p.y > H + 4) { p.y = Math.min(...piezas.map((x) => x.y)) - hueco; carril(p); }
          poner(p.b, p.x, p.y);
          const pie = p.y + p.h;
          // Hasta que el niño no se mueve nada se atrapa: así ninguna respuesta le cae encima sin querer.
          if (movido && pie >= manos + 8 && pie <= manos + 44 && Math.abs(p.x + p.w / 2 - mx) <= p.w / 2 + lado * 0.2) {
            return k.elegir(p.i, true);
          }
        }
      },
      reposo() {
        piezas.forEach((p) => poner(p.b, (W - p.w) / 2, 12 + p.i * (alto + 8)));
        poner(mascota, W - lado - 12, 0);
      },
    };
  }

  // ---------- globos ----------

  function globos(k) {
    const { piezas, mascota, arena } = k;
    const n = piezas.length;
    let W = arena.clientWidth, H = arena.clientHeight;
    const ancho = piezas[0].w, alto = piezas[0].h;
    const vuelta = Math.max(H + alto + 12, n * alto * 0.85);  // lo que recorre un globo antes de volver a salir
    const carriles = barajar([...Array(n).keys()]);
    piezas.forEach((p, j) => {
      p.cx = (W * (carriles[j] + 0.5)) / n;
      p.fase = Math.random() * 6.28;
      p.y = H * 0.16 + (j * vuelta) / n;
    });
    poner(mascota, 10, 0);
    const aviso = setTimeout(() => arena.classList.add("jugando"), 2600);
    k.limpiar.push(() => clearTimeout(aviso));
    k.escuchar(window, "resize", () => { W = arena.clientWidth; H = arena.clientHeight; });

    return {
      alTocar(i) {
        arena.classList.add("jugando");
        k.elegir(i, true);
      },
      soltar() {},
      paso(dt, t) {
        const sube = H * 0.17 * k.ritmo;
        for (const p of piezas) {
          p.y -= sube * dt;
          if (p.y < -alto - 6) p.y += vuelta;
          const x = p.cx - ancho / 2 + Math.sin(t * 1.4 + p.fase) * 10;
          poner(p.b, Math.max(4, Math.min(W - ancho - 4, x)), p.y);
        }
      },
      reposo() {
        const columnas = n <= 2 ? n : 2;
        piezas.forEach((p) => {
          const fila = Math.floor(p.i / columnas);
          const solo = n % columnas === 1 && p.i === n - 1;   // el que queda solo en la última fila va al centro
          const columna = solo ? (columnas - 1) / 2 : p.i % columnas;
          poner(p.b, W / 2 + (columna - (columnas - 1) / 2) * (ancho + 14) - ancho / 2, 14 + fila * (alto + 10));
        });
      },
    };
  }

  const MECANICAS = { atrapar, globos };

  // ---------- lo común ----------

  function confirmar(arena, texto, si, no) {
    const caja = document.createElement("div");
    caja.className = "arena-confirma";
    caja.innerHTML = `<p>¿Tu respuesta es <b></b>?</p><button class="boton" type="button">Sí, esa es</button><button class="boton-suave" type="button">Elegir otra</button>`;
    caja.querySelector("b").textContent = texto;
    const [afirma, niega] = caja.querySelectorAll("button");
    afirma.onclick = () => { caja.remove(); si(); };
    niega.onclick = () => { caja.remove(); no(); };
    arena.appendChild(caja);
    afirma.focus({ preventScroll: true });
  }

  /* Pone a andar el minijuego sobre una arena ya pintada.
     opciones: { edad, confirmar (pedir "¿esa es?" antes de dar por hecha la respuesta), alElegir(i) } */
  function iniciar(nombre, arena, opciones) {
    const botones = [...arena.querySelectorAll(".opcion")];
    const mascota = arena.querySelector(".arena-mascota");
    const limpiar = [];
    let vivo = true, pausa = false, cuadro = 0, antes = 0;

    const k = {
      arena, mascota, limpiar,
      ritmo: ritmo(opciones.edad),
      piezas: botones.map((b, i) => ({ b, i, x: 0, y: 0, w: b.offsetWidth, h: b.offsetHeight })),
      escuchar(quien, evento, f) { quien.addEventListener(evento, f); limpiar.push(() => quien.removeEventListener(evento, f)); },
      elegir(i, jugando) {
        if (!vivo || pausa) return;
        if (opciones.confirmar && jugando) {
          pausa = true;
          return confirmar(arena, botones[i].lastElementChild.textContent,
            () => { pausa = false; opciones.alElegir(i); },
            () => { pausa = false; antes = 0; mecanica.soltar(i); });
        }
        opciones.alElegir(i);
      },
    };
    const mecanica = MECANICAS[nombre](k);

    // Un clic sin puntero (teclado, lector de pantalla, una prueba automática) elige sin tener que jugar.
    botones.forEach((b, i) => { b.onclick = (e) => (e.detail === 0 ? k.elegir(i, false) : mecanica.alTocar(i)); });

    const girar = (t) => {
      if (!vivo) return;
      const dt = antes ? Math.min(0.05, (t - antes) / 1000) : 0;
      antes = t;
      if (!pausa) mecanica.paso(dt, t / 1000);
      if (vivo) cuadro = requestAnimationFrame(girar);
    };
    mecanica.paso(0, 0);
    cuadro = requestAnimationFrame(girar);

    return {
      /* Detiene el juego. Con una opción elegida, las piezas se acomodan para mostrar el resultado. */
      detener(elegida) {
        if (!vivo) return;
        vivo = false;
        cancelAnimationFrame(cuadro);
        limpiar.forEach((f) => f());
        if (elegida === undefined || !arena.isConnected) return;
        arena.classList.add("jugando", "reposo");
        mecanica.reposo();
      },
      celebrar(acerto) { mascota.classList.add(acerto ? "feliz" : "triste"); },
    };
  }

  window.Minijuegos = { disponible, iniciar, sinMovimiento, NOMBRE, COMO, AYUDA, LIMITE };
})();
