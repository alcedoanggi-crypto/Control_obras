"""EMPRESAS Y CARGA DE ARCHIVOS (logo)."""
from flask import Blueprint, current_app, flash, redirect, render_template, request, send_from_directory, url_for
from werkzeug.exceptions import NotFound

from config.database import db
from models import Empresa

from ._util import SUBCARPETAS, borrar_archivo, guardar_imagen, no_auditar

bp = Blueprint("empresas", __name__)


@bp.get("/empresas")
def lista():
    return render_template("empresas/lista.html", empresas=Empresa.query.order_by(Empresa.nombre).all())


def _guardar(e: Empresa, es_nueva: bool):
    e.nombre = request.form.get("nombre", "")
    e.rif = (request.form.get("rif") or "").strip()[:30]
    e.contacto = (request.form.get("contacto") or "").strip()[:150]
    errores = e.validar()
    logo = request.files.get("logo")
    nuevo_logo = None
    if not errores and logo and logo.filename:
        try:
            nuevo_logo = guardar_imagen(logo, "logos")
        except ValueError as ex:
            errores.append(str(ex))
    if errores:
        db.session.rollback()
        for msg in errores:
            flash(msg, "danger")
        return render_template("empresas/form.html", e=e, es_nueva=es_nueva), 422
    anterior = None
    if nuevo_logo:
        anterior, e.logo = e.logo, nuevo_logo
    if es_nueva:
        db.session.add(e)
    db.session.commit()
    borrar_archivo("logos", anterior)
    flash(f"Empresa «{e.nombre}» guardada.", "success")
    return redirect(url_for("empresas.lista"))


@bp.route("/empresas/nueva", methods=["GET", "POST"])
def nueva():
    e = Empresa()
    if request.method == "POST":
        return _guardar(e, True)
    return render_template("empresas/form.html", e=e, es_nueva=True)


@bp.route("/empresas/<int:eid>/editar", methods=["GET", "POST"])
def editar(eid):
    e = db.get_or_404(Empresa, eid)
    if request.method == "POST":
        return _guardar(e, False)
    return render_template("empresas/form.html", e=e, es_nueva=False)


@bp.post("/empresas/<int:eid>/logo/eliminar")
def quitar_logo(eid):
    e = db.get_or_404(Empresa, eid)
    anterior, e.logo = e.logo, None
    db.session.commit()
    borrar_archivo("logos", anterior)
    flash("Logo eliminado.", "info")
    return redirect(url_for("empresas.editar", eid=eid))


@bp.post("/empresas/<int:eid>/eliminar")
def eliminar(eid):
    """Elimina la empresa con TODOS sus presupuestos (cotizaciones, curva y fotos).
    No borra presupuestos cerrados (hay que reabrirlos primero)."""
    e = db.get_or_404(Empresa, eid)
    cerrados = [p.numero for p in e.presupuestos if p.cerrado]
    if cerrados:
        flash(f"No se puede eliminar: tiene presupuestos CERRADOS ({', '.join(cerrados)}). "
              "Reábrelos en Inventario si de verdad quieres borrarlos.", "warning")
        no_auditar("ELIMINAR empresa (rechazado)", f"tiene presupuestos cerrados · empresa {e.nombre}")
        return redirect(url_for("empresas.lista"))
    nombre, logo = e.nombre, e.logo
    fotos = [f.archivo for p in e.presupuestos for f in p.fotos]
    numeros = [p.numero for p in e.presupuestos]
    for p in list(e.presupuestos):
        db.session.delete(p)
    db.session.flush()
    db.session.delete(e)
    db.session.commit()
    borrar_archivo("logos", logo)
    for a in fotos:
        borrar_archivo("fotos", a)
    extra = f" y sus presupuestos {', '.join(numeros)}" if numeros else ""
    flash(f"Empresa «{nombre}»{extra} eliminados.", "info")
    return redirect(url_for("empresas.lista"))


@bp.get("/uploads/<carpeta>/<path:nombre>")
def archivo(carpeta, nombre):
    if carpeta not in SUBCARPETAS:
        raise NotFound()
    resp = send_from_directory(current_app.config["UPLOAD_DIR"] / carpeta, nombre, max_age=86400)
    return resp
