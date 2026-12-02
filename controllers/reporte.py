"""REPORTE: resultados por cotización, 2 gráficos, curva, fotos y observaciones."""
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for

from config.database import db
from models import Empresa, Presupuesto
from models.reporte import construir_reporte, datos_curva

from ._util import activar, entero, presupuesto_activo

bp = Blueprint("reporte", __name__)


@bp.get("/reporte")
def ver():
    # «BUSCAR REPORTE POR EMPRESA»: abre el presupuesto más reciente de esa empresa
    empresa_id = entero(request.args.get("empresa"), 0)
    if empresa_id:
        p = (
            Presupuesto.query.filter_by(empresa_id=empresa_id)
            .order_by(Presupuesto.fecha_presupuesto.desc(), Presupuesto.id.desc())
            .first()
        )
        if p is None:
            flash("Esa empresa todavía no tiene presupuestos.", "warning")
            return redirect(url_for("reporte.ver"))
        activar(p)
    p = presupuesto_activo()
    if p is None:
        flash("Primero crea un presupuesto.", "warning")
        return redirect(url_for("panel.inicio"))

    cot = entero(request.args.get("cot"), p.cotizacion_reporte or 1, 0)
    rep = construir_reporte(p, cot)
    empresas = Empresa.query.join(Presupuesto).distinct().order_by(Empresa.nombre).all()
    presupuestos_empresa = p.empresa.presupuestos
    # Buscador: todos los presupuestos (empresa, N°, obra) para filtrar mientras se escribe
    buscables = [
        {
            "id": pr.id,
            "numero": pr.numero,
            "empresa": pr.empresa.nombre,
            "obra": pr.obra or "",
            "fecha": pr.fecha_presupuesto.strftime("%d/%m/%Y") if pr.fecha_presupuesto else "",
            "cerrado": pr.cerrado,
            "logo": url_for("empresas.archivo", carpeta="logos", nombre=pr.empresa.logo) if pr.empresa.logo else "",
            "url": url_for("panel.abrir", pid=pr.id, ir="reporte.ver"),
        }
        for pr in Presupuesto.query.order_by(Presupuesto.fecha_presupuesto.desc(), Presupuesto.id.desc()).all()
    ]
    return render_template(
        "reporte.html", p=p, rep=rep, curva=datos_curva(p),
        empresas=empresas, presupuestos_empresa=presupuestos_empresa, buscables=buscables,
    )


@bp.get("/api/reporte/<int:pid>")
def api(pid):
    """JSON para refrescar KPIs y gráficos al cambiar de cotización sin recargar."""
    p = db.session.get(Presupuesto, pid)
    if p is None:
        abort(404)
    cot = entero(request.args.get("cot"), 1, 0)
    rep = construir_reporte(p, cot)
    return jsonify(rep)


@bp.post("/reporte/cotizacion")
def recordar_cotizacion():
    """Guarda la «Cotización a mostrar» por defecto del presupuesto activo."""
    p = presupuesto_activo()
    if p is None:
        abort(404)
    p.cotizacion_reporte = entero(request.form.get("cot"), 1, 0)
    db.session.commit()
    return jsonify(ok=True)
