"""PRESUPUESTOS: edición de las cotizaciones y sus partidas."""
import io
import re
from decimal import Decimal

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, send_file, url_for

from config.database import db
from models import Cotizacion, Partida
from models.calculos import IVA
from models.excel_presupuesto import MONEDAS, ErrorImportacion, exportar, leer
from models.reporte import calcular_presupuesto

from ._util import entero, monto, num, pct, requiere_presupuesto

bp = Blueprint("presupuestos", __name__)


@bp.get("/presupuestos")
@requiere_presupuesto
def lista(p):
    return render_template("presupuestos.html", p=p, calc=calcular_presupuesto(p), monedas=MONEDAS)


@bp.get("/presupuestos/exportar")
@requiere_presupuesto
def exportar_excel(p):
    """EXPORTAR EXCEL: una hoja por cotización con el formato de la empresa."""
    numero = entero(request.args.get("cot"), 0, 0)
    moneda = request.args.get("moneda") or p.moneda
    cots = [c for c in p.cotizaciones if not numero or c.numero == numero]
    if not numero:  # al exportar todo, se omiten las cotizaciones en blanco
        cots = [c for c in cots if not _vacia(c)] or cots
    if not cots:
        flash("No hay cotizaciones para exportar.", "warning")
        return redirect(url_for("presupuestos.lista"))
    logo = None
    if p.empresa and p.empresa.logo:
        ruta = current_app.config["UPLOAD_DIR"] / "logos" / p.empresa.logo
        logo = ruta if ruta.is_file() else None
    archivo = exportar(p, cots, moneda, logo)
    sufijo = f"Cotizacion_{numero}" if numero else "Presupuesto"
    obra = re.sub(r"[^A-Za-z0-9]+", "_", p.obra or "")[:40].strip("_")
    nombre = "_".join(x for x in (p.numero, sufijo, obra) if x) + ".xlsx"
    return send_file(
        archivo, as_attachment=True, download_name=nombre,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@bp.post("/presupuestos/importar")
@requiere_presupuesto
def importar_excel(p):
    """IMPORTAR EXCEL: cada hoja con tabla de partidas → una cotización."""
    f = request.files.get("archivo")
    if not f or not f.filename or not f.filename.lower().endswith((".xlsx", ".xlsm")):
        flash("Selecciona un archivo de Excel (.xlsx).", "warning")
        return redirect(url_for("presupuestos.lista"))
    try:
        datos = leer(io.BytesIO(f.read()))
    except ErrorImportacion as e:
        flash(str(e), "danger")
        return redirect(url_for("presupuestos.lista"))

    destino = request.form.get("destino", "nueva")
    hojas = datos["hojas"]
    resumen = []
    if destino == "nueva":
        # Primero se rellenan las cotizaciones vacías (p. ej. la Cotización 1 recién creada)
        vacias = [c for c in sorted(p.cotizaciones, key=lambda c: c.numero) if _vacia(c)]
        for hoja in hojas:
            if vacias:
                cot = vacias.pop(0)
                cot.partidas.clear()
                db.session.flush()
            else:
                cot = p.nueva_cotizacion(filas=0)
            _cargar_partidas(cot, hoja["partidas"])
            resumen.append((cot, hoja))
    else:
        cot = _cotizacion_de(p, entero(destino, 0))
        if cot is None:
            flash("Cotización no encontrada.", "danger")
            return redirect(url_for("presupuestos.lista"))
        # Conservamos la cantidad ejecutada y el avance previo de partidas idénticas
        previos = {
            (pa.descripcion or "").strip(): (
                getattr(pa, "cantidad_ejecutada", Decimal("0")),
                pa.avance,
            )
            for pa in cot.partidas
        }
        cot.partidas.clear()
        db.session.flush()
        _cargar_partidas(cot, hojas[0]["partidas"], previos)
        resumen.append((cot, hojas[0]))

    enc = datos["encabezado"]
    if request.form.get("datos_obra") == "1":
        for campo, largo in (("obra", 200), ("ubicacion", 250), ("cliente", 150)):
            if enc.get(campo):
                setattr(p, campo, enc[campo][:largo])
    db.session.commit()

    for cot, hoja in resumen:
        subtotal = sum(x["total"] for x in hoja["partidas"])
        flash(
            f"{cot.titulo}: {len(hoja['partidas'])} partidas importadas de la hoja «{hoja['nombre']}» · "
            f"Subtotal {p.moneda} {_fmt(subtotal)} · IVA {p.moneda} {_fmt(subtotal * IVA_D)} · "
            f"Total {p.moneda} {_fmt(subtotal * (1 + IVA_D))}",
            "success",
        )
    return redirect(url_for("presupuestos.lista", _anchor=f"cot-{resumen[0][0].numero}"))


IVA_D = num(str(IVA))


def _fmt(v) -> str:
    s = f"{v:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _calcular_avance_desde_cantidad(cantidad, cantidad_ejecutada) -> Decimal:
    """Replica la fórmula =E12/D12 de Excel (% Avance = Cantidad Ejecutada / Cantidad)."""
    if cantidad and cantidad > 0:
        return (cantidad_ejecutada / cantidad).quantize(num("0.0001"))
    return Decimal("0")


def _cargar_partidas(cot, partidas, previos=None):
    previos = previos or {}
    for i, x in enumerate(partidas, start=1):
        desc_limpia = x["descripcion"].strip()
        cant = x["cantidad"]
        # Si el Excel traía cantidad_ejecutada la toma; si no, recupera la previa
        cant_ejec = x.get("cantidad_ejecutada")
        if cant_ejec is None:
            cant_ejec = previos.get(desc_limpia, (Decimal("0"), 0))[0]

        if cant and cant > 0 and cant_ejec > 0:
            avance = _calcular_avance_desde_cantidad(cant, cant_ejec)
        else:
            avance = x.get("avance") or previos.get(desc_limpia, (Decimal("0"), 0))[1]

        pa = Partida(
            orden=i,
            descripcion=x["descripcion"],
            unidad=x["unidad"],
            cantidad=cant,
            total_presupuestado=x["total"],
            avance=avance,
            costo_empresa=x.get("costo"),  # columna "Costo" del Excel (vacía = 70 % automático)
        )
        if hasattr(pa, "cantidad_ejecutada"):
            pa.cantidad_ejecutada = cant_ejec
        cot.partidas.append(pa)


def _vacia(cot) -> bool:
    """Sin datos cargados: todas sus filas en blanco."""
    return not any(
        (pa.descripcion or "").strip() or (pa.unidad or "").strip()
        or pa.cantidad or getattr(pa, "cantidad_ejecutada", 0)
        or pa.total_presupuestado or pa.avance or pa.costo_empresa
        for pa in cot.partidas
    )


def _cotizacion_de(p, cid) -> Cotizacion | None:
    cot = db.session.get(Cotizacion, cid)
    return cot if cot and cot.presupuesto_id == p.id else None


@bp.post("/cotizacion/<int:cid>/guardar")
@requiere_presupuesto
def guardar(p, cid):
    cot = _cotizacion_de(p, cid)
    if cot is None:
        flash("Cotización no encontrada.", "danger")
        return redirect(url_for("presupuestos.lista"))

    f = request.form
    ids = f.getlist("id")
    # Se mantiene 'avance' como respaldo por si alguna vista aún lo envía,
    # pero 'cantidad_ejecutada' manda según la fórmula =E12/D12 de Excel.
    columnas = [f.getlist(k) for k in ("descripcion", "unidad", "cantidad", "total")]
    if any(len(c) != len(ids) for c in columnas):
        flash("El formulario llegó incompleto; vuelve a intentarlo.", "danger")
        return redirect(url_for("presupuestos.lista"))

    cantidades_ejec = f.getlist("cantidad_ejecutada")
    if len(cantidades_ejec) != len(ids):
        cantidades_ejec = None

    avances_form = f.getlist("avance")
    if len(avances_form) != len(ids):
        avances_form = None

    # COSTO EMPRESA (opcional): vacío = automático =G*0,7
    costos = f.getlist("costo")
    if len(costos) != len(ids):
        costos = None

    existentes = {pa.id: pa for pa in cot.partidas}
    for orden, (pid, desc, unidad, cant, total) in enumerate(zip(ids, *columnas), start=1):
        idx = orden - 1
        pa = existentes.get(entero(pid, 0))
        if pa is None:
            pa = Partida()
            cot.partidas.append(pa)

        pa.orden = orden
        pa.descripcion = desc.strip()[:2000]
        pa.unidad = unidad.strip()[:20]
        pa.cantidad = max(num(cant), 0)
        pa.total_presupuestado = max(monto(total), 0).quantize(num("0.0001"))

        # Cálculo de CANTIDAD EJECUTADA y % AVANCE (=E12/D12)
        if cantidades_ejec is not None:
            c_ej = max(num(cantidades_ejec[idx]), 0)
            if hasattr(pa, "cantidad_ejecutada"):
                pa.cantidad_ejecutada = c_ej
            pa.avance = _calcular_avance_desde_cantidad(pa.cantidad, c_ej)
        elif avances_form is not None:
            pa.avance = pct(avances_form[idx]) or 0
            if hasattr(pa, "cantidad_ejecutada"):
                pa.cantidad_ejecutada = (pa.cantidad * pa.avance).quantize(num("0.0001"))
        else:
            pa.avance = 0

        if costos is not None:
            c = costos[idx].strip()
            pa.costo_empresa = max(monto(c), 0).quantize(num("0.0001")) if c else None

    db.session.commit()
    return redirect(url_for("presupuestos.lista", guardada=cot.numero, _anchor=f"cot-{cot.numero}"))


@bp.post("/presupuestos/agregar-filas")
@requiere_presupuesto
def agregar_filas(p):
    """AGREGAR FILAS A LAS COTIZACIONES (todas o una)."""
    n = entero(request.form.get("filas"), 0, 0, 500)
    p.filas_por_cotizacion = n
    if n == 0:
        db.session.commit()
        flash("Filas por cotización en 0: las cotizaciones nuevas se crean sin filas. "
              "Escribe un número mayor que 0 para agregar filas.", "info")
        return redirect(url_for("presupuestos.lista"))
    destino = request.form.get("destino", "todas")
    if destino == "todas":
        for cot in p.cotizaciones:
            cot.agregar_filas(n)
        msg = f"Se agregaron {n} filas a cada cotización."
    else:
        cot = _cotizacion_de(p, entero(destino, 0))
        if cot is None:
            flash("Cotización no encontrada.", "danger")
            return redirect(url_for("presupuestos.lista"))
        cot.agregar_filas(n)
        msg = f"Se agregaron {n} filas a la {cot.titulo}."
    db.session.commit()
    flash(msg, "success")
    return redirect(url_for("presupuestos.lista"))


@bp.post("/presupuestos/moneda")
@requiere_presupuesto
def cambiar_moneda(p):
    """Lista MONEDA de la hoja PRESUPUESTOS: solo cambia el símbolo (Bs., $ o €), no convierte montos."""
    moneda = request.form.get("moneda", "")
    if moneda not in MONEDAS:
        return jsonify(ok=False, error="Moneda no válida."), 400
    p.moneda = moneda
    db.session.commit()
    return jsonify(ok=True, moneda=moneda)


@bp.post("/partida/<int:pid>/eliminar")
@requiere_presupuesto
def eliminar_partida(p, pid):
    pa = db.session.get(Partida, pid)
    if pa is None or pa.cotizacion.presupuesto_id != p.id:
        flash("Partida no encontrada.", "danger")
        return redirect(url_for("presupuestos.lista"))
    cot = pa.cotizacion
    cot.partidas.remove(pa)
    for i, resto in enumerate(cot.partidas, start=1):
        resto.orden = i
    db.session.commit()
    flash("Partida eliminada.", "info")
    return redirect(url_for("presupuestos.lista", _anchor=f"cot-{cot.numero}"))