"""Comandos CLI: `flask init-db` y `flask seed [--reset]`."""
import secrets
import time
import uuid
from datetime import date, timedelta
from decimal import Decimal

import click
from flask import current_app
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from config.database import db
from models import CurvaAvance, Empresa, FotoObra, Partida, Presupuesto, Usuario


def registrar_comandos(app):
    @app.cli.command("init-db")
    def init_db():
        """Espera a PostgreSQL, crea las tablas y (si SEED_DEMO=true) carga la demo."""
        for intento in range(30):
            try:
                db.session.execute(text("SELECT 1"))
                break
            except OperationalError:
                db.session.rollback()
                click.echo(f"Esperando a PostgreSQL... ({intento + 1})")
                time.sleep(2)
        else:
            raise click.ClickException("PostgreSQL no responde.")
        db.create_all()
        if db.engine.dialect.name == "postgresql":
            # Bases creadas antes: el total pasa de 2 a 4 decimales (como Excel)
            db.session.execute(text(
                "ALTER TABLE partidas ALTER COLUMN total_presupuestado TYPE NUMERIC(18,4)"))
            # Costo empresa editable por partida (vacío = 70 % automático)
            db.session.execute(text(
                "ALTER TABLE partidas ADD COLUMN IF NOT EXISTS costo_empresa NUMERIC(18,4)"))
            # Moneda del presupuesto (Bs., $ o €)
            db.session.execute(text(
                "ALTER TABLE presupuestos ADD COLUMN IF NOT EXISTS moneda VARCHAR(5) NOT NULL DEFAULT '$'"))
            # Inventario: estado abierto / cerrado del presupuesto
            db.session.execute(text(
                "ALTER TABLE presupuestos ADD COLUMN IF NOT EXISTS estado VARCHAR(10) NOT NULL DEFAULT 'abierto'"))
            db.session.execute(text(
                "ALTER TABLE presupuestos ADD COLUMN IF NOT EXISTS cerrado_en TIMESTAMP"))
            # Cantidad ejecutada (E): en bases previas se deriva de cantidad × avance
            existe = db.session.execute(text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = 'partidas' AND column_name = 'cantidad_ejecutada'")).first()
            if not existe:
                db.session.execute(text(
                    "ALTER TABLE partidas ADD COLUMN cantidad_ejecutada NUMERIC(14,4) DEFAULT 0"))
                db.session.execute(text(
                    "UPDATE partidas SET cantidad_ejecutada = "
                    "ROUND(COALESCE(cantidad, 0) * COALESCE(avance, 0), 4)"))
            db.session.commit()
        click.echo("Tablas listas.")
        if Usuario.query.count() == 0:
            crear_admin_inicial(app)
        if app.config["SEED_DEMO"] and Empresa.query.count() == 0:
            cargar_demo()
            click.echo("Datos de demostración cargados.")

    @app.cli.command("seed")
    @click.option("--reset", is_flag=True, help="Borra TODOS los datos antes de cargar la demo.")
    def seed(reset):
        """Carga datos de demostración."""
        if reset:
            # Solo datos del negocio: los usuarios y sus claves se conservan
            negocio = [t for t in db.metadata.sorted_tables if t.name != Usuario.__tablename__]
            db.metadata.drop_all(db.engine, tables=negocio)
            db.create_all()
            # Los logos y fotos ya no tienen dueño en la base: se limpian
            for sub in ("logos", "fotos"):
                for f in (current_app.config["UPLOAD_DIR"] / sub).glob("*"):
                    if f.is_file():
                        f.unlink()
        elif Empresa.query.count():
            raise click.ClickException("Ya hay datos. Usa --reset para reemplazarlos.")
        cargar_demo()
        click.echo("Datos de demostración cargados.")

    @app.cli.command("crear-usuario")
    @click.argument("usuario")
    @click.argument("nombre")
    @click.option("--rol", type=click.Choice(["admin", "visor"]), default="visor", show_default=True)
    def crear_usuario(usuario, nombre, rol):
        """Crea un usuario con clave temporal (debe cambiarla al entrar)."""
        u = Usuario(usuario=usuario, nombre=nombre, rol=rol, activo=True, debe_cambiar_clave=True)
        errores = u.validar()
        if errores:
            raise click.ClickException(" ".join(errores))
        clave = secrets.token_urlsafe(9)
        u.set_clave(clave)
        db.session.add(u)
        db.session.commit()
        click.echo(f"Usuario: {u.usuario} ({rol})\nClave temporal: {clave}")

    @app.cli.command("restablecer-clave")
    @click.argument("usuario")
    def restablecer_clave(usuario):
        """Genera una clave temporal nueva y desbloquea al usuario."""
        u = Usuario.query.filter_by(usuario=usuario.strip().lower()).first()
        if not u:
            raise click.ClickException("No existe ese usuario.")
        clave = secrets.token_urlsafe(9)
        u.set_clave(clave)
        u.debe_cambiar_clave = True
        u.activo = True
        u.intentos_fallidos = 0
        u.bloqueado_hasta = None
        db.session.commit()
        click.echo(f"Usuario: {u.usuario}\nClave temporal: {clave}")


def crear_admin_inicial(app):
    """Primer administrador con ADMIN_USUARIO / ADMIN_CLAVE del .env.
    Si ADMIN_CLAVE está vacía se genera una y se muestra en el log."""
    clave = app.config["ADMIN_CLAVE"] or secrets.token_urlsafe(9)
    u = Usuario(
        usuario=app.config["ADMIN_USUARIO"] or "admin",
        nombre=app.config["ADMIN_NOMBRE"] or "Administrador",
        rol="admin", activo=True, debe_cambiar_clave=True,
    )
    u.set_clave(clave)
    db.session.add(u)
    db.session.commit()
    if app.config["ADMIN_CLAVE"]:
        click.echo(f"Administrador «{u.usuario}» creado con la clave de ADMIN_CLAVE.")
    else:
        click.echo(f"Administrador «{u.usuario}» creado. Clave temporal: {clave}")


# ---------------------------------------------------------------------------
# Demo: replica la hoja de ejemplo (COTIZACIÓN 1 = $25.052,43 al 50 %)
# ---------------------------------------------------------------------------

COT_1 = [
    ("Limpieza mecánica avanzada (SSPC-SP3) con esmeril angular y cepillo de alambre "
     "trenzado en estructura general y láminas.", "m²", "345.2", "5225.07", "0.5"),
    ("Hidrolavado industrial a alta presión (mínimo 3000 PSI) con agua limpia y remoción "
     "de hollín, grasas y agentes biológicos.", "m²", "345.2", "5725.06", "0.5"),
    ("Excavación, limpieza profunda y sustitución de placas de apoyo metálicas bases de "
     "escaleras (20 x 20 cm, e = 6 mm).", "und", "2", "2644.18", "0.5"),
    ("Sustitución de perfiles angulares de soporte estructural en rampa/escalera de la "
     "acera del colegio (Ángulos de 100 mm).", "ml", "6", "1583.25", "0.5"),
    ("Sustitución de correas inferiores estructurales impactadas por vehículos en el "
     "tramo central (Ángulos de 100 mm).", "ml", "68", "8934.22", "0.5"),
    ("Fijación por soldadura de arco eléctrico de láminas de piso desprendidas existentes.",
     "und", "3", "940.65", "0.5"),
]
COT_2 = [
    ("Aplicación de fondo anticorrosivo epóxico rico en zinc (2 manos).", "m²", "345.2", "9665.60", "1"),
    ("Aplicación de esmalte poliuretano de acabado, color según especificación.", "m²", "345.2", "8975.20", "1"),
    ("Desmontaje y montaje de láminas de techo tipo acerolit dañadas.", "m²", "120", "7680.00", "0.85"),
    ("Limpieza final y bote de escombros en volteo.", "viaje", "6", "2752.02", "1"),
]
COT_3 = [
    ("Suministro e instalación de canal de aguas de lluvia en lámina galvanizada.", "ml", "80", "3840.00", "0.2"),
    ("Suministro e instalación de bajantes PVC de 4\".", "ml", "36", "1260.00", "0"),
]
CURVA = [(1, "0.05", "0.02"), (2, "0.12", "0.10"), (3, "0.20", "0.11"), (4, "0.30", "0.20"),
         (5, "0.45", "0.35"), (6, "0.60", "0.50"), (7, "0.75", "0.62")]


def _imagen_demo(subcarpeta: str, texto: str, color: tuple, tamano=(1200, 800), logo=False) -> str:
    """Genera una imagen de relleno (para que la demo no salga vacía)."""
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", tamano, color)
    d = ImageDraw.Draw(img)
    try:
        fuente = ImageFont.load_default(size=72 if logo else 64)
        chica = ImageFont.load_default(size=28)
    except TypeError:  # Pillow viejo
        fuente = chica = ImageFont.load_default()
    w, h = tamano
    if logo:
        d.polygon([(60, 170), (160, 70), (260, 170)], fill=(201, 162, 39))
        d.rectangle([95, 170, 225, 260], fill=(201, 162, 39))
        d.text((300, 95), texto, font=fuente, fill=(255, 255, 255))
        d.text((302, 190), "OBRAS Y PRESUPUESTOS", font=chica, fill=(201, 162, 39))
    else:
        for y in range(0, h, 8):  # degradado sencillo
            k = y / h
            d.line([(0, y), (w, y)], fill=tuple(int(c * (1 - 0.45 * k)) for c in color))
        d.text((60, h - 170), texto, font=fuente, fill=(255, 255, 255))
        d.text((62, h - 90), "Imagen DEMO - reemplazala desde Curva y Evidencias",
               font=chica, fill=(235, 235, 235))
    carpeta = current_app.config["UPLOAD_DIR"] / subcarpeta
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = f"{uuid.uuid4().hex}.png"
    img.save(carpeta / nombre)
    return nombre


def cargar_demo():
    hoy = date.today()
    empresa = Empresa(
        nombre="Constructora Demo C.A.", rif="J-00000000-0", contacto="Ing. Residente · 0414-0000000",
        logo=_imagen_demo("logos", "CONSTRUCTORA DEMO", (15, 31, 61), (1100, 320), logo=True),
    )
    db.session.add(empresa)
    db.session.flush()

    p = Presupuesto(
        numero="PRES-040", empresa_id=empresa.id, fecha_presupuesto=hoy - timedelta(days=9),
        obra="Rehabilitación de estructura metálica", cliente="Unidad Educativa Demo",
        ubicacion="Caracas, Distrito Capital", fecha_inicio=hoy - timedelta(days=9),
        fecha_corte=hoy, duracion_dias=30, filas_por_cotizacion=6, semanas_curva=12,
        cotizacion_reporte=1,
        observaciones="SE DEBE ADELANTAR OBRAS DE COLOCACIÓN DE TECHO",
    )
    db.session.add(p)
    for filas in (COT_1, COT_2, COT_3):
        cot = p.nueva_cotizacion(filas=0)
        for i, (desc, und, cant, total, av) in enumerate(filas, start=1):
            cot.partidas.append(Partida(
                orden=i, descripcion=desc, unidad=und, cantidad=Decimal(cant),
                total_presupuestado=Decimal(total), avance=Decimal(av),
            ))
    for semana, prog, real in CURVA:
        p.curva.append(CurvaAvance(semana=semana, programado=Decimal(prog), real=Decimal(real)))
    colores = [(150, 40, 50), (30, 90, 150), (60, 60, 70), (40, 110, 80)]
    for pos, color in enumerate(colores, start=1):
        p.fotos.append(FotoObra(posicion=pos, archivo=_imagen_demo("fotos", f"Foto {pos}", color)))
    db.session.commit()
