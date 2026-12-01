"""Inicio de sesión, cierre y cambio de clave propia."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user

from config.database import db
from models import Usuario

bp = Blueprint("auth", __name__)


def destino_inicial(usuario) -> str:
    return url_for("panel.inicio") if usuario.es_admin else url_for("reporte.ver")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(destino_inicial(current_user))
    if request.method == "POST":
        nombre = (request.form.get("usuario") or "").strip().lower()
        clave = request.form.get("clave") or ""
        u = Usuario.query.filter_by(usuario=nombre).first()
        if u and u.bloqueado:
            flash("Usuario bloqueado por intentos fallidos. Espera 5 minutos.", "danger")
        elif u and u.activo and u.check_clave(clave):
            u.registrar_ingreso()
            db.session.commit()
            login_user(u)
            siguiente = request.args.get("next", "")
            # Solo rutas internas (evita redirecciones abiertas)
            if siguiente.startswith("/") and not siguiente.startswith("//") and u.es_admin:
                return redirect(siguiente)
            return redirect(destino_inicial(u))
        else:
            if u and u.activo:
                u.registrar_fallo()
                db.session.commit()
            flash("Usuario o clave incorrectos.", "danger")
    return render_template("auth/login.html")


@bp.post("/logout")
def logout():
    logout_user()
    flash("Sesión cerrada.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/cambiar-clave", methods=["GET", "POST"])
def cambiar_clave():
    if request.method == "POST":
        actual = request.form.get("actual") or ""
        nueva = request.form.get("nueva") or ""
        errores = []
        if not current_user.check_clave(actual):
            errores.append("La clave actual no es correcta.")
        errores += Usuario.validar_clave(nueva)
        if nueva != request.form.get("confirmar"):
            errores.append("La confirmación no coincide.")
        if actual and nueva == actual:
            errores.append("La clave nueva debe ser distinta a la actual.")
        if errores:
            for e in errores:
                flash(e, "danger")
        else:
            current_user.set_clave(nueva)
            current_user.debe_cambiar_clave = False
            db.session.commit()
            flash("Clave actualizada.", "success")
            return redirect(destino_inicial(current_user))
    return render_template("auth/cambiar_clave.html")
