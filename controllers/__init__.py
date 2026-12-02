def registrar_blueprints(app):
    from . import auth, empresas, evidencias, inventario, panel, presupuestos, reporte, seguridad, usuarios

    for modulo in (auth, panel, presupuestos, reporte, evidencias, empresas, usuarios, inventario, seguridad):
        app.register_blueprint(modulo.bp)
