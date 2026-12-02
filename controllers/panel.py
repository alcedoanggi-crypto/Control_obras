"""PANEL_PRESUPUESTO: datos del presupuesto, acciones, resumen, gráficos y estado."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from config.database import db
from models import Cotizacion, Empresa, Presupuesto
from models.reporte import calcular_presupuesto

from ._util import activar, borrar_archivo, entero, fecha, guardar_imagen, hoy, presupuesto_activo, requiere_presupuesto

bp = Blueprint("panel", __name__)


@bp.get("/")
def inicio():
    p = presupuesto_activo()
    if p is None:
        return render_template("panel/vacio.html", hay_empresas=Empresa.query.count() > 0)
    calc = calcular_presupuesto(p)
    graficos = {
        "dona": {
            "labels": ["Ejecutado (avance)", "Pendiente por ejecutar"],
            "data": [
                round(calc["consolidado"]["totales"]["ejecutado"], 2),
                round(calc["consolidado"]["totales"]["pendiente"], 2),
            ],
        },
        "barras": {
            "labels": [f"Cot. {c['numero']}" for c in calc["cotizaciones"]],
            "presupuestado": [round(c["totales"]["total"], 2) for c in calc["cotizaciones"]],
            "avance": [round(c["totales"]["ejecutado"], 2) for c in calc["cotizaciones"]],
            "gastado": [round(c["totales"]["costo_por_ejecutar"], 2) for c in calc["cotizaciones"]],
        },
    }
    empresas_con_pres = (
        Empresa.query.join(Presupuesto).distinct().order_by(Empresa.nombre).all()
    )
    return render_template(
        "panel/panel.html", p=p, calc=calc, graficos=graficos,
        empresas=Empresa.query.order_by(Empresa.nombre).all(),
        empresas_con_pres=empresas_con_pres,
    )


@bp.post("/presupuesto/guardar")
@requiere_presupuesto
def guardar(p):
    f = request.form
    p.numero = f.get("numero", p.numero)
    p.empresa_id = entero(f.get("empresa_id"), p.empresa_id)
    p.fecha_presupuesto = fecha(f.get("fecha_presupuesto")) or p.fecha_presupuesto
    p.fecha_inicio = fecha(f.get("fecha_inicio"))
    p.fecha_corte = fecha(f.get("fecha_corte")) or hoy()
    p.duracion_dias = entero(f.get("duracion_dias"), p.duracion_dias)
    p.moneda = f.get("moneda", p.moneda)
    p.obra = f.get("obra", "").strip()[:200]
    p.cliente = f.get("cliente", "").strip()[:150]
    p.ubicacion = f.get("ubicacion", "").strip()[:250]
    errores = p.validar()
    # LOGO (modo «Editar»): reemplaza el logo de la empresa del presupuesto
    archivo_logo = request.files.get("logo")
    nuevo_logo = None
    if not errores and archivo_logo and archivo_logo.filename:
        try:
            nuevo_logo = guardar_imagen(archivo_logo, "logos")
        except ValueError as ex:
            errores.append(str(ex))
    if errores:
        db.session.rollback()
        for e in errores:
            flash(e, "danger")
    else:
        anterior = None
        if nuevo_logo:
            anterior, p.empresa.logo = p.empresa.logo, nuevo_logo
        db.session.commit()
        borrar_archivo("logos", anterior)
        flash(f"Presupuesto {p.numero} guardado." + (" Logo actualizado." if nuevo_logo else ""), "success")
    return redirect(url_for("panel.inicio"))


@bp.post("/presupuesto/nuevo")
def nuevo():
    empresa = db.session.get(Empresa, entero(request.form.get("empresa_id")))
    if empresa is None:
        flash("Primero registra una empresa.", "warning")
        return redirect(url_for("empresas.nueva"))
    p = Presupuesto(
        numero=(request.form.get("numero") or "").strip() or Presupuesto.siguiente_numero(),
        empresa_id=empresa.id,
        obra=(request.form.get("obra") or "").strip()[:200],
        fecha_presupuesto=hoy(), fecha_inicio=hoy(), fecha_corte=hoy(),
        duracion_dias=entero(request.form.get("duracion_dias"), 30, 1, 3650),
        filas_por_cotizacion=0, semanas_curva=12,
    )
    errores = p.validar()
    if errores:
        for e in errores:
            flash(e, "danger")
        return redirect(request.referrer or url_for("panel.inicio"))
    db.session.add(p)
    p.nueva_cotizacion()
    db.session.commit()
    activar(p)
    flash(f"Presupuesto {p.numero} creado con la COTIZACIÓN 1.", "success")
    return redirect(url_for("panel.inicio"))


@bp.get("/presupuesto/<int:pid>/abrir")
def abrir(pid):
    p = db.get_or_404(Presupuesto, pid)
    activar(p)
    if not current_user.es_admin:  # el jefe solo ve el reporte
        return redirect(url_for("reporte.ver"))
    destino = request.args.get("ir")
    if destino in {"presupuestos.lista", "reporte.ver", "evidencias.ver"}:
        return redirect(url_for(destino))
    return redirect(url_for("panel.inicio"))


@bp.get("/empresa/<int:eid>/abrir")
def abrir_empresa(eid):
    """«OBRA / EMPRESA ▼» del panel: muestra los datos del presupuesto más reciente de esa empresa."""
    e = db.get_or_404(Empresa, eid)
    p = (
        Presupuesto.query.filter_by(empresa_id=e.id)
        .order_by(Presupuesto.fecha_presupuesto.desc(), Presupuesto.id.desc())
        .first()
    )
    if p is None:
        flash(f"«{e.nombre}» todavía no tiene presupuestos. Créale uno con «Nuevo presupuesto».", "warning")
        return redirect(url_for("panel.inicio"))
    activar(p)
    if not current_user.es_admin:
        return redirect(url_for("reporte.ver"))
    return redirect(url_for("panel.inicio"))


@bp.post("/presupuesto/<int:pid>/eliminar")
def eliminar(pid):
    p = db.get_or_404(Presupuesto, pid)
    numero = p.numero
    archivos = [f.archivo for f in p.fotos]
    db.session.delete(p)
    db.session.commit()
    for a in archivos:
        borrar_archivo("fotos", a)
    flash(f"Presupuesto {numero} eliminado.", "info")
    return redirect(url_for("panel.buscar"))


@bp.get("/buscar")
def buscar():
    """BUSCAR POR FECHA (y opcionalmente por empresa)."""
    desde = fecha(request.args.get("desde"))
    hasta = fecha(request.args.get("hasta"))
    empresa_id = entero(request.args.get("empresa"), 0)
    q = Presupuesto.query.join(Empresa)
    if desde:
        q = q.filter(Presupuesto.fecha_presupuesto >= desde)
    if hasta:
        q = q.filter(Presupuesto.fecha_presupuesto <= hasta)
    if empresa_id:
        q = q.filter(Presupuesto.empresa_id == empresa_id)
    resultados = []
    for p in q.order_by(Presupuesto.fecha_presupuesto.desc(), Presupuesto.id.desc()).all():
        calc = calcular_presupuesto(p)
        resultados.append((p, calc))
    return render_template(
        "panel/buscar.html", resultados=resultados, desde=desde, hasta=hasta,
        empresa_id=empresa_id, empresas=Empresa.query.order_by(Empresa.nombre).all(),
    )


@bp.post("/presupuesto/automatico")
def nuevo_automatico():
    """PRESUPUESTO AUTOMÁTICO: con la empresa y un Excel crea en un solo paso el presupuesto
    (N° automático), toma Obra / Ubicación / Cliente del archivo y carga cada hoja con
    partidas como una cotización (todas las filas)."""
    import io

    from models.excel_presupuesto import ErrorImportacion, leer

    from .presupuestos import _cargar_partidas

    empresa = db.session.get(Empresa, entero(request.form.get("empresa_id")))
    if empresa is None:
        flash("Elige la empresa del presupuesto.", "warning")
        return redirect(request.referrer or url_for("panel.inicio"))
    f = request.files.get("archivo")
    if not f or not f.filename or not f.filename.lower().endswith((".xlsx", ".xlsm")):
        flash("Selecciona el archivo de Excel (.xlsx) del presupuesto.", "warning")
        return redirect(request.referrer or url_for("panel.inicio"))
    try:
        datos = leer(io.BytesIO(f.read()))
    except ErrorImportacion as e:
        flash(str(e), "danger")
        return redirect(request.referrer or url_for("panel.inicio"))

    enc = datos["encabezado"]
    p = Presupuesto(
        numero=Presupuesto.siguiente_numero(), empresa_id=empresa.id,
        obra=(enc.get("obra") or "")[:200], ubicacion=(enc.get("ubicacion") or "")[:250],
        cliente=(enc.get("cliente") or "")[:150],
        fecha_presupuesto=hoy(), fecha_inicio=hoy(), fecha_corte=hoy(),
        duracion_dias=entero(request.form.get("duracion_dias"), 30, 1, 3650),
        filas_por_cotizacion=0, semanas_curva=12,
    )
    errores = p.validar()
    if errores:
        for e in errores:
            flash(e, "danger")
        return redirect(request.referrer or url_for("panel.inicio"))
    db.session.add(p)
    total_partidas = 0
    for hoja in datos["hojas"]:
        cot = p.nueva_cotizacion(filas=0)
        _cargar_partidas(cot, hoja["partidas"])
        total_partidas += len(hoja["partidas"])
    db.session.commit()
    activar(p)
    n = len(datos["hojas"])
    flash(f"Presupuesto {p.numero} de {empresa.nombre} creado automáticamente: "
          f"{n} {'cotización' if n == 1 else 'cotizaciones'} con {total_partidas} partidas en total.", "success")
    return redirect(url_for("presupuestos.lista"))


@bp.post("/cotizacion/nueva")
@requiere_presupuesto
def nueva_cotizacion(p):
    cot = p.nueva_cotizacion()
    db.session.commit()
    filas = f"{p.filas_por_cotizacion} filas" if p.filas_por_cotizacion else "sin filas (importa un Excel o agrega filas)"
    flash(f"{cot.titulo} creada {'con ' if p.filas_por_cotizacion else ''}{filas}.", "success")
    return redirect(url_for("presupuestos.lista", _anchor=f"cot-{cot.numero}"))


@bp.post("/cotizacion/eliminar")
@requiere_presupuesto
def eliminar_cotizacion(p):
    cot = db.session.get(Cotizacion, entero(request.form.get("cotizacion_id")))
    if cot is None or cot.presupuesto_id != p.id:
        flash("Selecciona una cotización de este presupuesto.", "warning")
        return redirect(request.referrer or url_for("panel.inicio"))
    titulo = cot.titulo
    p.cotizaciones.remove(cot)
    db.session.flush()
    p.renumerar_cotizaciones()
    if p.cotizacion_reporte and p.cotizacion_reporte > len(p.cotizaciones):
        p.cotizacion_reporte = 1
    db.session.commit()
    flash(f"{titulo} eliminada. Las cotizaciones se renumeraron.", "info")
    return redirect(request.referrer or url_for("panel.inicio"))
