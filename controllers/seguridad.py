"""SEGURIDAD: bitácora de acciones y «Vaciar toda la información» (empezar de cero)."""
from datetime import datetime, timedelta

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for
from flask_login import current_user

from config.database import db
from models import Bitacora, Empresa, Presupuesto

from ._util import borrar_archivo, no_auditar

bp = Blueprint("seguridad", __name__)

FRASE_VACIAR = "VACIAR TODO"
MINUTOS_RESPALDO_RECIENTE = 30


@bp.get("/seguridad/bitacora")
def bitacora():
    q = Bitacora.query.order_by(Bitacora.fecha.desc())
    filtro = request.args.get("f") or ""
    if filtro == "fallos":
        q = q.filter(Bitacora.ok.is_(False))
    elif filtro == "ingresos":
        q = q.filter(Bitacora.accion.like("Ingreso%"))
    elif filtro == "eliminaciones":
        q = q.filter(db.or_(Bitacora.accion.like("ELIMINAR%"), Bitacora.accion.like("VACIAR%")))
    return render_template("seguridad/bitacora.html", registros=q.limit(500).all(), filtro=filtro)


def respaldo_reciente():
    """El respaldo más nuevo de la carpeta, si se hizo en los últimos 30 minutos."""
    carpeta = current_app.config["RESPALDOS_DIR"]
    limite = datetime.now().timestamp() - MINUTOS_RESPALDO_RECIENTE * 60
    recientes = [f for f in carpeta.glob("respaldo_*.tar.gz") if f.stat().st_mtime >= limite] if carpeta.exists() else []
    return max(recientes, key=lambda f: f.stat().st_mtime).name if recientes else None


@bp.route("/seguridad/vaciar", methods=["GET", "POST"])
def vaciar():
    conteo = {
        "empresas": Empresa.query.count(),
        "presupuestos": Presupuesto.query.count(),
    }
    respaldo = respaldo_reciente()
    if request.method == "POST":
        errores = []
        if not respaldo:
            errores.append(f"Primero genera un respaldo (debe tener menos de {MINUTOS_RESPALDO_RECIENTE} minutos).")
        if not current_user.check_clave(request.form.get("clave") or ""):
            errores.append("La clave no es correcta.")
        if (request.form.get("frase") or "").strip().upper() != FRASE_VACIAR:
            errores.append(f"Escribe exactamente «{FRASE_VACIAR}» para confirmar.")
        if errores:
            for e in errores:
                flash(e, "danger")
            no_auditar("VACIAR (rechazado)", "; ".join(errores))
            return redirect(url_for("seguridad.vaciar"))

        logos = [e.logo for e in Empresa.query.all() if e.logo]
        fotos = [f.archivo for p in Presupuesto.query.all() for f in p.fotos]
        for p in Presupuesto.query.all():  # borra cotizaciones, partidas, curva y fotos (cascada)
            db.session.delete(p)
        db.session.flush()
        for e in Empresa.query.all():
            db.session.delete(e)
        db.session.commit()
        for nombre in logos:
            borrar_archivo("logos", nombre)
        for nombre in fotos:
            borrar_archivo("fotos", nombre)
        Bitacora.registrar("VACIAR TODA LA INFORMACIÓN",
                           f"{conteo['empresas']} empresas, {conteo['presupuestos']} presupuestos · respaldo {respaldo}")
        g.sin_auditoria = True
        flash(f"Sistema vaciado: se borraron {conteo['empresas']} empresas y {conteo['presupuestos']} presupuestos. "
              f"Los usuarios y sus claves se conservan. Respaldo previo: {respaldo}.", "success")
        return redirect(url_for("empresas.lista"))
    return render_template("seguridad/vaciar.html", conteo=conteo, respaldo=respaldo,
                           frase=FRASE_VACIAR, minutos=MINUTOS_RESPALDO_RECIENTE)
