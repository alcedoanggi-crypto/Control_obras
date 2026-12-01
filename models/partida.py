from config.database import db

from .calculos import precio_unitario


class Partida(db.Model):
    """Fila de una cotización. Guarda los datos capturados (descripción, unidad,
    cantidad, cantidad_ejecutada, total_presupuestado y costo_empresa);
    el % avance (=E/D), valuación y costos ejecutados se calculan igual que en Excel."""

    __tablename__ = "partidas"

    id = db.Column(db.Integer, primary_key=True)
    cotizacion_id = db.Column(
        db.Integer, db.ForeignKey("cotizaciones.id", ondelete="CASCADE"), nullable=False, index=True
    )
    orden = db.Column(db.Integer, nullable=False, default=1)       # Part No. (A)
    descripcion = db.Column(db.Text, default="")                    # B
    unidad = db.Column(db.String(20), default="")                   # C
    cantidad = db.Column(db.Numeric(14, 4), default=0)             # D
    cantidad_ejecutada = db.Column(db.Numeric(14, 4), default=0)    # E · CANTIDAD EJECUTADA
    # G · 4 decimales, como Excel
    total_presupuestado = db.Column(db.Numeric(18, 4), default=0)
    avance = db.Column(db.Numeric(9, 6), default=0)                # I · fracción (=E/D)
    # M · vacío = automático (=G*0,7); con valor = costo empresa escrito a mano
    costo_empresa = db.Column(db.Numeric(18, 4), nullable=True)

    cotizacion = db.relationship("Cotizacion", back_populates="partidas")

    @property
    def precio_unitario(self) -> float:
        return precio_unitario(self.total_presupuestado, self.cantidad)

    def como_dict(self) -> dict:
        return {
            "id": self.id,
            "orden": self.orden,
            "descripcion": self.descripcion or "",
            "unidad": self.unidad or "",
            "cantidad": self.cantidad,
            "cantidad_ejecutada": self.cantidad_ejecutada,
            "total": self.total_presupuestado,
            "avance": self.avance,
            "costo_empresa": self.costo_empresa,
        }