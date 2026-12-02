from datetime import datetime, timedelta

from config.database import db

# Bloqueo por nombre de usuario: demasiados intentos fallidos con el mismo usuario
# (también nombres inexistentes). No se usa la IP porque, detrás de Docker Desktop,
# todos los equipos llegan con la misma IP interna.
MAX_FALLOS_USUARIO = 10
MINUTOS_VENTANA = 15


class Bitacora(db.Model):
    """Bitácora de seguridad: quién hizo qué, cuándo y desde qué IP (nunca guarda claves)."""

    __tablename__ = "bitacora"

    id = db.Column(db.Integer, primary_key=True)
    fecha = db.Column(db.DateTime, default=datetime.utcnow, index=True, nullable=False)
    usuario = db.Column(db.String(50), default="")
    ip = db.Column(db.String(45), default="", index=True)
    accion = db.Column(db.String(60), nullable=False, index=True)
    detalle = db.Column(db.String(300), default="")
    ok = db.Column(db.Boolean, default=True, nullable=False)

    @staticmethod
    def registrar(accion: str, detalle: str = "", ok: bool = True, usuario: str | None = None):
        """Agrega un registro y lo guarda (en su propia transacción corta)."""
        from flask import request
        from flask_login import current_user

        if usuario is None:
            usuario = current_user.usuario if getattr(current_user, "is_authenticated", False) else ""
        ip = request.remote_addr or ""
        db.session.add(Bitacora(usuario=usuario[:50], ip=ip[:45], accion=accion[:60],
                                detalle=(detalle or "")[:300], ok=ok))
        db.session.commit()

    @staticmethod
    def usuario_bloqueado(usuario: str) -> bool:
        desde = datetime.utcnow() - timedelta(minutes=MINUTOS_VENTANA)
        fallos = Bitacora.query.filter(
            Bitacora.usuario == usuario[:50], Bitacora.accion == "Ingreso fallido", Bitacora.fecha >= desde
        ).count()
        return fallos >= MAX_FALLOS_USUARIO
