(function () {
  "use strict";

  // «OBRA / EMPRESA ▼»: al elegir otra empresa se cargan sus datos
  const selEmpresa = document.getElementById("selEmpresaPanel");
  if (selEmpresa) {
    const original = selEmpresa.value;
    selEmpresa.addEventListener("change", () => {
      const opt = selEmpresa.selectedOptions[0];
      if (opt.dataset.tiene !== "0") {
        document.body.style.cursor = "progress";
        window.location.href = opt.dataset.url;
        return;
      }
      CO.confirmar(`«${opt.textContent.trim()}» todavía no tiene presupuesto. ¿Crear uno nuevo para esta empresa?`,
                   { titulo: "Nuevo presupuesto", boton: "Sí, crear" }).then((ok) => {
        if (ok) {
          const f = document.getElementById("formNuevoParaEmpresa");
          f.empresa_id.value = opt.value;
          f.submit();
        } else {
          selEmpresa.value = original;
        }
      });
    });
  }

  // EDITAR el registro de la obra: los campos quedan bloqueados hasta pulsar «Editar»
  const formPanel = document.querySelector("form[data-bloqueable]");
  if (formPanel && document.getElementById("btnEditarObra")) {
    const campos = formPanel.querySelectorAll("[data-editable]");
    const barra = document.getElementById("barraEdicion");
    const btnEditar = document.getElementById("btnEditarObra");
    const bloquear = (si) => {
      formPanel.classList.toggle("bloqueado", si);
      campos.forEach((el) => {
        if (el.tagName === "SELECT") el.disabled = si; // un select deshabilitado no se envía: el servidor conserva la moneda
        else el.readOnly = si;
      });
      barra.classList.toggle("d-none", si);
      btnEditar.classList.toggle("d-none", !si);
      formPanel.querySelectorAll(".solo-edicion").forEach((el) => el.classList.toggle("d-none", si));
    };
    // LOGO: vista previa del archivo elegido (se guarda con «Guardar cambios»)
    const inpLogo = document.getElementById("inpLogo");
    const preview = formPanel.querySelector("[data-logo-preview]");
    const actual = formPanel.querySelector("[data-logo-actual]");
    const mostrarLogo = (archivo) => {
      if (preview.src) URL.revokeObjectURL(preview.src);
      if (archivo) {
        preview.src = URL.createObjectURL(archivo);
      } else {
        preview.removeAttribute("src");
      }
      preview.classList.toggle("d-none", !archivo);
      actual.classList.toggle("d-none", !!archivo);
    };
    if (inpLogo) inpLogo.addEventListener("change", () => mostrarLogo(inpLogo.files[0]));
    bloquear(true);
    btnEditar.addEventListener("click", () => {
      bloquear(false);
      formPanel.querySelector("[name=obra]").focus();
    });
    document.getElementById("btnCancelarObra").addEventListener("click", () => {
      formPanel.reset();
      mostrarLogo(null);
      bloquear(true);
    });
    formPanel.addEventListener("submit", () => campos.forEach((el) => { el.disabled = false; }));
  }

  const d = CO.datos("datos-panel");
  if (!d) return;
  const C = CO.colores;

  // Dona: Ejecutado vs Pendiente (todas las cotizaciones)
  CO.torta(document.getElementById("chartDona"), d.dona.labels, d.dona.data, [C.azul, C.ambar], "ejecutado");

  // Barras agrupadas: Presupuestado vs Avance ($) vs Gastado por cotización
  new Chart(document.getElementById("chartBarras"), {
    type: "bar",
    data: {
      labels: d.barras.labels,
      datasets: [
        { label: "Presupuestado", data: d.barras.presupuestado, backgroundColor: C.navy },
        { label: "Avance ($)", data: d.barras.avance, backgroundColor: C.gold },
        { label: "Gastado", data: d.barras.gastado, backgroundColor: C.rojo },
      ],
    },
    options: {
      scales: { y: { beginAtZero: true, ticks: { callback: (v) => `${CO.moneda} ` + CO.num(v, 0) } } },
      plugins: { tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${CO.money(c.parsed.y)}` } } },
    },
  });
})();
