# Control de Obras · Sistema de Presupuestos

Versión web (Flask MVC + PostgreSQL + Docker) de la plantilla de Excel
`Control_Obras_Presupuesto_Profesional_v2`: PANEL_PRESUPUESTO, PRESUPUESTOS y REPORTE,
más curva de avance manual, 4 fotos de obra y observaciones.

## Arranque rápido (Docker)

```bash
cp .env.example .env        # en Windows: copy .env.example .env  (y cambia las claves)
docker compose up --build -d
```

Abre **http://127.0.0.1:8067**. Con `SEED_DEMO=true` la primera vez se carga una obra de
ejemplo (PRES-040) con los mismos números de la hoja.

| Comando | Para qué |
|---|---|
| `docker compose logs -f web` | Ver el log de la app |
| `docker compose exec web flask seed --reset` | Borrar todo y recargar la demo |
| `docker compose exec web python -m pytest -q` | Ejecutar las pruebas |
| `docker compose down` | Detener (los datos se conservan) |
| `docker compose down -v` | Detener **y borrar** base de datos y fotos |

Datos persistentes: volumen `pgdata` (PostgreSQL) y volumen `uploads` (logos y fotos).
Para entrar desde otra PC de la red: `BIND_IP=0.0.0.0` en `.env`. El sistema no tiene
inicio de sesión, así que expónlo solo en una red de confianza.

## Estructura MVC

```
control-obras/
├── app.py                  # create_app(): filtros de formato, blueprints, errores
├── commands.py             # flask init-db / flask seed [--reset]
├── config/                 # settings.py (BD, SECRET_KEY, uploads) · database.py
├── models/                 # MODELO
│   ├── calculos.py         #   fórmulas puras de Excel (fila 12, fila 18, IVA, tiempo)
│   ├── empresa.py          #   Empresa (nombre, RIF, contacto, logo)
│   ├── presupuesto.py      #   Presupuesto (datos de obra, fechas) + Cotizacion
│   ├── partida.py          #   Partida (lo que se escribe: desc., unidad, cant., total, % avance)
│   └── reporte.py          #   CurvaAvance, FotoObra, fila 14 de REPORTE y sus 2 gráficos
├── controllers/            # CONTROLADOR (un blueprint por sección del menú)
│   ├── panel.py            #   Panel, guardar/nuevo/buscar presupuesto, nueva/eliminar cotización
│   ├── presupuestos.py     #   guardar cotización, agregar filas, eliminar partida
│   ├── reporte.py          #   reporte por empresa/cotización + API JSON de los gráficos
│   ├── evidencias.py       #   curva manual, 4 fotos, observaciones
│   └── empresas.py         #   empresas + logo, servir archivos subidos
├── views/                  # VISTA (Jinja2 + Bootstrap 5, menú lateral colapsable)
├── static/js/calculos.js   # mismas fórmulas en el navegador (recalcula al escribir)
├── tests/                  # pytest: fórmulas contra los valores de la hoja + rutas
├── Dockerfile · docker-compose.yml · .env.example
```

## Fórmulas (models/calculos.py ↔ static/js/calculos.js)

Solo se guardan **D Cantidad, F Total Presupuestado y H % Avance** de cada partida.
Lo demás se recalcula siempre, igual que en Excel:

| Columna | Fórmula | Código |
|---|---|---|
| E P.U. | `=F12/D12` | `F / D if D else 0` |
| G Peso % ponderado | `=SI.ERROR(F12/$F$18;0)` | `F / F18 if F18 else 0` |
| I Total ejecutado | `=F12*H12` | `F * H` |
| J % Avance por partida | `=G12*H12` | `G * H` |
| K Pendiente por ejecutar | `=F12-I12` | `F - I` |
| L Costo Empresa | `=F12*0,7` | `F * 0.70` |
| M Costo por ejecutar | `=L12*G12` | `L * G` |
| N Resta por gastar | `=L12-M12` | `L - M` |
| IVA | `=F18*16%` | `F18 * 0.16` |
| Total con IVA | `=SUMA(F18:F19)` | `F18 + IVA` |

La fila TOTAL (18) suma F, G, I, J, K, L, M y N. J18 (Σ peso × avance) es el **% avance
real** de la cotización. Si escribes el P.U., el total pasa a ser P.U. × Cantidad.
Los montos se redondean mitad hacia arriba, como Excel (2.612,535 → 2.612,54).

## Los 2 gráficos del REPORTE

`models/reporte.py::fila_14()` arma la fila 14 de la hoja REPORTE con los totales de la
cotización elegida (o de todas):

| Celda | Valor |
|---|---|
| B14 | Total presupuestado |
| D14 | % avance (J18) |
| F14 | Total ejecutado (I18) |
| G14 | Pendiente por ejecutar (K18) |
| I14 | Costo empresa (L18) |
| K14 | Costo ejecutado (M18) |
| L14 | Costo por ejecutar (N18) |

- **Gráfico 1** `=SERIES(;;(REPORTE!$F$14;REPORTE!$G$14);1)` → torta [F14, G14]
- **Gráfico 2** `=SERIES(;;(REPORTE!$I$14;REPORTE!$K$14);1)` → torta [I14, K14]

Al cambiar «Cotización a mostrar», `static/js/reporte.js` pide `/api/reporte/<id>?cot=N`
y actualiza los KPIs y los dos gráficos sin recargar la página. Al cambiar la empresa se
abre su presupuesto más reciente.
