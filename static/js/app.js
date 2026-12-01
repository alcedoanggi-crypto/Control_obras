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

  // ---------- Confirmaciones, autosubmit, navegación ----------
  document.addEventListener("submit", (e) => {
    const msg = e.target.dataset.confirm;
    if (msg && !confirm(msg)) e.preventDefault();
  });
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-confirm]");
    if (btn && !confirm(btn.dataset.confirm)) e.preventDefault();
    if (e.target.closest("[data-imprimir]")) window.print();
  });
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
    CO.modoImpresion = (si) => {
      document.documentElement.classList.toggle("modo-impresion", si);
      redimensionar();
    };
    window.addEventListener("beforeprint", () => CO.modoImpresion(true));
    window.addEventListener("afterprint", () => CO.modoImpresion(false));
  }
  CO.colores = { navy: "#1b2f55", gold: "#c9a227", rojo: "#c0504d", azul: "#4f81bd", gris: "#a5afbf", verde: "#2f7d55" };

  /** Torta con etiquetas de % y monto. */
  CO.torta = (canvas, labels, data, colores, tipo = "pie") =>
    new Chart(canvas, {
      type: tipo,
      data: { labels, datasets: [{ data, backgroundColor: colores, borderColor: "#fff", borderWidth: 2 }] },
      options: {
        cutout: tipo === "doughnut" ? "45%" : 0,
        plugins: {
          tooltip: { callbacks: { label: (c) => ` ${c.label}: ${CO.money(c.parsed)}` } },
          datalabels: {
            display: (ctx) => ctx.dataset.data[ctx.dataIndex] > 0,
            color: "#fff", font: { weight: "bold", size: tipo === "doughnut" ? 11 : 13 }, textAlign: "center",
            formatter: (v, ctx) => {
              const total = ctx.dataset.data.reduce((a, b) => a + b, 0);
              return total ? `${CO.pct(v / total, 0)}\n${CO.money(v)}` : "";
            },
          },
        },
      },
    });

  /** Curva Programado vs Real (valores en fracción; null = celda vacía). */
  CO.curva = (canvas, d) =>
    new Chart(canvas, {
      type: "line",
      data: {
        labels: d.labels,
        datasets: [
          { label: "Programado", data: d.programado, borderColor: CO.colores.gris, backgroundColor: CO.colores.azul, pointRadius: 4, borderWidth: 3, tension: 0.2 },
          { label: "Real", data: d.real, borderColor: CO.colores.navy, backgroundColor: CO.colores.rojo, pointRadius: 4, borderWidth: 3, tension: 0.2 },
        ],
      },
      options: {
        scales: {
          y: { min: 0, max: 1, ticks: { callback: (v) => CO.pct(v, 0) } },
          x: { title: { display: true, text: "Semana" } },
        },
        plugins: { tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${CO.pct(c.parsed.y)}` } } },
      },
    });
})();
