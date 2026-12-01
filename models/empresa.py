from datetime import datetime

from config.database import db


class Empresa(db.Model):
    """Empresa / cliente dueño de las obras. Tiene el logo que sale en todas las hojas."""

    __tablename__ = "empresas"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False, unique=True)
    rif = db.Column(db.String(30))
    contacto = db.Column(db.String(150))
    logo = db.Column(db.String(120))  # archivo dentro de uploads/logos
    creado = db.Column(db.DateTime, default=datetime.utcnow)

    presupuestos = db.relationship(
        "Presupuesto", back_populates="empresa", order_by="Presupuesto.id.desc()"
    )

    def validar(self) -> list[str]:
        errores = []
        self.nombre = (self.nombre or "").strip()
        if not self.nombre:
            errores.append("El nombre de la empresa es obligatorio.")
        elif len(self.nombre) > 150:
            errores.append("El nombre no puede pasar de 150 caracteres.")
        else:
            otra = Empresa.query.filter(
                db.func.lower(Empresa.nombre) == self.nombre.lower(), Empresa.id != (self.id or 0)
            ).first()
            if otra:
                errores.append("Ya existe una empresa con ese nombre.")
        return errores

    def __repr__(self):
        return f"<Empresa {self.nombre}>"
