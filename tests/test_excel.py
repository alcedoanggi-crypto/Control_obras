import io
from decimal import ROUND_HALF_UP, Decimal

from openpyxl import Workbook, load_workbook

from models import Presupuesto
from models.excel_presupuesto import leer

def _visible(v):
    return Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# Mismo formato que el presupuesto de ejemplo del usuario (INVERSIONES VAYPER)
PARTIDAS = [
    ("S/C\nDEMOLICION A MANO DE SOBRE PISO DE MEZCLA DE ARENA-CEMENTO CON ESPESOR HASTA 10 cm", "m2", 3442.36, 17.90),
    ("HC.152.10\nDEMOLICION DE MURO DE CONCRETO (AREA DE MUROS DE JARDINEA EXISTENTE E= 16 CM)", "m3", 14.36, 80.93),
    ("ES/C\nEXCAVACION A MANO EN TIERRA BLANDA, EN JARDINERAS, JARDINES O ZONAS SIMILARES", "m3", 20.15, 38.52),
    ("S/C\nDEMOLICION DE ESTRUCTURA DE CONCRETO ARMADO EXISTENTE", "m3", 70.66, 77.86),
    ("S/C\nDEMOLICION DE PAVIMENTO DE CONCRETO CON EQUIPO LIVIANO. AREA DE PLAZA e= 10 CM", "m3", 12.50, 117.37),
    ("S/C\nACARREO A MANO DE MATERIAL Y/O ESCOMBROS CON EL USO DE CARRETILLAS", "m3", 461.91, 27.36),
    ("V28.E10.1150\nTRANSPORTE Y BOTE DE ESCOMBROS HASTA 50 KMS EN CONSTRUCCION DE TORRES.", "m3", 461.91, 58.10),
]


def _excel_vayper(con_totales=True) -> io.BytesIO:
    wb = Workbook()
    ws = wb.active
    ws["B2"] = "INVERSIONES VAYPER C.A."
    ws["B3"] = 'Obra:  REMODELACIÓN Y MODERNIZACIÓN DE LA FACHADA ESTE, OESTE Y SUR DEL TERMINAL INTERNACIONAL'
    ws["B4"] = "Ubicación:  LA GUAIRA"
    ws["B5"] = "Contratante:  INSTITUTO AUTÓNOMO AEROPUERTO INTERNACIONAL DE MAIQUETIA (I.A.A.I.M)"
    ws["C6"] = "PRESUPUESTO"
    for i, t in enumerate(["Part No.", "Descripción", "Unidad", "Cantidad", "Precio Unitario", "Total Bs.F."], start=2):
        ws.cell(7, i, t)
    for r, (desc, und, cant, pu) in enumerate(PARTIDAS, start=8):
        ws.cell(r, 2, r - 7)
        ws.cell(r, 3, desc)
        ws.cell(r, 4, und)
        ws.cell(r, 5, cant)
        ws.cell(r, 6, pu)
        ws.cell(r, 7, cant * pu if con_totales else None)  # Excel guarda el valor sin redondear
    ws["F15"], ws["G15"] = "Subtotal (Bs.):", 110000.12
    ws["F16"], ws["G16"] = "IVA 16% (Bs.):", 17600.02
    ws["F17"], ws["G17"] = "Total Presupuesto (Bs.):", 127600.14
    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)
    return bio


def test_leer_formato_del_usuario():
    datos = leer(_excel_vayper())
    enc = datos["encabezado"]
    assert enc["empresa"] == "INVERSIONES VAYPER C.A."
    assert enc["ubicacion"] == "LA GUAIRA"
    assert enc["cliente"].startswith("INSTITUTO AUTÓNOMO")
    partidas = datos["hojas"][0]["partidas"]
    assert len(partidas) == 7                                 # se detiene en «Subtotal»
    assert partidas[1]["descripcion"].startswith("HC.152.10\nDEMOLICION DE MURO")
    assert partidas[0]["total"] == Decimal("61618.244")
    assert _visible(sum(p["total"] for p in partidas)) == Decimal("110000.12")


def test_total_vacio_se_calcula():
    partidas = leer(_excel_vayper(con_totales=False))["hojas"][0]["partidas"]
    assert partidas[0]["total"] == Decimal("61618.244")     # 3442,36 × 17,90


def test_importar_en_cotizacion_nueva(client, app):
    r = client.post("/presupuestos/importar", content_type="multipart/form-data",
                    data={"archivo": (_excel_vayper(), "PRESUPUESTO prueba.xlsx"), "destino": "nueva", "datos_obra": "1"})
    assert r.status_code == 302
    with app.app_context():
        p = Presupuesto.query.first()
        cot = p.cotizaciones[-1]
        assert cot.numero == 4 and len(cot.partidas) == 7
        assert _visible(sum(pa.total_presupuestado for pa in cot.partidas)) == Decimal("110000.12")
        assert p.ubicacion == "LA GUAIRA"


def test_importar_rellena_primera_cotizacion_vacia(client, app):
    from config.database import db
    with app.app_context():
        p = Presupuesto.query.first()
        for pa in p.cotizaciones[0].partidas:   # deja la Cotización 1 en blanco
            pa.descripcion, pa.unidad, pa.cantidad, pa.total_presupuestado = "", "", 0, 0
            pa.avance, pa.costo_empresa = 0, None
        db.session.commit()
        n = len(p.cotizaciones)
    client.post("/presupuestos/importar", content_type="multipart/form-data",
                data={"archivo": (_excel_vayper(), "a.xlsx"), "destino": "nueva"})
    with app.app_context():
        p = Presupuesto.query.first()
        assert len(p.cotizaciones) == n          # no se creó otra cotización
        cot = p.cotizaciones[0]
        assert cot.numero == 1 and len(cot.partidas) == 7


