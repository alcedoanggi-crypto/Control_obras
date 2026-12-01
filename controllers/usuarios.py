"""USUARIOS Y PERMISOS (solo administradores)."""
import secrets

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from config.database import db
from models import ROLES, Usuario

bp = Blueprint("usuarios", __name__)


@bp.get("/usuarios")
def lista():
    return render_template(
        "usuarios/lista.html", usuarios=Usuario.query.order_by(Usuario.rol, Usuario.usuario).all(), roles=ROLES
    )


@bp.route("/usuarios/nuevo", methods=["GET", "POST"])
def nuevo():
    u = Usuario(rol="visor", activo=True)
    if request.method == "POST":
        u.usuario = request.form.get("usuario", "")
        u.nombre = request.form.get("nombre", "")
        u.rol = request.form.get("rol", "visor")
        clave = request.form.get("clave") or ""
        errores = u.validar() + Usuario.validar_clave(clave)
        if errores:
            for e in errores:
                flash(e, "danger")
            return render_template("usuarios/form.html", u=u, roles=ROLES, es_nuevo=True), 422
        u.set_clave(clave)
        u.debe_cambiar_clave = True
        db.session.add(u)
        db.session.commit()
        flash(f"Usuario «{u.usuario}» creado. Al entrar por primera vez deberá cambiar su clave.", "success")
        return redirect(url_for("usuarios.lista"))
    return render_template("usuarios/form.html", u=u, roles=ROLES, es_nuevo=True)


@bp.route("/usuarios/<int:uid>/editar", methods=["GET", "POST"])
def editar(uid):
    u = db.get_or_404(Usuario, uid)
    if request.method == "POST":
        u.nombre = request.form.get("nombre", "")
        nuevo_rol = request.form.get("rol", u.rol)
        nuevo_activo = request.form.get("activo") == "1"
        errores = u.validar()
        if nuevo_rol not in ROLES:
            errores.append("Rol no válido.")
        quita_admin = u.es_admin and (nuevo_rol != "admin" or not nuevo_activo)
        if quita_admin and Usuario.admins_activos(excepto_id=u.id) == 0:
            errores.append("Debe quedar al menos un administrador activo.")
        if errores:
            db.session.rollback()
            for e in errores:
                flash(e, "danger")
            return render_template("usuarios/form.html", u=u, roles=ROLES, es_nuevo=False), 422
        u.rol, u.activo = nuevo_rol, nuevo_activo
        db.session.commit()
        flash(f"Permisos de «{u.usuario}» actualizados.", "success")
        return redirect(url_for("usuarios.lista"))
    return render_template("usuarios/form.html", u=u, roles=ROLES, es_nuevo=False)


@bp.post("/usuarios/<int:uid>/restablecer")
def restablecer(uid):
    u = db.get_or_404(Usuario, uid)
    clave = secrets.token_urlsafe(9)
    u.set_clave(clave)
    u.debe_cambiar_clave = True
    u.intentos_fallidos = 0
    u.bloqueado_hasta = None
    db.session.commit()
    flash(f"Clave temporal de «{u.usuario}»: {clave}  (anótala; deberá cambiarla al entrar).", "warning")
    return redirect(url_for("usuarios.lista"))


@bp.post("/usuarios/<int:uid>/eliminar")
def eliminar(uid):
    u = db.get_or_404(Usuario, uid)
    if u.id == current_user.id:
        flash("No puedes eliminar tu propio usuario.", "warning")
    elif u.es_admin and Usuario.admins_activos(excepto_id=u.id) == 0:
        flash("Debe quedar al menos un administrador activo.", "warning")
    else:
        db.session.delete(u)
        db.session.commit()
        flash(f"Usuario «{u.usuario}» eliminado.", "info")
    return redirect(url_for("usuarios.lista"))
