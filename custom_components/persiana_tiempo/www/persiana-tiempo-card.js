// Tarjeta de la persiana por tiempo, con su calibracion. Uso:
//   type: custom:persiana-tiempo-card
//   entity: cover.mi_persiana
//   sensor_medio: binary_sensor.xxx   (opcional, solo se dibuja: no corrige la altura)
//   altura_medio: 58                  (opcional, % de altura donde está ese sensor)
//
// Sale en el idioma de cada usuario: español o, para todos los demas, ingles.
(() => {
  const SVG = "http://www.w3.org/2000/svg";

  // Que hace cada paso. Sus textos estan en TEXTOS[idioma].pasos.
  const PASOS = {
    bajar: { n: 1, accion: "mover" },
    cerrar_1: { n: 1, accion: "marcar" },
    subir: { n: 2, accion: "mover" },
    despegar: { n: 2, accion: "marcar", sensor: true },
    arriba: { n: 3, accion: "marcar" },
    bajar_2: { n: 4, accion: "mover" },
    tocar: { n: 4, accion: "marcar", sensor: true },
    cerrar_2: { n: 5, accion: "marcar" },
    mitad: { n: 6, accion: "mover", saltar: true },
    medir: { n: 6, medidas: true, saltar: true },
    pared: { n: 7, accion: "marcar", saltar: true },
    fin: { accion: "guardar" },
    error: {},
  };
  // Un toldo no tiene lamas, metro ni pared.
  const PASOS_TOLDO = {
    bajar: { n: 1, accion: "mover" },
    cerrar_1: { n: 1, accion: "marcar" },
    subir: { n: 2, accion: "mover" },
    arriba: { n: 2, accion: "marcar" },
    bajar_2: { n: 3, accion: "mover" },
    tocar: { n: 3, accion: "marcar", sensor: true },
    fin: { accion: "guardar" },
    error: {},
  };

  const TEXTOS = {
    es: {
      pc: (n) => `${n} %`,
      segundos: (x) => `${x.toFixed(1).replace(".", ",")} s`,
      tarjeta: "Persiana por tiempo",
      descripcion: "Persiana dibujada, con porcentaje y calibración",
      editor: {
        entity: "Persiana",
        name: "Nombre (opcional)",
        sensor_medio: "Sensor del medio (opcional, solo se dibuja)",
        altura_medio: "Altura del sensor del medio",
      },
      falta_entity: "Elige la persiana ('entity')",
      dibujo: "Dibujo de la persiana",
      altura: "Altura de la persiana",
      subir: "Subir",
      parar: "Parar",
      bajar: "Bajar",
      rendijas: "Rendijas",
      calibrar: "Calibrar la persiana",
      recalibrar: "Volver a calibrar",
      no_enviada: "No se ha podido enviar la orden",
      no_disponible: "no disponible",
      suelta: "suelta para moverla",
      falta_calibrar: "falta calibrarla",
      sin_posicion: "súbela o bájala del todo una vez",
      va_al: (n) => `va al ${n} %`,
      abierta: "abierta",
      tocando: "tocando abajo",
      fases: {}, // Ya llegan en español.
      paso_de: (n) => `Paso ${n} de 7`,
      lo_marca_sensor: "El sensor de abajo lo marca solo.",
      altura_total: "Altura total (cm)",
      abierto_ahora: "Abierto ahora (cm)",
      faltan_medidas: "Escribe las dos medidas en centímetros",
      guardar_medidas: "Guardar medidas",
      espera_parada: "Espera a que se pare…",
      arrancando: "Arrancando…",
      saltar: "Saltar este paso",
      cancelar: "Parar y cancelar",
      salir: "Salir",
      de_nuevo: "Empezar de nuevo",
      error: "Algo ha fallado. Repite la calibración.",
      resumen: (l, s, b) => `Lamas ${l} · subida ${s} · bajada ${b}`,
      corte_justo:
        "El interruptor cortó mientras medías. Comprueba en Smart Life que su tiempo supera en 2 o 3 segundos al recorrido completo.",
      // [texto, boton]
      pasos: {
        bajar: [
          "Ponte delante de la persiana. Primero hay que bajarla del todo.",
          "Bajar del todo",
        ],
        cerrar_1: [
          "Espera a que esté cerrada del todo, con las lamas juntas y el motor parado.",
          "Ya está cerrada",
        ],
        subir: [
          "Ahora va a subir. Primero se separan las lamas y luego despega de abajo: fíjate en el borde inferior.",
          "Empezar a subir",
        ],
        despegar: [
          "Pulsa justo cuando el borde de abajo empiece a levantarse.",
          "¡Ya despega!",
        ],
        arriba: ["Pulsa en cuanto el motor se pare arriba.", "¡Ya está arriba!"],
        bajar_2: [
          "Ahora va a bajar. Fíjate en cuándo el borde toca abajo.",
          "Empezar a bajar",
        ],
        tocar: [
          "Pulsa justo cuando el borde toque abajo, aunque el motor siga.",
          "¡Ya toca!",
        ],
        cerrar_2: [
          "Pulsa en cuanto las lamas estén juntas y el motor se pare.",
          "¡Ya está cerrada!",
        ],
        mitad: [
          "Con un metro queda más exacta. La persiana sube hacia la mitad y mides lo que queda abierto.",
          "Subir hacia la mitad",
        ],
        medir: ["Mide en centímetros la altura total del hueco y lo que hay abierto ahora."],
        pared: [
          "Último paso: pulsa A LA VEZ Subir en el interruptor de la pared y este botón. Así se mide cuánto tarda en avisar.",
          "¡Pulsado!",
        ],
        fin: ["Terminado. Al guardar, la persiana baja del todo.", "Guardar"],
      },
      errores: {
        corte:
          "El motor se ha parado antes de llegar. Puede que el interruptor corte demasiado pronto: aumenta su tiempo en la app Smart Life y repite.",
        sin_aviso:
          "El interruptor no ha avisado de que se movía. Comprueba que tiene conexión y repite.",
        caducado: "Ha pasado demasiado tiempo en un paso. Repite la calibración.",
        ajena: "Alguien ha movido la persiana desde otro sitio. Repite la calibración.",
        recorrido: "El recorrido medido es demasiado corto o demasiado largo. Repite.",
        distintos:
          "La subida y la bajada salen muy distintas. Alguna pulsación llegó tarde: repite.",
        lamas: "El tiempo de las lamas no cuadra al subir y al bajar. Repite con calma.",
      },
      // Lo que cambia en un toldo.
      toldo: {
        dibujo: "Dibujo del toldo",
        altura: "Salida del toldo",
        subir: "Sacar",
        bajar: "Recoger",
        calibrar: "Calibrar el toldo",
        sin_posicion: "sácalo o recógelo del todo una vez",
        abierta: "fuera",
        tocando: "recogido",
        paso_de: (n) => `Paso ${n} de 3`,
        lo_marca_sensor: "El sensor de recogido lo marca solo.",
        resumen: (l, s, b) => `Salir ${s} · recoger ${b}`,
        pasos: {
          bajar: [
            "Ponte donde veas el toldo. Primero hay que recogerlo del todo.",
            "Recoger del todo",
          ],
          cerrar_1: ["Espera a que esté recogido del todo y el motor parado.", "Ya está recogido"],
          subir: ["Ahora va a salir hasta el final.", "Empezar a sacarlo"],
          arriba: ["Pulsa en cuanto el motor se pare fuera del todo.", "¡Ya está fuera!"],
          bajar_2: ["Ahora se va a recoger.", "Empezar a recoger"],
          tocar: ["Pulsa en cuanto esté recogido del todo y el motor se pare.", "¡Ya está recogido!"],
          fin: ["Terminado. Al guardar, el toldo se recoge del todo.", "Guardar"],
        },
        errores: {
          ajena: "Alguien ha movido el toldo desde otro sitio. Repite la calibración.",
          recorrido: "El recorrido medido es demasiado corto o demasiado largo. Repite.",
          distintos: "La salida y la recogida salen muy distintas. Alguna pulsación llegó tarde: repite.",
          caducado: "Ha pasado demasiado tiempo en un paso. Repite la calibración.",
        },
      },
    },
    en: {
      pc: (n) => `${n}%`,
      segundos: (x) => `${x.toFixed(1)} s`,
      tarjeta: "Time-based shutter",
      descripcion: "A drawn shutter with percentage and calibration",
      editor: {
        entity: "Shutter",
        name: "Name (optional)",
        sensor_medio: "Middle sensor (optional, only drawn)",
        altura_medio: "Height of the middle sensor",
      },
      falta_entity: "Choose the shutter ('entity')",
      dibujo: "Drawing of the shutter",
      altura: "Shutter height",
      subir: "Up",
      parar: "Stop",
      bajar: "Down",
      rendijas: "Vent",
      calibrar: "Calibrate the shutter",
      recalibrar: "Calibrate again",
      no_enviada: "The command could not be sent",
      no_disponible: "unavailable",
      suelta: "release to move it",
      falta_calibrar: "needs calibration",
      sin_posicion: "move it fully up or down once",
      va_al: (n) => `going to ${n}%`,
      abierta: "open",
      tocando: "touching the bottom",
      // El atributo "fase" llega en español: se traduce aqui.
      fases: {
        calibrando: "calibrating",
        "sin calibrar": "not calibrated",
        "poniéndose a cero": "re-zeroing",
        "posición desconocida": "unknown position",
        "separando lamas": "slats opening",
        subiendo: "going up",
        "juntando lamas": "slats closing",
        bajando: "going down",
        "cerrada del todo": "fully closed",
        "abajo con rendijas": "down, slats open",
        "abierta del todo": "fully open",
        parada: "stopped",
        saliendo: "extending",
        "recogiéndose": "retracting",
        recogido: "retracted",
        "fuera del todo": "fully extended",
        parado: "stopped",
      },
      paso_de: (n) => `Step ${n} of 7`,
      lo_marca_sensor: "The bottom sensor marks it by itself.",
      altura_total: "Total height (cm)",
      abierto_ahora: "Open now (cm)",
      faltan_medidas: "Enter both measurements in centimetres",
      guardar_medidas: "Save measurements",
      espera_parada: "Wait for it to stop…",
      arrancando: "Starting…",
      saltar: "Skip this step",
      cancelar: "Stop and cancel",
      salir: "Exit",
      de_nuevo: "Start again",
      error: "Something went wrong. Repeat the calibration.",
      resumen: (l, s, b) => `Slats ${l} · up ${s} · down ${b}`,
      corte_justo:
        "The switch cut off while you were measuring. Check in Smart Life that its run time is 2 or 3 seconds longer than the full travel.",
      pasos: {
        bajar: [
          "Stand in front of the shutter. First it has to go all the way down.",
          "Lower it fully",
        ],
        cerrar_1: [
          "Wait until it is fully closed, with the slats together and the motor stopped.",
          "It's closed",
        ],
        subir: [
          "Now it will go up. The slats open first and then it lifts off: watch the bottom edge.",
          "Start going up",
        ],
        despegar: ["Press just as the bottom edge starts to lift.", "It's lifting!"],
        arriba: ["Press as soon as the motor stops at the top.", "It's at the top!"],
        bajar_2: [
          "Now it will go down. Watch for the moment the edge touches the bottom.",
          "Start going down",
        ],
        tocar: [
          "Press just as the edge touches the bottom, even if the motor keeps running.",
          "It's touching!",
        ],
        cerrar_2: [
          "Press as soon as the slats are together and the motor stops.",
          "It's closed!",
        ],
        mitad: [
          "A tape measure makes it more accurate. The shutter goes up towards the middle and you measure the open part.",
          "Go towards the middle",
        ],
        medir: [
          "Measure, in centimetres, the total height of the opening and how much is open now.",
        ],
        pared: [
          "Last step: press Up on the wall switch and this button AT THE SAME TIME. This measures how long the switch takes to report.",
          "Pressed!",
        ],
        fin: ["Done. When you save, the shutter goes all the way down.", "Save"],
      },
      errores: {
        corte:
          "The motor stopped before getting there. The switch may cut off too early: increase its run time in the Smart Life app and repeat.",
        sin_aviso:
          "The switch didn't report that it was moving. Check that it is online and repeat.",
        caducado: "One step took too long. Repeat the calibration.",
        ajena: "Someone moved the shutter from somewhere else. Repeat the calibration.",
        recorrido: "The measured travel is too short or too long. Repeat.",
        distintos: "The up and down times are very different. One press came late: repeat.",
        lamas: "The slat times going up and down don't match. Repeat without rushing.",
      },
      toldo: {
        dibujo: "Drawing of the awning",
        altura: "Awning extension",
        subir: "Extend",
        bajar: "Retract",
        calibrar: "Calibrate the awning",
        sin_posicion: "extend or retract it fully once",
        abierta: "extended",
        tocando: "retracted",
        paso_de: (n) => `Step ${n} of 3`,
        lo_marca_sensor: "The retracted sensor marks it by itself.",
        resumen: (l, s, b) => `Extend ${s} · retract ${b}`,
        pasos: {
          bajar: [
            "Stand where you can see the awning. First it has to be fully retracted.",
            "Retract fully",
          ],
          cerrar_1: ["Wait until it is fully retracted and the motor has stopped.", "It's retracted"],
          subir: ["Now it will extend all the way.", "Start extending"],
          arriba: ["Press as soon as the motor stops, fully extended.", "It's out!"],
          bajar_2: ["Now it will retract.", "Start retracting"],
          tocar: ["Press as soon as it is fully retracted and the motor stops.", "It's retracted!"],
          fin: ["Done. When you save, the awning retracts fully.", "Save"],
        },
        errores: {
          ajena: "Someone moved the awning from somewhere else. Repeat the calibration.",
          recorrido: "The measured travel is too short or too long. Repeat.",
          distintos: "The extend and retract times are very different. One press came late: repeat.",
          caducado: "One step took too long. Repeat the calibration.",
        },
      },
    },
  };

  const idioma = (codigo) => (/^es\b/i.test(codigo || "") ? "es" : "en");
  // Donde no llega el usuario (editor y lista de tarjetas) vale el de la pagina.
  const textosPagina = () =>
    TEXTOS[idioma(document.documentElement.lang || navigator.language)];

  class PersianaTiempoCard extends HTMLElement {
    static getStubConfig(hass) {
      const e = Object.keys(hass.entities || {}).find(
        (id) => hass.entities[id].platform === "persiana_tiempo"
      );
      return { entity: e || "" };
    }

    static getConfigForm() {
      return {
        schema: [
          {
            name: "entity",
            required: true,
            selector: { entity: { filter: { integration: "persiana_tiempo", domain: "cover" } } },
          },
          { name: "name", selector: { text: {} } },
          { name: "sensor_medio", selector: { entity: { filter: { domain: "binary_sensor" } } } },
          { name: "altura_medio", selector: { number: { min: 1, max: 99, unit_of_measurement: "%" } } },
        ],
        computeLabel: (campo) => textosPagina().editor[campo.name],
      };
    }

    setConfig(config) {
      if (!config.entity) throw new Error(textosPagina().falta_entity);
      this._config = config;
      this._crear();
      this._pintar();
    }

    getCardSize() {
      return 6;
    }

    set hass(hass) {
      this._hass = hass;
      this._pintar();
    }

    _crear() {
      const raiz = this.shadowRoot || this.attachShadow({ mode: "open" });
      this._dibujado = this._pasoPintado = this._t = this._base = undefined;
      raiz.innerHTML = `
        <style>
          [hidden] { display: none !important; }
          ha-card { padding: 16px; }
          .cab, .cuerpo { display: flex; align-items: center; }
          .cab { justify-content: space-between; gap: 12px; margin-bottom: 12px; }
          .nombre { font-size: 16px; font-weight: 500; }
          .fase, .pie, .nota { color: var(--secondary-text-color); font-size: 13px; }
          .cuerpo { gap: 20px; }
          svg { width: 180px; max-width: 55%; height: auto; }
          .pc { font-size: 34px; font-weight: 500; }
          .mando { position: relative; margin: 38px 0 14px; }
          .mando input { display: block; width: 100%; margin: 0; height: 24px;
            accent-color: var(--primary-color); touch-action: pan-y; }
          .burbuja { position: absolute; bottom: 30px; transform: translateX(-50%);
            padding: 3px 9px; border-radius: 12px; background: var(--primary-color);
            color: var(--text-primary-color, #fff); font-size: 14px; font-weight: 500;
            white-space: nowrap; pointer-events: none; }
          .botones { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }
          .botones + .botones { margin-top: 8px; }
          button { padding: 10px 4px; border: 1px solid var(--divider-color);
            border-radius: 8px; background: none; color: var(--primary-text-color);
            font: inherit; font-size: 14px; cursor: pointer; }
          button:disabled { opacity: 0.45; cursor: default; }
          button.enlace { border: 0; padding: 12px 0 0; font-size: 13px;
            color: var(--secondary-text-color); text-decoration: underline; }
          button.grande { width: 100%; padding: 18px 8px; font-size: 17px; font-weight: 500;
            border: 0; background: var(--primary-color); color: var(--text-primary-color, #fff); }
          button.enlace.grande { margin-top: 12px; padding: 16px 8px; text-decoration: none; }
          .cal .texto { margin: 6px 0 14px; line-height: 1.4; }
          .cal .fila { display: flex; gap: 8px; margin-top: 10px; }
          .cal .fila button { flex: 1; }
          .cal label { flex: 1; font-size: 13px; color: var(--secondary-text-color); }
          .cal label input { box-sizing: border-box; width: 100%; margin-top: 4px; padding: 10px;
            border: 1px solid var(--divider-color); border-radius: 8px; background: none;
            color: var(--primary-text-color); font: inherit; font-size: 16px; }
          .aviso { margin-top: 10px; color: var(--error-color, #db4437); font-size: 14px; }
          #lamas rect { fill: #d3d1c7; stroke: #888780; stroke-width: 0.7; }
          .marco { fill: #85b7eb; stroke: #888780; stroke-width: 4; }
          .cajon, .punto { fill: #888780; }
          .punto.si { fill: #639922; }
          .botones.tres { grid-template-columns: repeat(3, 1fr); }
          .pared { fill: #d3d1c7; stroke: #888780; stroke-width: 0.7; }
          .hueco { fill: #85b7eb; }
          .suelo { stroke: #888780; stroke-width: 2; }
          .brazo { stroke: #888780; stroke-width: 3; stroke-linecap: round; }
          .lona { stroke: #d85a30; stroke-width: 7; stroke-linecap: round; }
          .faldon { fill: #d85a30; }
        </style>
        <ha-card>
          <div class="cab"><span class="nombre"></span><span class="fase"></span></div>
          <div class="normal">
            <div class="cuerpo">
              <svg viewBox="0 0 190 200" role="img">
                <g class="persiana">
                  <rect class="marco" x="10" y="20" width="150" height="170"></rect>
                  <line x1="85" y1="20" x2="85" y2="190" stroke="#f1efe8" stroke-width="4"></line>
                  <g id="lamas"></g>
                  <rect class="cajon" x="5" y="8" width="160" height="14" rx="3"></rect>
                  <circle class="punto" id="medio" cx="176" cy="105" r="5"></circle>
                </g>
                <g class="toldo" style="display:none">
                  <rect class="pared" x="4" y="10" width="12" height="185"></rect>
                  <rect class="hueco" x="16" y="95" width="10" height="100"></rect>
                  <line class="suelo" x1="16" y1="194" x2="186" y2="194"></line>
                  <line id="brazo" class="brazo" x1="18" y1="80" x2="18" y2="36"></line>
                  <line id="lona" class="lona" x1="18" y1="36" x2="18" y2="36"></line>
                  <rect id="faldon" class="faldon" x="14" y="34" width="8" height="20" rx="1"></rect>
                  <rect class="cajon" x="12" y="26" width="16" height="16" rx="3"></rect>
                </g>
                <circle class="punto" id="abajo" cx="176" cy="186" r="5"></circle>
              </svg>
              <div><div class="pc"></div><div class="pie"></div></div>
            </div>
            <div class="mando">
              <div class="burbuja" hidden></div>
              <input type="range" min="0" max="100" step="1">
            </div>
            <div class="botones fijos">
              <button data-p="25"></button>
              <button data-p="50"></button>
              <button data-p="75"></button>
              <button data-p="100"></button>
            </div>
            <div class="botones mueve">
              <button data-s="open_cover" data-t="subir"></button>
              <button data-s="stop_cover" data-t="parar"></button>
              <button data-s="close_cover" data-t="bajar"></button>
              <button data-s="open_cover_tilt" data-t="rendijas" class="rendijas"></button>
            </div>
            <button class="enlace" data-c="empezar"></button>
          </div>
          <div class="cal" hidden></div>
          <div class="aviso" role="alert" hidden></div>
        </ha-card>`;
      this._r = raiz;
      raiz.querySelector("ha-card").addEventListener("click", (ev) => {
        const b = ev.composedPath().find((n) => n.localName === "button");
        if (!b) return;
        if (b.dataset.p) this._mover(Number(b.dataset.p));
        else if (b.dataset.s) this._llamar("cover", b.dataset.s);
        else if (b.dataset.c) this._calibrar(b.dataset.c);
      });
      const mando = raiz.querySelector(".mando input");
      mando.addEventListener("input", () => this._arrastrar(Number(mando.value)));
      mando.addEventListener("change", () => {
        // Antes de soltar: al repintar, la barra vuelve a la altura actual.
        const valor = Number(mando.value);
        this._soltar();
        this._mover(valor);
      });
      // Si el gesto se corta (una llamada, un desplazamiento) no se queda pillada.
      mando.addEventListener("pointercancel", () => this._soltar());
      // Si se suelta donde estaba, el navegador no manda "change".
      for (const fin of ["pointerup", "touchend", "blur"])
        mando.addEventListener(fin, () =>
          setTimeout(() => this._elegido !== undefined && this._soltar(), 60)
        );
    }

    // Textos fijos: al crearla y si el usuario cambia de idioma.
    _traducir(toldo) {
      const h = this._hass;
      const base = TEXTOS[idioma((h.locale && h.locale.language) || h.language)];
      if (base === this._base && toldo === this._toldo) return;
      this._base = base;
      this._toldo = toldo;
      const t = toldo
        ? { ...base, ...base.toldo, errores: { ...base.errores, ...base.toldo.errores } }
        : base;
      this._t = t;
      this._pasoPintado = this._dibujado = undefined;
      this._r.querySelector(".persiana").style.display = toldo ? "none" : "";
      this._r.querySelector(".toldo").style.display = toldo ? "" : "none";
      this._r.querySelector(".rendijas").hidden = toldo;
      this._r.querySelector(".mueve").classList.toggle("tres", toldo);
      this._r.querySelector("svg").setAttribute("aria-label", t.dibujo);
      this._r.querySelector(".mando input").setAttribute("aria-label", t.altura);
      this._r.querySelectorAll("[data-p]").forEach((b) => {
        b.textContent = t.pc(b.dataset.p);
      });
      this._r.querySelectorAll("[data-t]").forEach((b) => {
        b.textContent = t[b.dataset.t];
      });
    }

    _arrastrar(valor) {
      this._elegido = valor;
      const b = this._r.querySelector(".burbuja");
      b.hidden = false;
      b.textContent = this._t.pc(valor);
      // El tirador mide unos 16 px: la burbuja sigue su centro.
      b.style.left = `calc(${valor}% + ${8 - valor * 0.16}px)`;
      this._pintar();
    }

    _soltar() {
      this._elegido = undefined;
      this._r.querySelector(".burbuja").hidden = true;
      this._pintar();
    }

    _mover(posicion) {
      this._llamar("cover", "set_cover_position", { position: posicion });
    }

    async _llamar(dominio, servicio, datos = {}) {
      this._avisar("");
      try {
        await this._hass.callService(dominio, servicio, {
          entity_id: this._config.entity,
          ...datos,
        });
      } catch (e) {
        this._avisar(await this._textoError(e));
      }
    }

    // Los errores del complemento traen la clave de su texto en translations/.
    async _textoError(e) {
      const { translation_domain: d, translation_key: k } = e || {};
      if (d && k) {
        try {
          const localize = await this._hass.loadBackendTranslation("exceptions", d);
          const texto = localize(
            `component.${d}.exceptions.${k}.message`,
            e.translation_placeholders
          );
          if (texto) return texto;
        } catch (_) {
          // Vale el texto que haya mandado Home Assistant.
        }
      }
      return (e && e.message) || this._t.no_enviada;
    }

    _avisar(texto) {
      const a = this._r.querySelector(".aviso");
      a.textContent = texto;
      a.hidden = !texto;
    }

    _calibrar(accion) {
      const datos = { accion };
      if (this._paso && accion !== "empezar") datos.paso = this._paso;
      if (accion === "medidas") {
        const cm = (n) =>
          parseFloat(this._r.querySelector(`[name=${n}]`).value.replace(",", "."));
        datos.total_cm = cm("total");
        datos.abierto_cm = cm("abierto");
        if (!(datos.total_cm > 0 && datos.abierto_cm > 0)) {
          this._avisar(this._t.faltan_medidas);
          return;
        }
      }
      this._llamar("persiana_tiempo", "calibrar", datos);
    }

    _pintar() {
      if (!this._r || !this._hass) return;
      const e = this._hass.states[this._config.entity];
      const a = e ? e.attributes : {};
      this._traducir(a.tipo === "toldo");
      const t = this._t;
      const $ = (s) => this._r.querySelector(s);
      const hay = Boolean(e) && e.state !== "unavailable";
      $(".nombre").textContent =
        this._config.name || a.friendly_name || this._config.entity;
      $(".fase").textContent = hay ? t.fases[a.fase] || a.fase || "" : t.no_disponible;

      const cal = hay ? a.calibracion : null;
      $(".normal").hidden = Boolean(cal);
      $(".cal").hidden = !cal;
      this._paso = cal ? cal.paso : undefined;
      if (cal) {
        this._pintarCalibracion(cal);
        return;
      }
      this._pasoPintado = undefined;

      const elegido = this._elegido;
      const sabe = typeof a.altura === "number";
      const z = elegido !== undefined ? elegido / 100 : sabe ? a.altura : undefined;
      $(".pc").textContent =
        elegido !== undefined ? t.pc(elegido) : sabe ? t.pc(a.current_position) : "?";
      $(".pie").textContent =
        elegido !== undefined
          ? t.suelta
          : !a.calibrada
            ? t.falta_calibrar
            : !sabe
              ? t.sin_posicion
              : typeof a.destino === "number" && a.destino !== a.current_position
                ? t.va_al(a.destino)
                : a.altura > 0
                  ? t.abierta
                  : t.tocando;
      const mando = $(".mando input");
      if (sabe && elegido === undefined) mando.value = a.current_position;
      mando.disabled = !hay || !sabe;
      this._r.querySelectorAll("[data-p], .rendijas").forEach((b) => {
        b.disabled = !hay || !sabe;
      });
      const enlace = $(".enlace");
      enlace.className = a.calibrada ? "enlace" : "enlace grande";
      enlace.textContent = a.calibrada ? t.recalibrar : t.calibrar;
      enlace.disabled = !hay;
      enlace.hidden = Boolean(this._hass.user && !this._hass.user.is_admin);
      this._dibujar(z);

      const s = a.sensor_abajo && this._hass.states[a.sensor_abajo];
      const punto = $("#abajo");
      punto.style.display = a.sensor_abajo ? "" : "none";
      // En el toldo, junto al cajon: verde es recogido.
      punto.setAttribute("cx", this._toldo ? 40 : 176);
      punto.setAttribute("cy", this._toldo ? 22 : 186);
      punto.classList.toggle("si", Boolean(s && s.state === "off"));

      // Sensor del medio: solo se dibuja, verde cuando detecta la persiana.
      const sm = this._config.sensor_medio && this._hass.states[this._config.sensor_medio];
      const medio = $("#medio");
      medio.style.display = this._config.sensor_medio && !this._toldo ? "" : "none";
      medio.setAttribute("cy", 189 - 1.68 * (this._config.altura_medio ?? 50));
      medio.classList.toggle("si", Boolean(sm && sm.state === "off"));
    }

    // Alto visible y hueco entre lamas (solo se juntan al final).
    _dibujar(z) {
      if (this._toldo) {
        this._dibujarToldo(z);
        return;
      }
      const alto = z === undefined ? 0 : 168 * (1 - Math.max(z, 0));
      const hueco = z !== undefined && z < 0 ? 2.5 * (z + 1) : 2.5;
      const clave = `${alto.toFixed(1)}|${hueco.toFixed(1)}`;
      if (clave === this._dibujado) return;
      this._dibujado = clave;
      const g = this._r.querySelector("#lamas");
      g.replaceChildren();
      for (let y = alto; y > 0; y -= 10) {
        const arriba = Math.max(0, y - 10 + hueco);
        if (y - arriba < 0.5) continue;
        const r = document.createElementNS(SVG, "rect");
        r.setAttribute("x", "12");
        r.setAttribute("width", "146");
        r.setAttribute("y", (21 + arriba).toFixed(1));
        r.setAttribute("height", (y - arriba).toFixed(1));
        g.appendChild(r);
      }
    }

    // Toldo visto de lado: sale de la pared con una caida suave.
    _dibujarToldo(z) {
      const e = z === undefined ? 0 : Math.min(Math.max(z, 0), 1);
      const clave = e.toFixed(3);
      if (clave === this._dibujado) return;
      this._dibujado = clave;
      const x = 20 + 150 * e;
      const y = 34 + 40 * e;
      const $ = (s) => this._r.querySelector(s);
      $("#lona").setAttribute("x2", x.toFixed(1));
      $("#lona").setAttribute("y2", y.toFixed(1));
      $("#brazo").setAttribute("x2", x.toFixed(1));
      $("#brazo").setAttribute("y2", y.toFixed(1));
      $("#faldon").setAttribute("x", (x - 4).toFixed(1));
      $("#faldon").setAttribute("y", (y - 2).toFixed(1));
    }

    _pintarCalibracion(cal) {
      // Solo se rehace al cambiar algo, para no borrar lo que se esta escribiendo.
      const clave = JSON.stringify(cal);
      if (clave === this._pasoPintado) return;
      this._pasoPintado = clave;
      this._avisar("");
      const t = this._t;
      const p = (this._toldo ? PASOS_TOLDO : PASOS)[cal.paso] || {};
      const [texto, textoBoton] = t.pasos[cal.paso] || [];
      const c = this._r.querySelector(".cal");
      c.replaceChildren();
      const pon = (padre, tipo, clase, contenido) => {
        const n = document.createElement(tipo);
        if (clase) n.className = clase;
        if (contenido) n.textContent = contenido;
        padre.appendChild(n);
        return n;
      };
      const boton = (padre, contenido, accion, clase) => {
        const b = pon(padre, "button", clase, contenido);
        b.dataset.c = accion;
        return b;
      };

      if (cal.paso === "error") {
        pon(c, "div", "texto", t.errores[cal.error] || t.error);
        boton(c, t.de_nuevo, "empezar", "grande");
      } else {
        if (p.n) pon(c, "div", "nota", t.paso_de(p.n));
        pon(c, "div", "texto", texto);
        if (p.sensor && cal.sensor) pon(c, "div", "nota", t.lo_marca_sensor);
        if (cal.paso === "fin") this._resumen(c, cal, pon);
        if (p.medidas) {
          const f = pon(c, "div", "fila");
          for (const [n, rotulo] of [["total", t.altura_total], ["abierto", t.abierto_ahora]]) {
            const l = pon(f, "label", "", rotulo);
            const i = pon(l, "input");
            i.name = n;
            i.inputMode = "decimal";
          }
          const b = boton(pon(c, "div", "fila"), t.guardar_medidas, "medidas", "grande");
          if (!cal.parada) {
            b.disabled = true;
            b.textContent = t.espera_parada;
          }
        }
        if (p.accion) {
          const b = boton(c, textoBoton, p.accion, "grande");
          // Sin confirmacion del interruptor la medida no valdria.
          const marcando = p.accion === "marcar" && cal.paso !== "pared";
          if (marcando && !cal.en_marcha) {
            b.disabled = true;
            b.textContent = t.arrancando;
          }
        }
      }
      const f = pon(c, "div", "fila");
      if (p.saltar) boton(f, t.saltar, "saltar");
      boton(f, cal.paso === "error" ? t.salir : t.cancelar, "cancelar");
    }

    _resumen(c, cal, pon) {
      const t = this._t;
      const d = cal.datos;
      pon(
        c,
        "div",
        "nota",
        t.resumen(
          t.segundos(d.segundos_lamas),
          t.segundos(d.segundos_subida),
          t.segundos(d.segundos_bajada)
        )
      );
      if (cal.corte_justo) pon(c, "div", "aviso", t.corte_justo);
      pon(c, "div", "texto");
    }
  }

  if (!customElements.get("persiana-tiempo-card")) {
    customElements.define("persiana-tiempo-card", PersianaTiempoCard);
    window.customCards = window.customCards || [];
    window.customCards.push({
      type: "persiana-tiempo-card",
      get name() {
        return textosPagina().tarjeta;
      },
      get description() {
        return textosPagina().descripcion;
      },
    });
  }
})();