def test_reemplazar_conserva_avance(client, app):
    client.post("/presupuestos/importar", content_type="multipart/form-data",
                data={"archivo": (_excel_vayper(), "a.xlsx"), "destino": "nueva"})
    with app.app_context():
        cot = Presupuesto.query.first().cotizaciones[-1]
        cid, pid = cot.id, cot.partidas[0].id
    from config.database import db
    from models import Partida
    with app.app_context():
        db.session.get(Partida, pid).avance = Decimal("0.4")
        db.session.commit()
    client.post("/presupuestos/importar", content_type="multipart/form-data",
                data={"archivo": (_excel_vayper(), "a.xlsx"), "destino": str(cid)})
    with app.app_context():
        cot = db.session.get(Presupuesto, 1).cotizaciones[-1]
        assert len(cot.partidas) == 7 and float(cot.partidas[0].avance) == 0.4


def test_exportar_formato_y_reimportar(client, app):
    r = client.get("/presupuestos/exportar?cot=1&moneda=Bs.")
    assert r.status_code == 200 and r.mimetype.endswith("spreadsheetml.sheet")
    wb = load_workbook(io.BytesIO(r.data))
    ws = wb.active
    assert ws["B6"].value == "PRESUPUESTO"
    assert [ws.cell(8, c).value for c in range(2, 8)] == [
        "Part No.", "Descripción", "Unidad", "Cantidad", "Precio Unitario", "Total Bs."]
    assert ws["G9"].value == "=E9*F9"
    assert ws["E15"].value == "Subtotal (Bs.):" and ws["G15"].value == "=SUM(G9:G14)"
    assert ws["G16"].value == "=G15*16%" and ws["G17"].value == "=SUM(G15:G16)"
    # El archivo exportado se puede volver a importar (sirve de plantilla)
    partidas = leer(io.BytesIO(r.data))["hojas"][0]["partidas"]
    assert len(partidas) == 6
    assert _visible(sum(p["total"] for p in partidas)) == Decimal("25052.43")


def test_moneda_del_presupuesto(client, app):
    from config.database import db
    with app.app_context():
        p = Presupuesto.query.first()
        datos = {"numero": p.numero, "fecha_inicio": "2026-11-10", "fecha_corte": "2026-11-19",
                 "duracion_dias": "30", "moneda": "€"}
    client.post("/presupuesto/guardar", data=datos)
    with app.app_context():
        assert db.session.get(Presupuesto, 1).moneda == "€"
    html = client.get("/").get_data(as_text=True)
    assert 'data-moneda="€"' in html and "€ 59.225,25" in html   # TOTAL PRESUPUESTADO del panel
    assert 'P.U. (<span class="mon-sim">€</span>)' in client.get("/presupuestos").get_data(as_text=True)
    # El Excel sale por defecto en la moneda del presupuesto
    ws = load_workbook(io.BytesIO(client.get("/presupuestos/exportar?cot=1").data)).active
    assert ws["G8"].value == "Total €"
    # Moneda inválida: se rechaza
    client.post("/presupuesto/guardar", data={**datos, "moneda": "XYZ"})
    with app.app_context():
        assert db.session.get(Presupuesto, 1).moneda == "€"


def test_archivo_invalido(client):
    r = client.post("/presupuestos/importar", content_type="multipart/form-data",
                    data={"archivo": (io.BytesIO(b"no es excel"), "x.xlsx")}, follow_redirects=True)
    assert "No se pudo leer el archivo" in r.get_data(as_text=True)


def test_lista_moneda_en_presupuestos(client, app):
    """Lista MONEDA de la hoja PRESUPUESTOS: guarda solo el símbolo y rechaza valores raros."""
    from config.database import db
    from models import Presupuesto

    r = client.post("/presupuestos/moneda", data={"moneda": "Bs."})
    assert r.status_code == 200 and r.get_json() == {"ok": True, "moneda": "Bs."}
    assert client.post("/presupuestos/moneda", data={"moneda": "XYZ"}).status_code == 400
    with app.app_context():
        assert db.session.get(Presupuesto, 1).moneda == "Bs."
    html = client.get("/presupuestos").get_data(as_text=True)
    assert 'id="selMoneda"' in html and 'data-k="total"' in html


def _png():
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), "red").save(buf, "PNG")
    buf.seek(0)
    return buf


def test_panel_editar_cambia_logo(client, app):
    """«Editar» del panel: el logo se reemplaza; un archivo que no es imagen se rechaza."""
    from config.database import db
    from models import Presupuesto

    with app.app_context():
        p = Presupuesto.query.first()
        datos = {"numero": p.numero, "fecha_inicio": "2026-11-10", "fecha_corte": "2026-11-19",
                 "duracion_dias": "30", "obra": p.obra, "moneda": p.moneda}
        antes = p.empresa.logo
    import io
    malo = dict(datos, logo=(io.BytesIO(b"no soy imagen"), "logo.png"))
    client.post("/presupuesto/guardar", data=malo, content_type="multipart/form-data")
    with app.app_context():
        assert db.session.get(Presupuesto, p.id).empresa.logo == antes
    bueno = dict(datos, logo=(_png(), "nuevo.png"))
    client.post("/presupuesto/guardar", data=bueno, content_type="multipart/form-data")
    with app.app_context():
        nuevo = db.session.get(Presupuesto, p.id).empresa.logo
        assert nuevo and nuevo != antes
