"""Utilidades compartidas por los controladores."""
import re
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import current_app, flash, redirect, session, url_for
from PIL import Image, UnidentifiedImageError

from config.database import db
from models import Presupuesto

EXTENSIONES = {"jpg", "jpeg", "png", "webp", "gif"}
FORMATOS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}
SUBCARPETAS = {"logos", "fotos"}


# --- Presupuesto activo (el que se ve en todas las secciones) --------------

def presupuesto_activo():
    pid = session.get("presupuesto_id")
    p = db.session.get(Presupuesto, pid) if pid else None
    if p is None:
        p = Presupuesto.query.order_by(Presupuesto.id.desc()).first()
        if p:
            session["presupuesto_id"] = p.id
    return p


def activar(p):
    session["presupuesto_id"] = p.id


def requiere_presupuesto(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        p = presupuesto_activo()
        if p is None:
            flash("Primero crea un presupuesto.", "warning")
            return redirect(url_for("panel.inicio"))
        return vista(p, *args, **kwargs)

    return envoltura


# --- Bitácora ----------------------------------------------------------------

def no_auditar(accion: str, detalle: str = ""):
    """La acción fue rechazada: se anota como fallo y la auditoría automática no la
    registra como hecha."""
    from flask import g
    from models import Bitacora

    g.sin_auditoria = True
    Bitacora.registrar(accion, detalle, ok=False)


# --- Lectura de formularios ------------------------------------------------

def num(texto, defecto="0") -> Decimal:
    """Acepta 1234.56 (input number) y 1.234,56 (formato venezolano)."""
    s = (texto or "").strip().replace(" ", "").replace("$", "")
    if not s:
        s = defecto
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        valor = Decimal(s)
    except InvalidOperation:
        valor = Decimal(defecto)
    return valor if valor.is_finite() else Decimal(defecto)


def monto(texto, defecto="0") -> Decimal:
    """Casilla de monto escrita a mano: 1.000,00 · 1000,5 · 1.000 (= mil) · 1000.50."""
    s = (texto or "").strip().replace(" ", "")
    s = re.sub(r"^(Bs\.?|\$|€)", "", s, flags=re.I)
    if "," not in s and re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")          # solo puntos de miles
    return num(s, defecto)


def pct(texto, maximo=100):
    """'50' → 0.5 (fracción). Vacío → None. Se limita a 0..maximo %."""
    if texto is None or not str(texto).strip():
        return None
    v = num(texto)
    v = min(max(v, Decimal(0)), Decimal(maximo))
    return v / 100


def entero(texto, defecto=0, minimo=None, maximo=None) -> int:
    try:
        v = int(str(texto).strip())
    except (TypeError, ValueError):
        v = defecto
    if minimo is not None:
        v = max(v, minimo)
    if maximo is not None:
        v = min(v, maximo)
    return v


def fecha(texto):
    try:
        return datetime.strptime((texto or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


# --- Archivos (logo y fotos) -----------------------------------------------

def guardar_imagen(archivo, subcarpeta: str) -> str:
    """Valida que sea una imagen real y la guarda con nombre aleatorio."""
    if subcarpeta not in SUBCARPETAS:
        raise ValueError("Carpeta no permitida.")
    if not archivo or not archivo.filename:
        raise ValueError("Selecciona una imagen.")
    ext = archivo.filename.rsplit(".", 1)[-1].lower() if "." in archivo.filename else ""
    if ext not in EXTENSIONES:
        raise ValueError("Formato no permitido. Usa JPG, PNG, WEBP o GIF.")
    try:
        img = Image.open(archivo.stream)
        formato = img.format
        img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise ValueError("El archivo no es una imagen válida.")
    if formato not in FORMATOS:
        raise ValueError("Formato no permitido. Usa JPG, PNG, WEBP o GIF.")

    carpeta = current_app.config["UPLOAD_DIR"] / subcarpeta
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = f"{uuid.uuid4().hex}.{FORMATOS[formato]}"
    archivo.stream.seek(0)
    archivo.save(carpeta / nombre)
    if subcarpeta == "logos":
        recortar_margen(carpeta / nombre)
    return nombre


def recortar_margen(ruta, umbral: int = 240, aire: float = 0.04) -> bool:
    """Quita el margen blanco o transparente alrededor de un logo, para que todos
    ocupen el recuadro por igual. Deja un pequeño «aire» (4 %). Devuelve True si recortó."""
    try:
        with Image.open(ruta) as img:
            if getattr(img, "is_animated", False):
                return False
            formato = img.format
            rgba = img.convert("RGBA")
        # Píxel «con contenido»: no transparente y no casi blanco
        alfa = rgba.getchannel("A").point(lambda a: 255 if a > 16 else 0)
        gris = rgba.convert("L").point(lambda v: 255 if v < umbral else 0)
        from PIL import ImageChops

        caja = ImageChops.multiply(alfa, gris).getbbox()
        if not caja:
            return False
        x0, y0, x1, y1 = caja
        ancho, alto = rgba.size
        if (x1 - x0) >= ancho * 0.97 and (y1 - y0) >= alto * 0.97:
            return False  # ya no tiene margen que quitar
        m = int(max(x1 - x0, y1 - y0) * aire)
        caja = (max(x0 - m, 0), max(y0 - m, 0), min(x1 + m, ancho), min(y1 + m, alto))
        recorte = rgba.crop(caja)
        if formato == "JPEG":
            recorte.convert("RGB").save(ruta, "JPEG", quality=95)
        elif formato == "GIF":
            recorte.save(ruta, "GIF")
        else:
            recorte.save(ruta, formato or "PNG")
        return True
    except (OSError, ValueError):
        return False


def borrar_archivo(subcarpeta: str, nombre: str | None):
    if not nombre or subcarpeta not in SUBCARPETAS:
        return
    ruta = current_app.config["UPLOAD_DIR"] / subcarpeta / nombre
    try:
        ruta.unlink(missing_ok=True)
    except OSError:
        pass


def hoy() -> date:
    return date.today()
