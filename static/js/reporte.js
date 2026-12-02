/* Hoja REPORTE: los 2 gráficos de la fila 14 se refrescan al cambiar la cotización. */
(function () {
  "use strict";
  const rep = CO.datos("datos-reporte");
  if (!rep) return;
  const C = CO.colores;

  // Gráfico 1: =SERIES(;;(REPORTE!$F$14;REPORTE!$G$14);1)
  const g1 = CO.torta(document.getElementById("chartG1"), rep.graficos.grafico_1.labels, rep.graficos.grafico_1.data, [C.azul, C.ambar], "ejecutado");
  // Gráfico 2: =SERIES(;;(REPORTE!$I$14;REPORTE!$K$14);1)
  const g2 = CO.torta(document.getElementById("chartG2"), rep.graficos.grafico_2.labels, rep.graficos.grafico_2.data, [C.navy, C.verde], "costo empresa");

  // Tiempo vs Avance
  const tiempo = new Chart(document.getElementById("chartTiempo"), {
    type: "bar",
    data: {
      labels: ["Tiempo", "Avance real"],
      datasets: [{ data: [rep.tiempo.pct_tiempo, rep.tiempo.avance_real], backgroundColor: [C.ambar, C.azul],
                   borderRadius: 20, borderSkipped: false, barThickness: 22 }],
    },
    options: {
      indexAxis: "y",
      layout: { padding: { right: 40 } },
      scales: {
        x: { min: 0, max: 1, ticks: { callback: (v) => CO.pct(v, 0) }, grid: { color: "#eef1f6" }, border: { display: false } },
        y: { grid: { display: false }, border: { display: false }, ticks: { font: { weight: "600" } } },
      },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (c) => " " + CO.pct(c.parsed.x) } },
        datalabels: { display: true, anchor: "end", align: "end", clamp: true, color: "#0f1f3d", font: { weight: "bold" }, formatter: (v) => CO.pct(v) },
      },
    },
  });

  const curva = CO.datos("datos-curva");
  if (curva) CO.curva(document.getElementById("chartCurva"), curva);

  const pintar = (r) => {
    document.getElementById("tituloCot").textContent = r.titulo;
    document.querySelectorAll("[data-k14]").forEach((el) => {
      const v = r.fila_14[el.dataset.k14];
      el.textContent = el.dataset.fmt === "pct" ? CO.pct(v) : CO.money(v);
    });
    const t = r.tiempo;
    document.querySelector('[data-r="dias_transcurridos"]').textContent = t.dias_transcurridos;
    document.querySelector('[data-r="dias_restantes"]').textContent = t.dias_restantes;
    document.querySelector('[data-r="pct_tiempo"]').textContent = CO.pct(t.pct_tiempo);
    document.querySelector('[data-r="avance_real"]').textContent = CO.pct(t.avance_real);
    const est = document.querySelector('[data-r="estado"]');
    est.textContent = t.estado;
    est.className = `badge-estado bg-${t.nivel}-subtle text-${t.nivel}-emphasis`;

    [[g1, r.graficos.grafico_1], [g2, r.graficos.grafico_2]].forEach(([chart, g]) => CO.actualizarTorta(chart, g.labels, g.data));
    tiempo.data.datasets[0].data = [t.pct_tiempo, t.avance_real];
    tiempo.update();
  };

  const sel = document.getElementById("selCotizacion");
  sel.addEventListener("change", async () => {
    try {
      const resp = await fetch(`${sel.dataset.api}?cot=${encodeURIComponent(sel.value)}`);
      if (!resp.ok) throw new Error(resp.status);
      pintar(await resp.json());
      const url = new URL(window.location.href);
      url.searchParams.set("cot", sel.value);
      url.searchParams.delete("empresa");
      history.replaceState(null, "", url);
      // Recordar la «Cotización a mostrar» para la próxima vez
      if (sel.dataset.guardar) {
        const body = new URLSearchParams({ cot: sel.value, csrf_token: CO.csrf() });
        fetch(sel.dataset.guardar, { method: "POST", body });
      }
    } catch (e) {
      CO.aviso("No se pudo actualizar el reporte. Recarga la página.", "Error");
    }
  });
})();
