import io

from PIL import Image

from models import Partida, Presupuesto


def _pid(app):
    with app.app_context():
        return Presupuesto.query.first().id


def test_paginas_responden(client):
    for url in ["/", "/presupuestos", "/reporte", "/evidencias", "/empresas", "/empresas/nueva", "/buscar"]:
        r = client.get(url)
        assert r.status_code == 200, url


def test_api_reporte_graficos(client, app):
    pid = _pid(app)
    r = client.get(f"/api/reporte/{pid}?cot=1").get_json()
    assert r["graficos"]["grafico_1"]["data"] == [12526.22, 12526.22]   # F14, G14
    assert r["graficos"]["grafico_2"]["data"] == [17536.7, 4199.07]     # I14, K14
    assert r["tiempo"]["estado"] == "A TIEMPO"
    todas = client.get(f"/api/reporte/{pid}?cot=0").get_json()
    assert todas["titulo"] == "TODAS LAS COTIZACIONES"


def test_guardar_cotizacion_recalcula(client, app):
    with app.app_context():
        cot = Presupuesto.query.first().cotizaciones[0]
        ids = [str(p.id) for p in cot.partidas]
        cid = cot.id
    datos = {"id": ids, "descripcion": ["x"] * 6, "unidad": ["m²"] * 6,
             "cantidad": ["1"] * 6, "total": ["100"] * 6, "avance": ["100"] * 6}
    r = client.post(f"/cotizacion/{cid}/guardar", data=datos)
    assert r.status_code == 302
    with app.app_context():
        assert all(float(p.avance) == 1.0 for p in Partida.query.filter_by(cotizacion_id=cid))


def test_nueva_y_eliminar_cotizacion_renumera(client, app):
    client.post("/cotizacion/nueva")
    with app.app_context():
        p = Presupuesto.query.first()
        assert len(p.cotizaciones) == 4 and len(p.cotizaciones[-1].partidas) == 6
        primera = p.cotizaciones[0].id
    client.post("/cotizacion/eliminar", data={"cotizacion_id": primera})
    with app.app_context():
        p = Presupuesto.query.first()
        assert [c.numero for c in p.cotizaciones] == [1, 2, 3]


def test_subir_foto_y_rechazar_no_imagen(client, app):
    buf = io.BytesIO()
    Image.new("RGB", (20, 20), "red").save(buf, "PNG")
    buf.seek(0)
    r = client.post("/fotos/2", data={"foto": (buf, "obra.png")}, content_type="multipart/form-data")
    assert r.status_code == 302
    with app.app_context():
        demo_3 = Presupuesto.query.first().foto(3).archivo
    falso = io.BytesIO(b"<script>alert(1)</script>")
    client.post("/fotos/3", data={"foto": (falso, "x.png")}, content_type="multipart/form-data")
    with app.app_context():
        p = Presupuesto.query.first()
        assert p.foto(3).archivo == demo_3  # se rechazó el archivo falso
        assert client.get(f"/uploads/fotos/{p.foto(2).archivo}").status_code == 200


def test_curva_manual(client, app):
    client.post("/curva/guardar", data={"semanas_curva": "3", "programado": ["10", "", "30"], "real": ["5", "", ""]})
    with app.app_context():
        p = Presupuesto.query.first()
        filas = [(c.semana, float(c.programado), c.real and float(c.real)) for c in p.curva]
        assert filas == [(1, 0.1, 0.05), (3, 0.3, None)]


def test_cambiar_empresa_en_panel_carga_sus_datos(client, app):
    from config.database import db
    from models import Empresa

    with app.app_context():
        otra = Empresa(nombre="Segunda Empresa")
        db.session.add(otra)
        db.session.commit()
        eid = otra.id
    # Sin presupuestos: avisa y no cambia nada
    r = client.get(f"/empresa/{eid}/abrir", follow_redirects=True)
    assert "todavía no tiene presupuestos" in r.get_data(as_text=True)
    # Se le crea uno y al elegirla el panel muestra sus datos
    client.post("/presupuesto/nuevo", data={"empresa_id": eid, "obra": "Obra de la segunda"})
    client.get("/presupuesto/1/abrir")  # volver a la demo
    r = client.get(f"/empresa/{eid}/abrir", follow_redirects=True)
    html = r.get_data(as_text=True)
    assert "Obra de la segunda" in html and "PRES-041" in html


def test_costo_empresa_editable(client, app):
    with app.app_context():
        cot = Presupuesto.query.first().cotizaciones[0]
        ids = [str(p.id) for p in cot.partidas]
        cid = cot.id
    base = {"id": ids, "descripcion": ["x"] * 6, "unidad": ["m²"] * 6,
            "cantidad": ["1"] * 6, "total": ["100"] * 6, "avance": ["50"] * 6}
    # Partida 1 con costo real 50; el resto vacío = 70 % automático
    client.post(f"/cotizacion/{cid}/guardar", data={**base, "costo": ["50", "", "", "", "", ""]})
    with app.app_context():
        from models.reporte import calcular_presupuesto
        calc = calcular_presupuesto(Presupuesto.query.first())["cotizaciones"][0]
        f1, f2 = calc["filas"][0], calc["filas"][1]
        assert f1["costo_empresa"] == 50 and f1["costo_manual"]
        assert round(f1["costo_por_ejecutar"], 4) == round(50 / 6, 4)    # =L12*G12
        assert f2["costo_empresa"] == 70 and not f2["costo_manual"]       # =F13*0,7
        assert round(calc["totales"]["costo_empresa"], 2) == 400.0
    html = client.get("/presupuestos").get_data(as_text=True)
    assert "Costo por<br>ejecutado" in html and "Resta por<br>gastar" not in html
    # Vaciarlo vuelve al automático
    client.post(f"/cotizacion/{cid}/guardar", data={**base, "costo": [""] * 6})
    with app.app_context():
        assert all(p.costo_empresa is None for p in Presupuesto.query.first().cotizaciones[0].partidas)


def test_empresa_nueva_con_logo(client, app):
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), "navy").save(buf, "JPEG")
    buf.seek(0)
    r = client.post("/empresas/nueva", data={"nombre": "Otra Empresa", "logo": (buf, "logo.jpg")},
                    content_type="multipart/form-data")
    assert r.status_code == 302
    r = client.post("/empresas/nueva", data={"nombre": "otra empresa"})
    assert r.status_code == 422  # nombre duplicado
