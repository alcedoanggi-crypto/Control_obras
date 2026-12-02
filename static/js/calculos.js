/* Réplica en el navegador de models/calculos.py (mismas fórmulas de Excel).
 * Recalcula cada fila y la fila TOTAL mientras el usuario escribe. */
(function () {
  "use strict";
  const IVA = 0.16;
  const FACTOR_COSTO_EMPRESA = 0.7;
  const SUMABLES = [
    "total",
    "peso",
    "ejecutado",
    "avance_partida",
    "pendiente",
    "costo_empresa",
    "costo_ejecutado",
    "costo_por_ejecutar",
    "resta_por_gastar",
  ];

  const n = (v) => {
    const x = parseFloat(v);
    return Number.isFinite(x) ? x : 0;
  };

  // Casillas de monto (Total presupuestado, COSTO EMPRESA): aceptan 1.000,00 · 1000,5 · 1.000 · 1000.50
  const leer = (v) => {
    let s = String(v ?? "").trim().replace(/\s/g, "").replace(/^(Bs\.?|\$|€)/i, "");
    if (s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
    else if (/^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
    return n(s);
  };

  // Valor que se muestra en la casilla: 1.234,56 (hasta 4 decimales si los tiene)
  const nfIn = new Intl.NumberFormat("es-VE", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  });
  const formatoIn = (v) => (v ? nfIn.format(v) : "");
  CO.leerMonto = leer;

  function calcularPartida(cantidad, cantidadEjecutada, total, totalCot, costo) {
    const D = n(cantidad);
    const E_cant = n(cantidadEjecutada);
    const G = leer(total);
    const G_total = leer(totalCot);
    const manual = costo !== null && costo !== undefined && String(costo).trim() !== "";

    const pu = D ? G / D : 0;                                  // P.U. = Total / Cantidad
    const peso = G_total ? G / G_total : 0;                    // Peso % ponderado = Total / Total Cotización
    const avance = D > 0 ? E_cant / D : 0;                     // % Avance = CANTIDAD EJECUTADA / Cantidad
    const ejecutado = G * avance;                              // Total ejecutado = Total * % Avance
    const avance_partida = peso * avance;                      // % Avance por partida = Peso * % Avance
    const pendiente = G - ejecutado;                           // Pendiente por ejecutar = Total - Total ejecutado

    const costo_auto = G * FACTOR_COSTO_EMPRESA;               // Automático = Total * 0,70
    const costo_empresa = manual ? leer(costo) : costo_auto;   // COSTO EMPRESA
    const costo_ejecutado = costo_empresa * avance;            // Costo ejecutado = COSTO EMPRESA * % Avance
    const costo_por_ejecutar = costo_empresa - costo_ejecutado; // Costo por ejecutado = COSTO EMPRESA - Costo ejecutado

    return {
      pu,
      total: G,
      peso,
      avance,
      ejecutado,
      avance_partida,
      pendiente,
      costo_empresa,
      costo_ejecutado,
      costo_por_ejecutar,
      resta_por_gastar: costo_por_ejecutar,
      costo_auto,
      manual,
    };
  }

  const FORMATO = {
    peso: (v) => CO.pct(v, 2),
    avance: (v) => `${Math.round((v || 0) * 100)}%`,
    avance_partida: (v) => CO.pct(v),
  };
  const fmt = (k, v) => (FORMATO[k] ? FORMATO[k](v) : CO.money(v));

  function recalcular(form) {
    const filas = [...form.querySelectorAll("tr[data-fila]")];
    const datos = filas.map((tr) => ({
      cantidad: tr.querySelector('[data-in="cantidad"]')?.value ?? "",
      cantidad_ejecutada: tr.querySelector('[data-in="cantidad_ejecutada"]')?.value ?? "",
      total: tr.querySelector('[data-in="total"]')?.value ?? "",
      costo: tr.querySelector('[data-in="costo"]')?.value ?? null,
    }));

    const F18 = datos.reduce((a, d) => a + leer(d.total), 0);
    const tot = Object.fromEntries(SUMABLES.map((k) => [k, 0]));

    filas.forEach((tr, i) => {
      const r = calcularPartida(
        datos[i].cantidad,
        datos[i].cantidad_ejecutada,
        datos[i].total,
        F18,
        datos[i].costo
      );

      tr.querySelectorAll("[data-k]").forEach((td) => {
        const k = td.dataset.k;
        if (k in r) td.textContent = fmt(k, r[k]);
      });

      const costo = tr.querySelector('[data-in="costo"]');
      if (costo) {
        costo.placeholder = CO.num(r.costo_auto);
        costo.classList.toggle("manual", r.manual);
        const modo = tr.querySelector("[data-modo]");
        if (modo) modo.textContent = r.manual ? "manual" : "auto 70 %";
      }

      const pu = tr.querySelector('[data-in="pu"]');
      if (pu && document.activeElement !== pu) {
        pu.value = r.pu ? +r.pu.toFixed(4) : "";
      }

      SUMABLES.forEach((k) => {
        tot[k] += r[k] || 0;
      });
    });

    form.querySelectorAll("[data-t]").forEach((th) => {
      const k = th.dataset.t;
      if (k === "iva") th.textContent = CO.money(F18 * IVA);
      else if (k === "total_con_iva") th.textContent = CO.money(F18 * (1 + IVA));
      else if (k in tot) th.textContent = fmt(k, tot[k]);
    });
  }

  document.querySelectorAll("form[data-cotizacion]").forEach((form) => {
    form.addEventListener("input", (e) => {
      const tr = e.target.closest("tr[data-fila]");
      // Si escriben el P.U., el total pasa a ser P.U. × Cantidad
      if (tr && e.target.dataset.in === "pu") {
        const cant = n(tr.querySelector('[data-in="cantidad"]').value);
        tr.querySelector('[data-in="total"]').value = formatoIn(+(n(e.target.value) * cant).toFixed(4));
      }
      recalcular(form);
      form.classList.add("sucio");
      form.querySelector("[data-sin-guardar]")?.classList.remove("d-none");
    });

    // Al salir de una casilla de monto se le da formato: 1000,5 → 1.000,50
    form.addEventListener("focusout", (e) => {
      const el = e.target;
      if (el.dataset.in !== "total" && el.dataset.in !== "costo") return;
      if (el.readOnly || el.value.trim() === "") return;
      el.value = formatoIn(leer(el.value));
    });

    form.addEventListener("submit", () => (form.dataset.enviando = "1"));
  });

  // Cotización guardada = bloqueada (solo lectura). «Editar» la habilita; «Cancelar» descarta los cambios.
  document.querySelectorAll("form[data-cotizacion]").forEach((form) => {
    const editar = form.querySelector("[data-editar-cot]");
    const cancelar = form.querySelector("[data-cancelar-cot]");
    const campos = form.querySelectorAll("tbody input:not([type=hidden]), tbody textarea");
    const bloquear = (si) => {
      form.classList.toggle("cot-bloqueada", si);
      campos.forEach((el) => (el.readOnly = si));
      form.querySelectorAll("[data-modo-edicion]").forEach((b) => b.classList.toggle("d-none", si));
      editar.classList.toggle("d-none", !si);
      cancelar.classList.toggle("d-none", si || !form.hasAttribute("data-bloquear"));
    };
    if (form.hasAttribute("data-bloquear")) bloquear(true);
    editar.addEventListener("click", () => {
      bloquear(false);
      form.querySelector("[data-msg-guardado]")?.remove();
      form.querySelector("tbody textarea, tbody input:not([type=hidden])")?.focus();
    });
    cancelar.addEventListener("click", () => {
      form.reset();
      recalcular(form);
      form.classList.remove("sucio");
      form.querySelector("[data-sin-guardar]")?.classList.add("d-none");
      bloquear(true);
    });
  });

  // Lista MONEDA (Bs., $ o €): cambia el símbolo en toda la tabla al instante y lo guarda
  // en el presupuesto. Solo es la etiqueta: los montos NO se convierten.
  const selMoneda = document.getElementById("selMoneda");
  const aplicarMoneda = (m) => {
    CO.moneda = m;
    document.body.dataset.moneda = m;
    document.querySelectorAll(".mon-sim").forEach((el) => (el.textContent = m));
    document.querySelectorAll("form[data-cotizacion]").forEach(recalcular);
    const exp = document.getElementById("selMonedaExportar");
    if (exp) exp.value = m;
  };
  if (selMoneda) {
    let actual = selMoneda.value;
    selMoneda.addEventListener("change", async () => {
      const nueva = selMoneda.value;
      aplicarMoneda(nueva);
      try {
        const resp = await fetch(selMoneda.dataset.url, {
          method: "POST",
          body: new URLSearchParams({ moneda: nueva, csrf_token: CO.csrf() }),
        });
        if (!resp.ok) throw new Error(resp.status);
        actual = nueva;
      } catch (e) {
        selMoneda.value = actual;
        aplicarMoneda(actual);
        CO.aviso("No se pudo guardar la moneda. Intenta de nuevo.", "Error");
      }
    });
  }

  window.addEventListener("beforeunload", (e) => {
    const pendiente = [...document.querySelectorAll("form.sucio")].some((f) => !f.dataset.enviando);
    if (pendiente) {
      e.preventDefault();
      e.returnValue = "";
    }
  });
})();
