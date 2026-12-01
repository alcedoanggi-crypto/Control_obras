def registrar_blueprints(app):
    from . import auth, empresas, evidencias, panel, presupuestos, reporte, usuarios

    for modulo in (auth, panel, presupuestos, reporte, evidencias, empresas, usuarios):
        app.register_blueprint(modulo.bp)
