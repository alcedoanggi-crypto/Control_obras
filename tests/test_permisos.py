from config.database import db
from models import Presupuesto, Usuario


def test_sin_sesion_redirige_al_login(app):
    c = app.test_client()
    for url in ["/", "/reporte", "/presupuestos", "/usuarios"]:
        r = c.get(url)
        assert r.status_code == 302 and "/login" in r.headers["Location"], url


def test_clave_incorrecta_y_bloqueo(app):
    c = app.test_client()
    for _ in range(5):
        r = c.post("/login", data={"usuario": "jefe", "clave": "mala"})
        assert r.status_code == 200
    r = c.post("/login", data={"usuario": "jefe", "clave": "clave-segura-123"})
    assert r.status_code == 200 and "bloqueado" in r.get_data(as_text=True)


def test_jefe_solo_ve_el_reporte(app, jefe):
    r = jefe.get("/reporte")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "SOLO REPORTE" in html
    assert "Usuarios y permisos" not in html and "Nuevo presupuesto" not in html
    assert 'href="/presupuestos"' not in html
    # Puede ver los gráficos vía API
    with app.app_context():
        pid = Presupuesto.query.first().id
    assert jefe.get(f"/api/reporte/{pid}?cot=2").status_code == 200
    # Cualquier otra pantalla lo devuelve al reporte
    for url in ["/", "/presupuestos", "/evidencias", "/empresas", "/usuarios", "/buscar"]:
        r = jefe.get(url)
        assert r.status_code == 302 and r.headers["Location"].endswith("/reporte"), url


def test_jefe_no_puede_modificar(app, jefe):
    with app.app_context():
        cid = Presupuesto.query.first().cotizaciones[0].id
    for url in ["/presupuesto/guardar", "/cotizacion/nueva", f"/cotizacion/{cid}/guardar",
                "/fotos/1", "/observaciones", "/curva/guardar", "/empresas/nueva",
                "/usuarios/nuevo", "/reporte/cotizacion"]:
        assert jefe.post(url, data={}).status_code == 403, url
    with app.app_context():
        assert len(Presupuesto.query.first().cotizaciones) == 3


def test_admin_crea_usuario_con_clave_temporal(app, client):
    r = client.post("/usuarios/nuevo", data={"usuario": "Gerente", "nombre": "Gerente General",
                                               "rol": "visor", "clave": "temporal-123"})
    assert r.status_code == 302
    c = app.test_client()
    c.post("/login", data={"usuario": "gerente", "clave": "temporal-123"})
    r = c.get("/reporte")
    assert r.status_code == 302 and "/cambiar-clave" in r.headers["Location"]
    c.post("/cambiar-clave", data={"actual": "temporal-123", "nueva": "nueva-clave-456", "confirmar": "nueva-clave-456"})
    assert c.get("/reporte").status_code == 200


def test_no_se_puede_quitar_el_ultimo_admin(app, client):
    with app.app_context():
        aid = Usuario.query.filter_by(usuario="admin").first().id
    r = client.post(f"/usuarios/{aid}/editar", data={"nombre": "Admin", "rol": "visor", "activo": "1"})
    assert r.status_code == 422
    with app.app_context():
        assert db.session.get(Usuario, aid).rol == "admin"
