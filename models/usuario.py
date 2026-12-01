import re
from datetime import datetime, timedelta

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from config.database import db

ROLES = {
    "admin": "Administrador (carga y edita la data)",
    "visor": "Solo reporte (consulta el Reporte de Obra)",
}
MAX_INTENTOS = 5
MINUTOS_BLOQUEO = 5


class Usuario(UserMixin, db.Model):
    __tablename__ = "usuarios"

    id = db.Column(db.Integer, primary_key=True)
    usuario = db.Column(db.String(50), nullable=False, unique=True)
    nombre = db.Column(db.String(120), nullable=False)
    rol = db.Column(db.String(10), nullable=False, default="visor")
    clave_hash = db.Column(db.String(255), nullable=False)
    activo = db.Column(db.Boolean, nullable=False, default=True)
    debe_cambiar_clave = db.Column(db.Boolean, nullable=False, default=True)
    intentos_fallidos = db.Column(db.Integer, nullable=False, default=0)
    bloqueado_hasta = db.Column(db.DateTime)
    ultimo_ingreso = db.Column(db.DateTime)
    creado = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def is_active(self):  # Flask-Login: un usuario desactivado no puede entrar
        return bool(self.activo)

    @property
    def es_admin(self) -> bool:
        return self.rol == "admin"

    @property
    def rol_nombre(self) -> str:
        return ROLES.get(self.rol, self.rol)

    def set_clave(self, clave: str):
        self.clave_hash = generate_password_hash(clave)

    def check_clave(self, clave: str) -> bool:
        return check_password_hash(self.clave_hash, clave or "")

    # --- Bloqueo por intentos fallidos ---
    @property
    def bloqueado(self) -> bool:
        return bool(self.bloqueado_hasta and self.bloqueado_hasta > datetime.utcnow())

    def registrar_fallo(self):
        self.intentos_fallidos = (self.intentos_fallidos or 0) + 1
        if self.intentos_fallidos >= MAX_INTENTOS:
            self.bloqueado_hasta = datetime.utcnow() + timedelta(minutes=MINUTOS_BLOQUEO)
            self.intentos_fallidos = 0

    def registrar_ingreso(self):
        self.intentos_fallidos = 0
        self.bloqueado_hasta = None
        self.ultimo_ingreso = datetime.utcnow()

    @staticmethod
    def validar_clave(clave: str) -> list[str]:
        if len(clave or "") < 8:
            return ["La clave debe tener al menos 8 caracteres."]
        return []

    def validar(self) -> list[str]:
        errores = []
        self.usuario = (self.usuario or "").strip().lower()
        self.nombre = (self.nombre or "").strip()
        if not re.fullmatch(r"[a-z0-9._-]{3,50}", self.usuario):
            errores.append("El usuario debe tener 3 a 50 caracteres: letras, números, punto, guion.")
        elif Usuario.query.filter(Usuario.usuario == self.usuario, Usuario.id != (self.id or 0)).first():
            errores.append("Ese nombre de usuario ya existe.")
        if not self.nombre:
            errores.append("El nombre es obligatorio.")
        if self.rol not in ROLES:
            errores.append("Rol no válido.")
        return errores

    @staticmethod
    def admins_activos(excepto_id=None) -> int:
        q = Usuario.query.filter_by(rol="admin", activo=True)
        if excepto_id:
            q = q.filter(Usuario.id != excepto_id)
        return q.count()
