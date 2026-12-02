import os
import time
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from flask import Flask, abort, flash, g, redirect, request, session, url_for
from flask_login import LoginManager, current_user, logout_user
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
# Presupuesto CERRADO: estas acciones (POST) quedan bloqueadas
BLOQUEO_CERRADO_BP = {"presupuestos", "evidencias"}
BLOQUEO_CERRADO_EP = {"panel.guardar", "panel.nueva_cotizacion", "panel.eliminar_cotizacion", "panel.eliminar"}

# El navegador solo carga código de este servidor y de cdn.jsdelivr.net (Bootstrap y Chart.js)
CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "font-src 'self' data: https://cdn.jsdelivr.net; "
    "img-src 'self' data: blob:; "
    "connect-src 'self' https://cdn.jsdelivr.net; "
    "frame-ancestors 'none'; form-action 'self'; base-uri 'self'; object-src 'none'"
)

# Nombres legibles para la bitácora
ACCIONES_AUDITADAS = {
    "auth.cambiar_clave": "Cambio de clave propia",
    "panel.guardar": "Guardar datos del presupuesto",
    "panel.nuevo": "Nuevo presupuesto",
    "panel.nuevo_automatico": "Nuevo presupuesto automático (Excel)",
    "panel.eliminar": "ELIMINAR presupuesto",
    "panel.nueva_cotizacion": "Nueva cotización",
    "panel.eliminar_cotizacion": "ELIMINAR cotización",
    "presupuestos.importar_excel": "Importar Excel",
    "presupuestos.guardar": "Guardar cotización",
    "presupuestos.agregar_filas": "Agregar filas",
    "presupuestos.cambiar_moneda": "Cambiar moneda",
    "presupuestos.eliminar_partida": "Eliminar partida",
    "evidencias.guardar_curva": "Guardar curva de avance",
    "evidencias.subir_foto": "Subir foto",
    "evidencias.eliminar_foto": "Eliminar foto",
    "evidencias.observaciones": "Guardar observaciones",
    "empresas.nueva": "Nueva empresa",
    "empresas.editar": "Editar empresa",
    "empresas.quitar_logo": "Quitar logo",
    "empresas.eliminar": "ELIMINAR empresa",
    "usuarios.nuevo": "Nuevo usuario",
    "usuarios.editar": "Editar usuario",
    "usuarios.restablecer": "Restablecer clave de usuario",
    "usuarios.eliminar": "ELIMINAR usuario",
    "inventario.cerrar": "Cerrar presupuesto",
    "inventario.reabrir": "Reabrir presupuesto",
    "inventario.generar_respaldo": "Solicitar respaldo",
    "seguridad.vaciar": "VACIAR TODA LA INFORMACIÓN",
    "reporte.recordar_cotizacion": "Cambiar cotización del reporte",
}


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
        # Cierre de sesión por inactividad
        ahora = time.time()
        ultima = session.get("ultima_actividad", ahora)
        if ahora - ultima > app.config["MINUTOS_INACTIVIDAD"] * 60:
            from models import Bitacora

            Bitacora.registrar("Sesión vencida por inactividad", "")
            logout_user()
            session.clear()
            flash(f"Tu sesión se cerró por {app.config['MINUTOS_INACTIVIDAD']} minutos de inactividad. "
                  "Vuelve a ingresar.", "info")
            return redirect(url_for("auth.login"))
        session["ultima_actividad"] = ahora
        if current_user.debe_cambiar_clave and ep not in CLAVE_TEMPORAL:
            return redirect(url_for("auth.cambiar_clave"))
        if not current_user.es_admin and ep not in PERMISOS_VISOR:
            if request.method == "GET":
                if ep != "panel.inicio":
                    flash("Tu usuario solo tiene acceso al Reporte de Obra.", "warning")
                return redirect(url_for("reporte.ver"))
            abort(403)
        if request.method == "POST" and (
            ep.split(".")[0] in BLOQUEO_CERRADO_BP or ep in BLOQUEO_CERRADO_EP
        ):
            from controllers._util import presupuesto_activo
            from models import Presupuesto

            pid = (request.view_args or {}).get("pid") if ep == "panel.eliminar" else None
            p = db.session.get(Presupuesto, pid) if pid else presupuesto_activo()
            if p is not None and p.cerrado:
                from controllers._util import no_auditar

                no_auditar("Bloqueado: presupuesto cerrado", f"{ep} · presupuesto {p.numero}")
                flash(f"El presupuesto {p.numero} está CERRADO (solo lectura). "
                      "Reábrelo en Inventario para modificarlo.", "warning")
                return redirect(request.referrer or url_for("inventario.lista"))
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
    # Fechas guardadas en UTC → hora de Venezuela (UTC-4, sin horario de verano)
    app.add_template_filter(
        lambda d: (d - timedelta(hours=4)).strftime("%d/%m/%Y %I:%M:%S %p") if d else "—", "hora_local")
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
    def auditar(resp):
        """Bitácora: cada cambio (POST) que hace un usuario queda registrado."""
        ep = request.endpoint or ""
        if (request.method == "POST" and ep not in ("auth.login", "auth.logout", "static")
                and current_user.is_authenticated and resp.status_code < 400
                and not g.get("sin_auditoria")):
            from controllers._util import presupuesto_activo
            from models import Bitacora

            accion = ACCIONES_AUDITADAS.get(ep, ep)
            args = ", ".join(f"{k}={v}" for k, v in (request.view_args or {}).items())
            p = presupuesto_activo()
            detalle = " · ".join(x for x in (f"presupuesto activo {p.numero}" if p else "", args) if x)
            try:
                Bitacora.registrar(accion, detalle)
            except Exception:  # la bitácora nunca debe romper la operación del usuario
                db.session.rollback()
        return resp

    @app.after_request
    def cabeceras(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        resp.headers.setdefault("Content-Security-Policy", CSP)
        resp.headers["Server"] = "control-obras"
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
