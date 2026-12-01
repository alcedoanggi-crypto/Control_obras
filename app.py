import os
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from flask import Flask, abort, flash, redirect, request, url_for
from flask_login import LoginManager, current_user
from flask_wtf.csrf import CSRFError, CSRFProtect
from jinja2 import pass_context

from config.database import db
from config.settings import Config

csrf = CSRFProtect()
login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Inicia sesión para continuar."
login_manager.login_message_category = "info"

# --- Permisología -----------------------------------------------------------
# Rutas sin sesión
PUBLICAS = {"auth.login", "static"}
# Mientras el usuario tenga clave temporal solo puede cambiarla o salir
CLAVE_TEMPORAL = PUBLICAS | {"auth.cambiar_clave", "auth.logout"}
# Rol «visor» (jefe): solo ver el reporte, cambiar de presupuesto y ver logos/fotos
PERMISOS_VISOR = CLAVE_TEMPORAL | {"reporte.ver", "reporte.api", "panel.abrir", "empresas.archivo"}


def redondear(valor, decimales=2) -> Decimal:
    """Redondeo como Excel: mitad hacia arriba sobre el valor visible
    (2612,535 → 2612,54; el float binario daría 2612,53)."""
    try:
        d = Decimal(repr(float(valor or 0)))
    except (TypeError, ValueError, InvalidOperation):
        d = Decimal(0)
    return d.quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)


def fmt_num(valor, decimales=2) -> str:
    """1234.5 → '1.234,50' (formato venezolano)."""
    s = f"{redondear(valor, decimales):,.{decimales}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def create_app(config_object=Config):
    app = Flask(__name__, template_folder="views", static_folder="static")
    app.config.from_object(config_object)
    for sub in ("logos", "fotos"):
        (app.config["UPLOAD_DIR"] / sub).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)

    @login_manager.user_loader
    def cargar_usuario(user_id):
        from models import Usuario

        return db.session.get(Usuario, int(user_id))

    @app.url_defaults
    def version_estaticos(endpoint, values):
        """?v=<fecha del archivo> en CSS/JS: tras cada actualización el navegador
        (también el del teléfono) descarga la versión nueva en vez de usar la guardada."""
        if endpoint == "static" and "filename" in values and "v" not in values:
            ruta = os.path.join(app.static_folder, values["filename"])
            try:
                values["v"] = int(os.stat(ruta).st_mtime)
            except OSError:
                pass

    @app.before_request
    def control_de_acceso():
        ep = request.endpoint or ""
        if ep in PUBLICAS:
            return None
        if not current_user.is_authenticated:
            return login_manager.unauthorized()
        if current_user.debe_cambiar_clave and ep not in CLAVE_TEMPORAL:
            return redirect(url_for("auth.cambiar_clave"))
        if not current_user.es_admin and ep not in PERMISOS_VISOR:
            if request.method == "GET":
                if ep != "panel.inicio":
                    flash("Tu usuario solo tiene acceso al Reporte de Obra.", "warning")
                return redirect(url_for("reporte.ver"))
            abort(403)
        return None

    @pass_context
    def money(ctx, valor, moneda=None):
        """Monto con el símbolo de la moneda del presupuesto (Bs., $ o €)."""
        if not moneda:
            p = ctx.get("p") or ctx.get("p_activo")
            moneda = getattr(p, "moneda", None) or "$"
        return f"{moneda} {fmt_num(valor, 2)}"

    app.add_template_filter(money, "money")
    app.add_template_filter(lambda v, d=2: fmt_num(v, d), "num")
    app.add_template_filter(lambda v, d=1: fmt_num((float(v or 0)) * 100, d) + "%", "pct")
    app.add_template_filter(lambda d: d.strftime("%d/%m/%Y") if d else "—", "fecha")
    app.add_template_filter(lambda d: d.isoformat() if d else "", "iso")
    # Casilla de monto (texto): 1.234,56 · conserva hasta 4 decimales si los tiene
    def monto_input(v):
        if not v:
            return ""
        s = fmt_num(v, 4)
        entero_, dec = s.split(",")
        dec = dec.rstrip("0").ljust(2, "0")
        return f"{entero_},{dec}"

    app.add_template_filter(monto_input, "ve")
    # Valor para <input type=number>: siempre con punto decimal
    app.add_template_filter(lambda v, d=2: f"{float(v or 0):.{d}f}".rstrip("0").rstrip(".") if v else "", "inp")

    @app.context_processor
    def globales():
        from controllers._util import presupuesto_activo
        from models import Empresa, Presupuesto

        return {
            "p_activo": presupuesto_activo(),
            "todos_presupuestos": Presupuesto.query.order_by(Presupuesto.id.desc()).limit(50).all(),
            "todas_empresas": Empresa.query.order_by(Empresa.nombre).all(),
        }

    @app.after_request
    def cabeceras(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        if current_user.is_authenticated and resp.mimetype == "text/html":
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    @app.errorhandler(413)
    def muy_grande(_e):
        flash("El archivo es demasiado grande (máximo 16 MB).", "danger")
        return redirect(request.referrer or "/")

    @app.errorhandler(CSRFError)
    def csrf_vencido(_e):
        flash("La sesión del formulario venció. Vuelve a intentarlo.", "warning")
        return redirect(request.referrer or "/")

    from controllers import registrar_blueprints

    registrar_blueprints(app)

    from commands import registrar_comandos

    registrar_comandos(app)
    return app
