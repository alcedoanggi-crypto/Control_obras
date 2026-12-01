/* Curva de avance editable a mano: el gráfico sigue lo que se escribe en la tabla. */
(function () {
  "use strict";
  const d = CO.datos("datos-curva");
  if (!d) return;
  const chart = CO.curva(document.getElementById("chartCurva"), d);
  const tbody = document.getElementById("filasCurva");
  const semanas = document.getElementById("semanasCurva");
  const form = document.getElementById("formCurva");

  const leer = (serie) =>
    [...tbody.querySelectorAll(`[data-serie="${serie}"]`)].map((i) => {
      if (i.value.trim() === "") return null;
      const v = parseFloat(i.value);
      return Number.isFinite(v) ? Math.min(Math.max(v, 0), 100) / 100 : null;
    });

  const refrescar = () => {
    const n = tbody.rows.length;
    chart.data.labels = Array.from({ length: n }, (_, i) => i + 1);
    chart.data.datasets[0].data = leer("programado");
    chart.data.datasets[1].data = leer("real");
    chart.update();
  };

  const celda = (serie) =>
    `<td><div class="input-group input-group-sm"><input type="number" step="any" min="0" max="100" name="${serie}" class="form-control celda-input text-end" data-serie="${serie}"><span class="input-group-text">%</span></div></td>`;

  // Cambiar la cantidad de semanas agrega o quita filas (se aplica al guardar)
  semanas.addEventListener("change", () => {
    const n = Math.min(Math.max(parseInt(semanas.value, 10) || 1, 1), 104);
    semanas.value = n;
    while (tbody.rows.length < n) {
      const tr = tbody.insertRow();
      tr.innerHTML = `<td class="fw-bold">${tbody.rows.length}</td>${celda("programado")}${celda("real")}`;
    }
    while (tbody.rows.length > n) tbody.deleteRow(-1);
    refrescar();
  });

  tbody.addEventListener("input", refrescar);
  form.addEventListener("input", () => form.classList.add("sucio"));
  form.addEventListener("submit", () => form.classList.remove("sucio"));
  window.addEventListener("beforeunload", (e) => {
    if (form.classList.contains("sucio")) { e.preventDefault(); e.returnValue = ""; }
  });
})();
