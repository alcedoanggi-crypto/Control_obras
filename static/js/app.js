/* Utilidades comunes: sidebar, confirmaciones, formato y gráficos base. */
(function () {
  "use strict";

  const CO = (window.CO = {});

  // ---------- Formato venezolano ----------
  const nf = (d) => new Intl.NumberFormat("es-VE", { minimumFractionDigits: d, maximumFractionDigits: d });
  // Redondeo mitad hacia arriba como Excel (2612,535 → 2612,54)
  const red = (v, d) => {
    const f = 10 ** d, x = (v || 0) * f;
    return Math.round(x + Math.sign(x) * 1e-6) / f;
  };
  CO.moneda = document.body.dataset.moneda || "$";   // Bs., $ o €
  CO.money = (v) => `${CO.moneda} ` + nf(2).format(red(v, 2));
  CO.num = (v, d = 2) => nf(d).format(red(v, d));
  CO.pct = (v, d = 1) => nf(d).format(red((v || 0) * 100, d)) + "%";
  CO.datos = (id) => {
    const el = document.getElementById(id);
    return el ? JSON.parse(el.textContent) : null;
  };
  CO.csrf = () => document.querySelector('meta[name="csrf-token"]').content;

  // ---------- Sidebar ----------
  const body = document.body;
  const esMovil = () => window.matchMedia("(max-width: 991.98px)").matches;
  try {
    if (localStorage.getItem("co-sidebar-mini") === "1") body.classList.add("sidebar-mini");
  } catch (e) { /* sin almacenamiento: se usa el estado por defecto */ }

  document.querySelectorAll("[data-sidebar-toggle]").forEach((b) =>
    b.addEventListener("click", () => {
      if (esMovil()) {
        body.classList.toggle("sidebar-open");
      } else {
        body.classList.toggle("sidebar-mini");
        try { localStorage.setItem("co-sidebar-mini", body.classList.contains("sidebar-mini") ? "1" : "0"); } catch (e) {}
        setTimeout(() => Object.values(Chart.instances || {}).forEach((c) => c.resize()), 220);
      }
    })
  );
  document.querySelectorAll("[data-sidebar-close]").forEach((b) =>
    b.addEventListener("click", () => body.classList.remove("sidebar-open"))
  );

  // ---------- Modal de confirmación propio (reemplaza confirm/alert del navegador) ----------
  const TIPOS = {
    peligro: { icono: "bi-exclamation-octagon-fill", color: "danger", boton: "Sí, continuar" },
    aviso: { icono: "bi-question-circle-fill", color: "warning", boton: "Sí, continuar" },
    info: { icono: "bi-info-circle-fill", color: "primary", boton: "Entendido" },
    nuevo: { icono: "bi-file-earmark-plus-fill", color: "primary", boton: "Sí, agregar" },
  };
  const tipoDe = (msg) =>
    /eliminar|borrar|vaciar|no se puede deshacer/i.test(msg) ? "peligro" : "aviso";
  let modalEl = null;
  const crearModal = () => {
    modalEl = document.createElement("div");
    modalEl.className = "modal fade modal-confirmar";
    modalEl.tabIndex = -1;
    modalEl.innerHTML = `
      <div class="modal-dialog modal-dialog-centered">
        <div class="modal-content">
          <div class="modal-body text-center">
            <div class="mc-icono"><i class="bi"></i></div>
            <h5 class="mc-titulo"></h5>
            <p class="mc-texto"></p>
          </div>
          <div class="mc-botones">
            <button type="button" class="btn btn-lg mc-cancelar" data-bs-dismiss="modal"><i class="bi bi-x-lg"></i> Cancelar</button>
            <button type="button" class="btn btn-lg mc-aceptar"></button>
          </div>
        </div>
      </div>`;
    document.body.appendChild(modalEl);
  };
  /** Muestra el modal y resuelve true (Aceptar) o false (Cancelar / cerrar). */
  CO.confirmar = (msg, opciones = {}) =>
    new Promise((resolver) => {
      if (!window.bootstrap) return resolver(window.confirm(msg));
      if (!modalEl) crearModal();
      const tipo = TIPOS[opciones.tipo || tipoDe(msg)];
      const soloAviso = opciones.tipo === "info";
      const esNuevo = opciones.tipo === "nuevo";
      modalEl.querySelector(".mc-icono").className = `mc-icono text-${tipo.color} bg-${tipo.color}-subtle`;
      modalEl.querySelector(".mc-icono i").className = `bi ${tipo.icono}`;
      modalEl.querySelector(".mc-titulo").textContent =
        opciones.titulo || (soloAviso ? "Aviso" : esNuevo ? "Agregar" : tipo.color === "danger" ? "¿Estás seguro?" : "Confirmar");
      modalEl.querySelector(".mc-texto").textContent = msg;
      const aceptar = modalEl.querySelector(".mc-aceptar");
      aceptar.className = `btn btn-lg mc-aceptar btn-${tipo.color}`;
      aceptar.innerHTML = `<i class="bi bi-check-lg"></i> ${opciones.boton || tipo.boton}`;
      modalEl.querySelector(".mc-cancelar").hidden = soloAviso;
      const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
      let respuesta = false;
      aceptar.onclick = () => { respuesta = true; modal.hide(); };
      modalEl.addEventListener("hidden.bs.modal", () => resolver(respuesta), { once: true });
      modalEl.addEventListener("shown.bs.modal", () => aceptar.focus(), { once: true });
      modal.show();
    });
  CO.aviso = (msg, titulo) => CO.confirmar(msg, { tipo: "info", titulo });

  const opcionesDe = (el) => ({
    titulo: el.dataset.confirmTitulo, tipo: el.dataset.confirmTipo, boton: el.dataset.confirmBoton,
  });
  // Formularios y botones con data-confirm: piden confirmación con el modal
  document.addEventListener("submit", (e) => {
    const form = e.target;
    const msg = form.dataset.confirm;
    if (!msg || form.dataset.confirmado) return;
    e.preventDefault();
    const boton = e.submitter;
    CO.confirmar(msg, opcionesDe(form)).then((ok) => {
      if (!ok) return;
      form.dataset.confirmado = "1";
      form.requestSubmit ? form.requestSubmit(boton || undefined) : form.submit();
    });
  });
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-confirm]");
    if (btn && !btn.dataset.confirmado) {
      e.preventDefault();
      e.stopPropagation();
      CO.confirmar(btn.dataset.confirm, opcionesDe(btn)).then((ok) => {
        if (!ok) return;
        btn.dataset.confirmado = "1";
        if (btn.form) btn.form.dataset.confirmado = "1";
        btn.click();
        delete btn.dataset.confirmado;
      });
      return;
    }
    if (e.target.closest("[data-imprimir]")) window.print();
  }, true);
  document.querySelectorAll("select[data-autosubmit]").forEach((s) =>
    s.addEventListener("change", () => s.form.submit())
  );
  document.querySelectorAll("select[data-navegar]").forEach((s) =>
    s.addEventListener("change", () => (window.location.href = s.value))
  );

  // Anillo de % gastado
  document.querySelectorAll(".anillo[data-pct]").forEach((a) =>
    a.style.setProperty("--p", Math.min(Math.max(parseFloat(a.dataset.pct) || 0, 0), 100))
  );

  // ---------- Chart.js base ----------
  if (window.Chart) {
    if (window.ChartDataLabels) {
      Chart.register(window.ChartDataLabels);
      Chart.defaults.plugins.datalabels.display = false;
    }
    Chart.defaults.font.family = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";
    Chart.defaults.maintainAspectRatio = false;
    Chart.defaults.plugins.legend.position = "bottom";
    // Al imprimir (botón o Ctrl+P): la página toma el ancho de la hoja (clase «modo-impresion»)
    // y los gráficos se redibujan a ese tamaño; al cerrar el diálogo todo vuelve a la pantalla.
    const redimensionar = () => Object.values(Chart.instances).forEach((c) => { c.stop(); c.resize(); c.update("none"); });
    // Hoja A4 vertical con márgenes de 8 mm → área útil 194 × 281 mm (en px CSS: 96 px por pulgada)
    const MM = 96 / 25.4;
    const ANCHO_HOJA = 194 * MM;
    const ALTO_HOJA = 279 * MM;   // 2 mm de holgura para que nunca salte a una 2.ª página
    /** Reporte en UNA sola página: se mide su alto y se reduce (zoom) hasta que quepa,
        ensanchando antes el contenido para que, ya reducido, siga ocupando todo el ancho. */
    const unaPagina = (rep) => {
      let z = 1;
      for (let i = 0; i < 4; i++) {
        rep.style.width = `${ANCHO_HOJA / z}px`;
        redimensionar();
        const alto = rep.scrollHeight;
        const nuevo = Math.min(1, ALTO_HOJA / alto);
        if (Math.abs(nuevo - z) < 0.005) { z = nuevo; break; }
        z = nuevo;
      }
      rep.style.width = `${ANCHO_HOJA / z}px`;
      redimensionar();
      rep.style.zoom = z;
    };
    CO.modoImpresion = (si) => {
      document.documentElement.classList.toggle("modo-impresion", si);
      const rep = document.querySelector(".reporte");
      if (rep) { rep.style.zoom = ""; rep.style.width = ""; }
      redimensionar();
      if (si && rep) unaPagina(rep);
    };
    window.addEventListener("beforeprint", () => CO.modoImpresion(true));
    window.addEventListener("afterprint", () => CO.modoImpresion(false));
  }
  CO.colores = {
    navy: "#1b2f55", gold: "#c9a227", rojo: "#d9534f", azul: "#2f6fb5", gris: "#a5afbf", verde: "#2f9e6e",
    celeste: "#5aa9e6", suave: "#e6ebf2", ambar: "#f0b429",
  };
  /** Quita la referencia de celda de Excel de la leyenda: «Total ejecutado (F14)» → «Total ejecutado». */
  CO.sinCelda = (t) => String(t).replace(/\s*\([A-Z]+\d+\)\s*$/, "");

  /** Texto grande en el centro de los anillos (opción plugins.centro = {valor, texto}). */
  const pluginCentro = {
    id: "centro",
    afterDraw(chart, _args, opt) {
      if (!opt || !opt.valor) return;
      const meta = chart.getDatasetMeta(0);
      if (!meta || !meta.data.length) return;
      const { x, y } = meta.data[0];
      const ctx = chart.ctx;
      ctx.save();
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillStyle = "#1b2f55";
      ctx.font = "800 26px system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";
      ctx.fillText(opt.valor, x, y - 9);
      ctx.fillStyle = "#6b7a90";
      ctx.font = "600 12px system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";
      ctx.fillText(opt.texto || "", x, y + 16);
      ctx.restore();
    },
  };
  if (window.Chart) {
    Chart.register(pluginCentro);
    Chart.defaults.color = "#5b6b82";
    Chart.defaults.plugins.tooltip.backgroundColor = "rgba(27,47,85,.95)";
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 8;
    Chart.defaults.plugins.tooltip.titleFont = { weight: "700" };
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.pointStyle = "circle";
    Chart.defaults.plugins.legend.labels.padding = 16;
  }

  /** Anillo con % en el centro, montos sobre cada parte y leyenda limpia. */
  CO.torta = (canvas, labels, data, colores, centroTexto) => {
    const total = data.reduce((a, b) => a + (+b || 0), 0);
    return new Chart(canvas, {
      type: "doughnut",
      data: { labels, datasets: [{ data, backgroundColor: colores, borderColor: "#fff", borderWidth: 3, hoverOffset: 10, borderRadius: 6, spacing: 2 }] },
      options: {
        cutout: "62%",
        layout: { padding: 10 },
        animation: { animateRotate: true, duration: 900 },
        plugins: {
          centro: total ? { valor: CO.pct((+data[0] || 0) / total, 1), texto: centroTexto || CO.sinCelda(labels[0]) }
                        : { valor: "—", texto: "Sin datos" },
          legend: {
            labels: {
              generateLabels: (chart) =>
                Chart.overrides.doughnut.plugins.legend.labels.generateLabels(chart).map((l) => ({
                  ...l, text: `${CO.sinCelda(l.text)}  ${CO.money(chart.data.datasets[0].data[l.index] || 0)}`,
                })),
            },
          },
          tooltip: {
            callbacks: {
              title: (items) => CO.sinCelda(items[0].label),
              label: (c) => {
                const t = c.dataset.data.reduce((a, b) => a + b, 0);
                return ` ${CO.money(c.parsed)}  ·  ${t ? CO.pct(c.parsed / t, 1) : "0%"}`;
              },
            },
          },
          datalabels: {
            display: false,  // el anillo es delgado: los montos van en la leyenda y al pasar el mouse
          },
        },
      },
    });
  };
  /** Actualiza un anillo con datos nuevos (y su texto del centro). */
  CO.actualizarTorta = (chart, labels, data) => {
    chart.data.labels = labels;
    chart.data.datasets[0].data = data;
    const total = data.reduce((a, b) => a + (+b || 0), 0);
    chart.options.plugins.centro.valor = total ? CO.pct((+data[0] || 0) / total, 1) : "—";
    chart.update();
  };

  /** Curva Programado vs Real (valores en fracción; null = celda vacía). */
  CO.curva = (canvas, d) => {
    const ctx = canvas.getContext("2d");
    const relleno = ctx.createLinearGradient(0, 0, 0, canvas.parentElement.clientHeight || 300);
    relleno.addColorStop(0, "rgba(47,111,181,.28)");
    relleno.addColorStop(1, "rgba(47,111,181,0)");
    return new Chart(canvas, {
      type: "line",
      data: {
        labels: d.labels,
        datasets: [
          { label: "Programado", data: d.programado, borderColor: CO.colores.ambar, backgroundColor: CO.colores.ambar,
            borderDash: [6, 5], pointRadius: 3, pointHoverRadius: 6, borderWidth: 2.5, tension: 0.35, spanGaps: true },
          { label: "Real", data: d.real, borderColor: CO.colores.azul, backgroundColor: relleno, fill: true,
            pointBackgroundColor: "#fff", pointBorderColor: CO.colores.azul, pointBorderWidth: 2,
            pointRadius: 4, pointHoverRadius: 7, borderWidth: 3, tension: 0.35, spanGaps: true },
        ],
      },
      options: {
        interaction: { mode: "index", intersect: false },
        scales: {
          y: { min: 0, max: 1, ticks: { callback: (v) => CO.pct(v, 0) }, grid: { color: "#eef1f6" }, border: { display: false } },
          x: { title: { display: true, text: "Semana", font: { weight: "600" } }, grid: { display: false } },
        },
        plugins: { tooltip: { callbacks: { title: (i) => `Semana ${i[0].label}`, label: (c) => ` ${c.dataset.label}: ${CO.pct(c.parsed.y)}` } } },
      },
    });
  };

  // ---------- Nuevo presupuesto: filtrar las tarjetas de empresas ----------
  document.querySelectorAll("[data-filtrar-empresas]").forEach((inp) => {
    const caja = inp.closest(".modal-body");
    inp.addEventListener("input", () => {
      const q = inp.value.trim().toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
      let visibles = 0;
      caja.querySelectorAll(".elegir-empresa").forEach((el) => {
        const ok = !q || el.dataset.buscar.normalize("NFD").replace(/[̀-ͯ]/g, "").includes(q);
        el.hidden = !ok;
        visibles += ok ? 1 : 0;
      });
      caja.querySelector("[data-sin-empresas]").hidden = visibles > 0;
    });
  });

  // ---------- Buscador del reporte ----------
  const buscador = document.getElementById("buscador");
  const datosBuscador = CO.datos("datos-buscador");
  if (buscador && datosBuscador) {
    const input = document.getElementById("buscadorInput");
    const lista = document.getElementById("buscadorLista");
    const norm = (t) => String(t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
    const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
    const esc = (t) => String(t || "").replace(/[&<>"']/g, (c) => ESC[c]);
    const resaltar = (texto, q) => {
      if (!q) return esc(texto);
      const i = norm(texto).indexOf(q);
      return i < 0 ? esc(texto)
        : esc(texto.slice(0, i)) + "<mark>" + esc(texto.slice(i, i + q.length)) + "</mark>" + esc(texto.slice(i + q.length));
    };
    let activos = [];
    let indice = -1;
    const cerrar = () => { lista.hidden = true; input.setAttribute("aria-expanded", "false"); indice = -1; };
    const marcar = (i) => {
      indice = i;
      const items = lista.querySelectorAll("li[data-url]");
      items.forEach((li, j) => li.classList.toggle("activo", j === i));
      if (items[i]) items[i].scrollIntoView({ block: "nearest" });
    };
    const pintar = () => {
      const q = norm(input.value.trim());
      const palabras = q.split(/\s+/).filter(Boolean);
      activos = datosBuscador.filter((p) => {
        const texto = norm(`${p.empresa} ${p.numero} ${p.obra}`);
        return palabras.every((w) => texto.includes(w));
      }).slice(0, 30);
      const primera = palabras[0] || "";
      lista.innerHTML = activos.length
        ? activos.map((p) => `
          <li role="option" data-url="${esc(p.url)}">
            <span class="bl-logo">${p.logo ? `<img src="${esc(p.logo)}" alt="">` : '<i class="bi bi-building"></i>'}</span>
            <span class="bl-texto">
              <span class="bl-linea1"><b>${resaltar(p.numero, primera)}</b> · ${resaltar(p.empresa, primera)}</span>
              <span class="bl-linea2">${resaltar(p.obra || "Sin obra", primera)}</span>
            </span>
            <span class="bl-meta">${esc(p.fecha)}
              <span class="badge ${p.cerrado ? "text-bg-secondary" : "text-bg-success"}">${p.cerrado ? "Cerrado" : "Abierto"}</span></span>
          </li>`).join("")
        : `<li class="bl-vacio"><i class="bi bi-search"></i> Sin resultados para «${esc(input.value)}»</li>`;
      lista.hidden = false;
      input.setAttribute("aria-expanded", "true");
      marcar(activos.length ? 0 : -1);
    };
    input.addEventListener("input", pintar);
    input.addEventListener("focus", pintar);
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); marcar(Math.min(indice + 1, activos.length - 1)); }
      else if (e.key === "ArrowUp") { e.preventDefault(); marcar(Math.max(indice - 1, 0)); }
      else if (e.key === "Enter" && activos[indice]) { e.preventDefault(); window.location.href = activos[indice].url; }
      else if (e.key === "Escape") { cerrar(); input.blur(); }
    });
    lista.addEventListener("mousedown", (e) => {
      const li = e.target.closest("li[data-url]");
      if (li) window.location.href = li.dataset.url;
    });
    input.addEventListener("blur", () => setTimeout(cerrar, 150));
    // Atajo: tecla «/» para buscar
    document.addEventListener("keydown", (e) => {
      if (e.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) { e.preventDefault(); input.focus(); }
    });
  }
})();
