"""CURVA DE AVANCE (manual), 4 FOTOS DE LA OBRA y OBSERVACIONES."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from config.database import db
from models import CurvaAvance, FotoObra
from models.reporte import datos_curva

from ._util import borrar_archivo, entero, guardar_imagen, pct, requiere_presupuesto

bp = Blueprint("evidencias", __name__)


@bp.get("/evidencias")
@requiere_presupuesto
def ver(p):
    return render_template("evidencias.html", p=p, curva=datos_curva(p))


@bp.post("/curva/guardar")
@requiere_presupuesto
def guardar_curva(p):
    n = entero(request.form.get("semanas_curva"), p.semanas_curva or 12, 1, 104)
    prog = request.form.getlist("programado")
    real = request.form.getlist("real")
    p.semanas_curva = n
    por_semana = {c.semana: c for c in p.curva}
    for s in range(1, n + 1):
        vp = pct(prog[s - 1]) if s <= len(prog) else None
        vr = pct(real[s - 1]) if s <= len(real) else None
        fila = por_semana.get(s)
        if vp is None and vr is None:
            if fila:
                p.curva.remove(fila)
            continue
        if fila is None:
            fila = CurvaAvance(semana=s)
            p.curva.append(fila)
        fila.programado, fila.real = vp, vr
    # Semanas que quedaron fuera al reducir la cantidad
    for fila in [c for c in p.curva if c.semana > n]:
        p.curva.remove(fila)
    db.session.commit()
    flash("Curva de avance guardada.", "success")
    return redirect(url_for("evidencias.ver", _anchor="curva"))


@bp.post("/fotos/<int:posicion>")
@requiere_presupuesto
def subir_foto(p, posicion):
    if posicion not in FotoObra.POSICIONES:
        flash("Solo hay 4 espacios de foto.", "danger")
        return redirect(url_for("evidencias.ver", _anchor="fotos"))
    try:
        nombre = guardar_imagen(request.files.get("foto"), "fotos")
    except ValueError as e:
        flash(str(e), "danger")
        return redirect(url_for("evidencias.ver", _anchor="fotos"))
    foto = p.foto(posicion)
    anterior = foto.archivo if foto else None
    if foto is None:
        foto = FotoObra(posicion=posicion, archivo=nombre)
        p.fotos.append(foto)
    else:
        foto.archivo = nombre
    db.session.commit()
    borrar_archivo("fotos", anterior)
    flash(f"Foto {posicion} {'reemplazada' if anterior else 'cargada'}.", "success")
    return redirect(url_for("evidencias.ver", _anchor="fotos"))


@bp.post("/fotos/<int:posicion>/eliminar")
@requiere_presupuesto
def eliminar_foto(p, posicion):
    foto = p.foto(posicion)
    if foto:
        archivo = foto.archivo
        p.fotos.remove(foto)
        db.session.commit()
        borrar_archivo("fotos", archivo)
        flash(f"Foto {posicion} eliminada.", "info")
    return redirect(url_for("evidencias.ver", _anchor="fotos"))


@bp.post("/observaciones")
@requiere_presupuesto
def observaciones(p):
    p.observaciones = (request.form.get("observaciones") or "").strip()[:5000]
    db.session.commit()
    flash("Observaciones guardadas.", "success")
    return redirect(url_for("evidencias.ver", _anchor="observaciones"))
