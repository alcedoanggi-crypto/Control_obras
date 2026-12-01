"""Motor de cálculo: réplica de las fórmulas de la hoja PRESUPUESTOS.

Correspondencia según las capturas de Excel (fila 12 = partida):
    D Cantidad · E CANTIDAD EJECUTADA · F P.U. · G Total Presupuestado · H Peso % ponderado
    I % Avance (=E12/D12) · J Total ejecutado · K %Avance por partida · L Pendiente por ejecutar
    M COSTO EMPRESA · N Costo ejecutado (=M12*I12) · O Costo por ejecutado (=M12-N12)
"""
from datetime import date
from math import ceil

IVA = 0.16                   # IVA sobre subtotal
FACTOR_COSTO_EMPRESA = 0.70  # =G12*0,7 cuando COSTO EMPRESA es automático

SUMABLES = (
    "total",
    "peso",
    "ejecutado",
    "avance_partida",
    "pendiente",
    "costo_empresa",
    "costo_ejecutado",
    "costo_por_ejecutar",
    "resta_por_gastar",   # alias de costo_por_ejecutar (lo usa el REPORTE, celda L14)
)


def _f(valor) -> float:
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return 0.0


def precio_unitario(total, cantidad) -> float:
    """P.U. = G12/D12 (o total/cantidad), protegido contra división entre cero."""
    d = _f(cantidad)
    return _f(total) / d if d else 0.0


def calcular_avance(cantidad, cantidad_ejecutada, avance_respaldo=0) -> float:
    """% Avance = E12/D12 (Cantidad Ejecutada / Cantidad)."""
    d = _f(cantidad)
    e = _f(cantidad_ejecutada)
    if d > 0:
        return e / d
    return _f(avance_respaldo)


def calcular_partida(
    cantidad,
    total,
    avance,
    total_cotizacion,
    costo_empresa=None,
    cantidad_ejecutada=None,
) -> dict:
    """Calcula una fila de partida con las fórmulas de las capturas."""
    D = _f(cantidad)
    E_cant = _f(cantidad_ejecutada) if cantidad_ejecutada is not None else D * _f(avance)
    G = _f(total)
    G_total = _f(total_cotizacion)
    manual = costo_empresa is not None and str(costo_empresa).strip() != ""

    F_pu = precio_unitario(G, D)                                  # P.U. = G/D
    H_peso = G / G_total if G_total else 0.0                      # Peso % ponderado = G/$G$total
    I_avance = (E_cant / D) if D > 0 else _f(avance)              # % Avance = E12/D12
    J_ejecutado = G * I_avance                                    # Total ejecutado = G * I
    K_av_partida = H_peso * I_avance                              # % Avance por partida
    L_pendiente = G - J_ejecutado                                 # Pendiente por ejecutar = G - J

    M_auto = G * FACTOR_COSTO_EMPRESA                               # Automático = G * 0,70
    M_costo = _f(costo_empresa) if manual else M_auto             # COSTO EMPRESA
    N_cost_ejec = M_costo * I_avance                                # Costo ejecutado = M12 * I12
    O_cost_por_ej = M_costo - N_cost_ejec                           # Costo por ejecutado = M12 - N12

    return {
        "cantidad": D,
        "cantidad_ejecutada": E_cant,
        "pu": F_pu,
        "total": G,
        "peso": H_peso,
        "avance": I_avance,
        "ejecutado": J_ejecutado,
        "avance_partida": K_av_partida,
        "pendiente": L_pendiente,
        "costo_empresa": M_costo,
        "costo_ejecutado": N_cost_ejec,
        "costo_por_ejecutar": O_cost_por_ej,
        # Aliases por compatibilidad si alguna vista aún consulta los nombres previos:
        "resta_por_gastar": O_cost_por_ej,
        "costo_auto": M_auto,
        "costo_manual": manual,
    }


def calcular_cotizacion(items) -> dict:
    """Calcula todas las partidas y los totales de una cotización."""
    items = list(items)
    total_presup = sum(_f(i.get("total")) for i in items)
    filas = [
        {
            **i,
            **calcular_partida(
                i.get("cantidad"),
                i.get("total"),
                i.get("avance"),
                total_presup,
                i.get("costo_empresa"),
                i.get("cantidad_ejecutada"),
            ),
        }
        for i in items
    ]
    totales = {k: sum(f[k] for f in filas) for k in SUMABLES}
    iva = total_presup * IVA
    return {
        "filas": filas,
        "totales": totales,
        "avance_real": totales["avance_partida"],
        "iva": iva,
        "total_con_iva": total_presup + iva,
        "tiene_datos": total_presup > 0,
    }


def consolidar(cotizaciones) -> dict:
    """Suma las filas TOTAL de todas las cotizaciones."""
    cotizaciones = list(cotizaciones)
    totales = {k: sum(c["totales"][k] for c in cotizaciones) for k in SUMABLES}
    total_p = totales["total"]
    iva = sum(c["iva"] for c in cotizaciones)
    gastado = totales["costo_ejecutado"]
    costo = totales["costo_empresa"]
    return {
        "totales": totales,
        "avance_real": totales["ejecutado"] / total_p if total_p else 0.0,
        "iva": iva,
        "total_con_iva": total_p + iva,
        "gastado": gastado,
        "resta_por_gastar": totales["costo_por_ejecutar"],
        "pct_gastado": gastado / costo if costo else 0.0,
        "con_datos": sum(1 for c in cotizaciones if c["tiene_datos"]),
        "cantidad": len(cotizaciones),
    }


def control_tiempo(fecha_inicio, fecha_corte, duracion_dias, avance_real) -> dict:
    """Bloque CONTROL DE TIEMPO / ESTADO DE LA OBRA."""
    dur = max(int(duracion_dias or 0), 0)
    avance = _f(avance_real)
    semanas = ceil(dur / 7) if dur else 0
    base = {
        "duracion": dur,
        "semanas": semanas,
        "avance_real": avance,
        "dias_transcurridos": 0,
        "dias_restantes": dur,
        "pct_tiempo": 0.0,
    }
    if not fecha_inicio or not dur:
        return {**base, "estado": "SIN FECHAS", "nivel": "secondary"}

    corte = fecha_corte or date.today()
    transcurridos = (corte - fecha_inicio).days
    pct_tiempo = min(max(transcurridos, 0) / dur, 1.0)
    base.update(
        dias_transcurridos=max(transcurridos, 0),
        dias_restantes=max(dur - transcurridos, 0) if transcurridos >= 0 else dur,
        pct_tiempo=pct_tiempo,
    )
    if avance >= 0.9999:
        estado, nivel = "TERMINADA", "primary"
    elif transcurridos < 0:
        estado, nivel = "NO INICIADA", "secondary"
    elif transcurridos > dur:
        estado, nivel = "VENCIDA", "danger"
    elif avance >= pct_tiempo:
        estado, nivel = "A TIEMPO", "success"
    else:
        estado, nivel = "ATRASADO", "danger"
    return {**base, "estado": estado, "nivel": nivel}