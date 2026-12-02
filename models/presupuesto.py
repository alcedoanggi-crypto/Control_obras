import re
from datetime import date, datetime
from math import ceil

from config.database import db

# Moneda en que se expresa el presupuesto (solo el símbolo; no convierte montos)
MONEDAS = ("Bs.", "$", "€")


class Presupuesto(db.Model):
    """Presupuesto de una obra (PRES-040). Contiene los datos de la obra, sus
    cotizaciones, la curva de avance, las 4 fotos y las observaciones."""

    __tablename__ = "presupuestos"

    id = db.Column(db.Integer, primary_key=True)
    numero = db.Column(db.String(30), nullable=False, unique=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey("empresas.id"), nullable=False, index=True)
    fecha_presupuesto = db.Column(db.Date, default=date.today, index=True)

    # Datos de la obra
    obra = db.Column(db.String(200), default="")
    cliente = db.Column(db.String(150), default="")
    ubicacion = db.Column(db.String(250), default="")
    fecha_inicio = db.Column(db.Date, default=date.today)
    fecha_corte = db.Column(db.Date, default=date.today)
    duracion_dias = db.Column(db.Integer, default=30)
    moneda = db.Column(db.String(5), nullable=False, default="$", server_default="$")

    # Configuración de las hojas
    filas_por_cotizacion = db.Column(db.Integer, default=6)
    semanas_curva = db.Column(db.Integer, default=12)
    cotizacion_reporte = db.Column(db.Integer, default=1)  # «Cotización a mostrar»
    observaciones = db.Column(db.Text, default="")
    creado = db.Column(db.DateTime, default=datetime.utcnow)
    # Inventario: un presupuesto CERRADO queda en solo lectura (él y todas sus cotizaciones)
    estado = db.Column(db.String(10), nullable=False, default="abierto", server_default="abierto")
    cerrado_en = db.Column(db.DateTime)

    empresa =db.relationship("Empresa", back_populates="presupuestos")
    cotizaciones = db.relationship(
        "Cotizacion", back_populates="presupuesto", order_by="Cotizacion.numero",
        cascade="all, delete-orphan",
    )
    curva = db.relationship(
        "CurvaAvance", back_populates="presupuesto", order_by="CurvaAvance.semana",
        cascade="all, delete-orphan",
    )
    fotos = db.relationship(
        "FotoObra", back_populates="presupuesto", order_by="FotoObra.posicion",
        cascade="all, delete-orphan",
    )

    @property
    def cerrado(self) -> bool:
        return self.estado == "cerrado"

    @property
    def semanas(self) -> int:
        return ceil(self.duracion_dias / 7) if self.duracion_dias else 0

    def foto(self, posicion: int):
        return next((f for f in self.fotos if f.posicion == posicion), None)

    @staticmethod
    def siguiente_numero() -> str:
        mayor = 0
        for (numero,) in db.session.query(Presupuesto.numero):
            m = re.search(r"(\d+)$", numero or "")
            if m:
                mayor = max(mayor, int(m.group(1)))
        return f"PRES-{mayor + 1:03d}"

    def nueva_cotizacion(self, filas: int | None = None) -> "Cotizacion":
        siguiente = max((c.numero for c in self.cotizaciones), default=0) + 1
        cot = Cotizacion(numero=siguiente)
        self.cotizaciones.append(cot)
        cot.agregar_filas(self.filas_por_cotizacion if filas is None else filas)
        return cot

    def renumerar_cotizaciones(self):
        for i, cot in enumerate(sorted(self.cotizaciones, key=lambda c: c.numero), start=1):
            cot.numero = i

    def validar(self) -> list[str]:
        errores = []
        self.numero = (self.numero or "").strip().upper()
        if not self.numero:
            errores.append("El N° de presupuesto es obligatorio.")
        elif Presupuesto.query.filter(
            Presupuesto.numero == self.numero, Presupuesto.id != (self.id or 0)
        ).first():
            errores.append(f"Ya existe el presupuesto {self.numero}.")
        if not self.empresa_id:
            errores.append("Selecciona la empresa.")
        self.moneda = self.moneda or "$"
        if self.moneda not in MONEDAS:
            errores.append("Moneda no válida (Bs., $ o €).")
        if self.duracion_dias is None or not (1 <= self.duracion_dias <= 3650):
            errores.append("La duración debe estar entre 1 y 3650 días.")
        if not (0 <= (self.filas_por_cotizacion or 0) <= 500):
            errores.append("Las filas por cotización deben estar entre 0 y 500.")
        if self.fecha_inicio and self.fecha_corte and self.fecha_corte < self.fecha_inicio:
            errores.append("La fecha de corte no puede ser anterior a la fecha de inicio.")
        return errores


class Cotizacion(db.Model):
    """COTIZACIÓN 1, 2, 3… dentro de un presupuesto."""

    __tablename__ = "cotizaciones"

    id = db.Column(db.Integer, primary_key=True)
    presupuesto_id = db.Column(
        db.Integer, db.ForeignKey("presupuestos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    numero = db.Column(db.Integer, nullable=False)

    presupuesto = db.relationship("Presupuesto", back_populates="cotizaciones")
    partidas = db.relationship(
        "Partida", back_populates="cotizacion", order_by="Partida.orden",
        cascade="all, delete-orphan",
    )

    @property
    def titulo(self) -> str:
        return f"COTIZACIÓN {self.numero}"

    def agregar_filas(self, n: int):
        from .partida import Partida

        inicio = max((p.orden for p in self.partidas), default=0)
        for i in range(1, max(int(n or 0), 0) + 1):
            nueva = Partida(orden=inicio + i)
            if hasattr(nueva, "cantidad_ejecutada"):
                nueva.cantidad_ejecutada = 0
            self.partidas.append(nueva)
