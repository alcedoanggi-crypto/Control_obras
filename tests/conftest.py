import os
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp())
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["UPLOAD_DIR"] = str(_TMP)

from app import create_app  # noqa: E402
from config.database import db  # noqa: E402
from config.settings import Config  # noqa: E402


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL", "sqlite://")
    SQLALCHEMY_ENGINE_OPTIONS = {}
    UPLOAD_DIR = _TMP


@pytest.fixture()
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        from commands import cargar_demo
        from models import Usuario

        cargar_demo()
        for usuario, rol in (("admin", "admin"), ("jefe", "visor")):
            u = Usuario(usuario=usuario, nombre=usuario.title(), rol=rol, activo=True, debe_cambiar_clave=False)
            u.set_clave("clave-segura-123")
            db.session.add(u)
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


def _login(app, usuario):
    c = app.test_client()
    r = c.post("/login", data={"usuario": usuario, "clave": "clave-segura-123"})
    assert r.status_code == 302
    return c


@pytest.fixture()
def client(app):
    """Cliente con sesión de administrador."""
    return _login(app, "admin")


@pytest.fixture()
def jefe(app):
    """Cliente con sesión de «solo reporte»."""
    return _login(app, "jefe")
