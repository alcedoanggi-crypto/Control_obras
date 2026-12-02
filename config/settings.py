import os
import secrets
from datetime import timedelta
from pathlib import Path

from sqlalchemy.engine import URL

BASE_DIR = Path(__file__).resolve().parent.parent


def _cargar_dotenv(ruta_env: Path) -> None:
    """Carga variables desde .env si existe, sin sobrescribir variables ya definidas."""
    try:
        from dotenv import load_dotenv

        load_dotenv(ruta_env, override=False)
        return
    except ImportError:
        pass

    if not ruta_env.is_file():
        return

    try:
        for linea in ruta_env.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            clave, valor = linea.split("=", 1)
            clave = clave.strip()
            valor = valor.strip().strip('"').strip("'")
            if clave and clave not in os.environ:
                os.environ[clave] = valor
    except OSError:
        pass


_cargar_dotenv(BASE_DIR / ".env")


def _database_uri() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    return URL.create(
        "postgresql+psycopg",
        username=os.environ.get("POSTGRES_USER", "obras"),
        password=os.environ.get("POSTGRES_PASSWORD", "obras"),
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ.get("POSTGRES_DB", "control_obras"),
    ).render_as_string(hide_password=False)


def _secret_key(upload_dir: Path) -> str:
    """SECRET_KEY del .env; si falta, una persistente en el volumen de archivos.

    Con varios workers de gunicorn una clave aleatoria por proceso rompería
    las sesiones y el CSRF, por eso se guarda en disco.
    """
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    archivo = upload_dir / ".secret_key"
    try:
        upload_dir.mkdir(parents=True, exist_ok=True)
        if not archivo.exists():
            archivo.write_text(secrets.token_hex(32))
        return archivo.read_text().strip()
    except OSError:
        return secrets.token_hex(32)


class Config:
    UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", BASE_DIR / "uploads"))
    SECRET_KEY = _secret_key(UPLOAD_DIR)
    SQLALCHEMY_DATABASE_URI = _database_uri()
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    WTF_CSRF_TIME_LIMIT = None
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # Fotos de obra de hasta ~15 MB cada una (las de teléfono pesan bastante)
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    # Cada fila de una cotización envía 7 campos: Flask acepta 1000 por defecto
    # (≈140 filas). Con 20000 se pueden guardar cotizaciones de cientos de filas.
    MAX_FORM_PARTS = 20000
    # Copias de seguridad (las crea el servicio «respaldo» de docker-compose)
    RESPALDOS_DIR = Path(os.environ.get("RESPALDOS_DIR", BASE_DIR / "respaldos"))
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
    # La sesión se cierra sola tras estos minutos sin usar el sistema
    MINUTOS_INACTIVIDAD = int(os.environ.get("MINUTOS_INACTIVIDAD", "60"))

    # Primer administrador (lo crea `flask init-db` si no hay usuarios)
    ADMIN_USUARIO = os.environ.get("ADMIN_USUARIO", "admin").strip().lower()
    ADMIN_NOMBRE = os.environ.get("ADMIN_NOMBRE", "Administrador")
    ADMIN_CLAVE = os.environ.get("ADMIN_CLAVE", "")

    SEED_DEMO = os.environ.get("SEED_DEMO", "false").lower() in ("1", "true", "si", "yes")