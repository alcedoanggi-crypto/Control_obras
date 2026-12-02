"""INVENTARIO (cerrar / reabrir presupuestos), HISTORIAL y RESPALDOS (log de copias de seguridad)."""
import re
from datetime import datetime

from flask import Blueprint, current_app, flash, redirect, render_template, request, send_file, url_for

from config.database import db
from models import Presupuesto
from models.reporte import calcular_presupuesto

bp = Blueprint("inventario", __name__)

ESTADOS = ("abierto", "cerrado")


def _filas(estado: str | None):
    q = Presupuesto.query.order_by(Presupuesto.fecha_presupuesto.desc(), Presupuesto.id.desc())
    if estado in ESTADOS:
        q = q.filter(Presupuesto.estado == estado)
    return [(p, calcular_presupuesto(p)) for p in q.all()]


# --- Inventario -------------------------------------------------------------

@bp.get("/inventario")
def lista():
    estado = request.args.get("estado") or ""
    filas = _filas(estado)
    cuenta = {e: Presupuesto.query.filter_by(estado=e).count() for e in ESTADOS}
    return render_template("inventario/lista.html", filas=filas, estado=estado, cuenta=cuenta)


@bp.post("/presupuesto/<int:pid>/cerrar")
def cerrar(pid):
    p = db.get_or_404(Presupuesto, pid)
    p.estado, p.cerrado_en = "cerrado", datetime.utcnow()
    db.session.commit()
    flash(f"Presupuesto {p.numero} CERRADO con sus {len(p.cotizaciones)} cotizaciones: "
          "queda en solo lectura.", "success")
    return redirect(request.referrer or url_for("inventario.lista"))


@bp.post("/presupuesto/<int:pid>/reabrir")
def reabrir(pid):
    p = db.get_or_404(Presupuesto, pid)
    p.estado, p.cerrado_en = "abierto", None
    db.session.commit()
    flash(f"Presupuesto {p.numero} reabierto: se puede editar de nuevo.", "info")
    return redirect(request.referrer or url_for("inventario.lista"))


# --- Historial --------------------------------------------------------------

@bp.get("/historial")
def historial():
    filas = _filas(request.args.get("estado"))
    resumen = {
        "presupuestos": len(filas),
        "abiertos": sum(1 for p, _ in filas if not p.cerrado),
        "cerrados": sum(1 for p, _ in filas if p.cerrado),
        "cotizaciones": sum(len(p.cotizaciones) for p, _ in filas),
        "cot_abiertas": sum(len(p.cotizaciones) for p, _ in filas if not p.cerrado),
        "cot_cerradas": sum(len(p.cotizaciones) for p, _ in filas if p.cerrado),
    }
    return render_template("inventario/historial.html", filas=filas, resumen=resumen,
                           estado=request.args.get("estado") or "")


# --- Respaldos (log) --------------------------------------------------------
# Los genera el servicio «respaldo» de docker-compose (scripts/respaldo.sh):
# cada VIERNES automáticamente y cuando se pide con «Generar respaldo ahora».

NOMBRE_RESPALDO = re.compile(r"^respaldo_[0-9_-]+_(auto|manual)\.tar\.gz$")


def _carpeta():
    carpeta = current_app.config["RESPALDOS_DIR"]
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


@bp.get("/respaldos")
def respaldos():
    carpeta = _carpeta()
    archivos = []
    for f in sorted(carpeta.glob("respaldo_*.tar.gz"), reverse=True):
        if NOMBRE_RESPALDO.match(f.name):
            st = f.stat()
            try:  # respaldo_2026-12-04_0800_auto.tar.gz (hora de Venezuela)
                fecha = datetime.strptime(f.name[9:24], "%Y-%m-%d_%H%M")
            except ValueError:
                fecha = datetime.fromtimestamp(st.st_mtime)
            archivos.append({
                "nombre": f.name,
                "fecha": fecha,
                "mb": st.st_size / 1024 / 1024,
                "tipo": "Automático (viernes)" if f.name.endswith("_auto.tar.gz") else "Manual",
            })
    log = carpeta / "registro.log"
    registro = log.read_text(encoding="utf-8", errors="replace").splitlines()[-100:][::-1] if log.exists() else []
    pendiente = (carpeta / ".solicitud").exists()
    return render_template("inventario/respaldos.html", archivos=archivos, registro=registro,
                           pendiente=pendiente)


@bp.post("/respaldos/generar")
def generar_respaldo():
    (_carpeta() / ".solicitud").write_text(datetime.now().isoformat(), encoding="utf-8")
    flash("Respaldo solicitado: estará listo en 1 a 2 minutos. Recarga esta página para descargarlo.", "info")
    return redirect(url_for("inventario.respaldos"))


@bp.get("/respaldos/descargar/<nombre>")
def descargar_respaldo(nombre):
    if not NOMBRE_RESPALDO.match(nombre):
        flash("Archivo no válido.", "danger")
        return redirect(url_for("inventario.respaldos"))
    ruta = _carpeta() / nombre
    if not ruta.is_file():
        flash("Ese respaldo ya no existe.", "warning")
        return redirect(url_for("inventario.respaldos"))
    return send_file(ruta, as_attachment=True, download_name=nombre, mimetype="application/gzip")
