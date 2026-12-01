"""Reporte de obra: curva de avance manual, fotos de evidencia y el armado de
los datos de la hoja REPORTE (KPIs de la fila 14 y los 2 gráficos)."""
from datetime import date, datetime

from config.database import db

from .calculos import calcular_cotizacion, consolidar, control_tiempo


class CurvaAvance(db.Model):
    """Una semana de la curva. Programado y Real se escriben a mano (fracción 0–1)."""

    __tablename__ = "curva_avance"
    __table_args__ = (db.UniqueConstraint("presupuesto_id", "semana"),)

    id = db.Column(db.Integer, primary_key=True)
    presupuesto_id = db.Column(
        db.Integer, db.ForeignKey("presupuestos.id", ondelete="CASCADE"), nullable=False
    )
    semana = db.Column(db.Integer, nullable=False)
    programado = db.Column(db.Numeric(9, 6))
    real = db.Column(db.Numeric(9, 6))

    presupuesto = db.relationship("Presupuesto", back_populates="curva")


class FotoObra(db.Model):
    """Foto 1 a Foto 4 de la obra."""

    __tablename__ = "fotos_obra"
    __table_args__ = (db.UniqueConstraint("presupuesto_id", "posicion"),)

    POSICIONES = (1, 2, 3, 4)

    id = db.Column(db.Integer, primary_key=True)
    presupuesto_id = db.Column(
        db.Integer, db.ForeignKey("presupuestos.id", ondelete="CASCADE"), nullable=False
    )
    posicion = db.Column(db.Integer, nullable=False)
    archivo = db.Column(db.String(120), nullable=False)  # dentro de uploads/fotos
    subida = db.Column(db.DateTime, default=datetime.utcnow)

    presupuesto = db.relationship("Presupuesto", back_populates="fotos")


# ---------------------------------------------------------------------------
# Armado de datos para Panel y Reporte
# ---------------------------------------------------------------------------

def calcular_presupuesto(p) -> dict:
    """Calcula todas las cotizaciones del presupuesto y su consolidado."""
    cots = []
    for c in p.cotizaciones:
        calc = calcular_cotizacion(pa.como_dict() for pa in c.partidas)
        calc.update(id=c.id, numero=c.numero, titulo=c.titulo)
        cots.append(calc)
    consolidado = consolidar(cots)
    tiempo = control_tiempo(
        p.fecha_inicio, p.fecha_corte or date.today(), p.duracion_dias, consolidado["avance_real"]
    )
    return {"cotizaciones": cots, "consolidado": consolidado, "tiempo": tiempo}


def fila_14(totales: dict, avance_real: float) -> dict:
    """Fila 14 de la hoja REPORTE (los KPIs de RESULTADOS · COTIZACIÓN N).

    B14 Total presupuestado · D14 % Avance · F14 Total ejecutado ·
    G14 Pendiente por ejecutar · I14 Costo empresa · K14 Costo ejecutado ·
    L14 Costo por ejecutar
    """
    return {
        "B14": totales["total"],
        "D14": avance_real,
        "F14": totales["ejecutado"],
        "G14": totales["pendiente"],
        "I14": totales["costo_empresa"],
        "K14": totales["costo_por_ejecutar"],   # columna M de PRESUPUESTOS
        "L14": totales["resta_por_gastar"],     # columna N de PRESUPUESTOS
    }


def construir_reporte(p, cotizacion: int) -> dict:
    """Datos de la hoja REPORTE. cotizacion = 0 → todas consolidadas."""
    calc = calcular_presupuesto(p)
    elegida = next((c for c in calc["cotizaciones"] if c["numero"] == cotizacion), None)
    if elegida:
        totales, avance, titulo = elegida["totales"], elegida["avance_real"], elegida["titulo"]
    else:
        cotizacion = 0
        totales = calc["consolidado"]["totales"]
        avance = calc["consolidado"]["avance_real"]
        titulo = "TODAS LAS COTIZACIONES"

    f14 = fila_14(totales, avance)
    tiempo = control_tiempo(p.fecha_inicio, p.fecha_corte or date.today(), p.duracion_dias, avance)
    return {
        "cotizacion": cotizacion,
        "titulo": titulo,
        "fila_14": f14,
        "tiempo": tiempo,
        "graficos": {
            # Gráfico 1: =SERIES(;;(REPORTE!$F$14;REPORTE!$G$14);1)
            "grafico_1": {
                "serie": "=SERIES(;;(REPORTE!$F$14;REPORTE!$G$14);1)",
                "labels": ["Total ejecutado (F14)", "Pendiente por ejecutar (G14)"],
                "data": [round(f14["F14"], 2), round(f14["G14"], 2)],
            },
            # Gráfico 2: =SERIES(;;(REPORTE!$I$14;REPORTE!$K$14);1)
            "grafico_2": {
                "serie": "=SERIES(;;(REPORTE!$I$14;REPORTE!$K$14);1)",
                "labels": ["Costo empresa (I14)", "Costo ejecutado (K14)"],
                "data": [round(f14["I14"], 2), round(f14["K14"], 2)],
            },
        },
        "cotizaciones": [{"numero": c["numero"], "titulo": c["titulo"]} for c in calc["cotizaciones"]],
    }


def datos_curva(p) -> dict:
    """Series de la curva (semanas 1..N) para Chart.js; None = celda vacía."""
    n = max(p.semanas_curva or 12, 1)
    por_semana = {c.semana: c for c in p.curva}
    prog, real = [], []
    for s in range(1, n + 1):
        c = por_semana.get(s)
        prog.append(float(c.programado) if c and c.programado is not None else None)
        real.append(float(c.real) if c and c.real is not None else None)
    return {"labels": list(range(1, n + 1)), "programado": prog, "real": real}
