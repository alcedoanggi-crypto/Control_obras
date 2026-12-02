"""EXPORTACIÓN E IMPORTACIÓN DE PRESUPUESTOS A EXCEL (.xlsx)."""
from decimal import Decimal, InvalidOperation
from io import BytesIO
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from models.calculos import FACTOR_COSTO_EMPRESA, IVA

MONEDAS = ("Bs.", "$", "€")


class ErrorImportacion(Exception):
    """Error controlado al leer o validar un archivo Excel de presupuesto."""


def _a_decimal(valor, por_defecto=Decimal("0")) -> Decimal:
    if valor is None or valor == "":
        return por_defecto
    if isinstance(valor, (int, float, Decimal)):
        return Decimal(str(valor))
    texto = str(valor).strip().replace("%", "").replace("$", "").replace("€", "").replace("Bs.", "").strip()
    if not texto:
        return por_defecto
    # Soporta formato latino (1.234,56) y estándar (1234.56)
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        return Decimal(texto)
    except InvalidOperation:
        return por_defecto


def _norm(texto) -> str:
    return " ".join(str(texto or "").strip().lower().split())


# Filas de resumen que no son partidas (se saltan al importar)
_RESUMEN = ("total", "sub total", "subtotal", "iva", "monto total")


def _columna(h: str) -> str | None:
    """Reconoce el encabezado de una columna del Excel (acepta varios nombres)."""
    if not h:
        return None
    if "descripci" in h:
        return "descripcion"
    if h.startswith(("codigo", "código", "cod.", "cód.")):
        return "codigo"
    if "costo" in h:
        return None if "ejecut" in h else "costo"   # Costo / Costo empresa
    if "ejecutad" in h and h.startswith("cant"):
        return "cantidad_ejecutada"
    if "avance" in h:
        return "avance"
    if h.startswith(("unidad", "und", "unid")) or h == "u":
        return "unidad"
    if h.startswith("cant"):
        return "cantidad"
    if "unitario" in h or h.startswith(("p.u", "p/u", "pu ", "precio")) or h == "pu":
        return "pu"
    if h.startswith(("total", "sub total", "subtotal", "monto", "importe")):
        return "total"
    return None


def leer(archivo_bytes: BytesIO) -> dict:
    """Lee un libro Excel y devuelve encabezado y hojas con sus partidas."""
    try:
        wb = openpyxl.load_workbook(archivo_bytes, data_only=True)
    except Exception as exc:
        raise ErrorImportacion(f"No se pudo leer el archivo Excel: {exc}") from exc

    encabezado = {"obra": "", "ubicacion": "", "cliente": ""}
    hojas_resultado = []

    # Intenta extraer datos de obra si existen etiquetas Obra / Ubicación / Cliente
    for ws in wb.worksheets:
        for r in range(1, min(ws.max_row + 1, 15)):
            for c in range(1, min(ws.max_column + 1, 10)):
                etiqueta = _norm(ws.cell(r, c).value).rstrip(":")
                vecino = ws.cell(r, c + 1).value
                if etiqueta == "obra" and vecino and not encabezado["obra"]:
                    encabezado["obra"] = str(vecino).strip()
                elif etiqueta in ("ubicacion", "ubicación") and vecino and not encabezado["ubicacion"]:
                    encabezado["ubicacion"] = str(vecino).strip()
                elif etiqueta == "cliente" and vecino and not encabezado["cliente"]:
                    encabezado["cliente"] = str(vecino).strip()

    for ws in wb.worksheets:
        # Busca la fila de cabecera: la que tenga Descripción y Cantidad
        fila_hdr = None
        cols = {}
        for r in range(1, min(ws.max_row, 60) + 1):
            encontradas = {}
            for c in range(1, ws.max_column + 1):
                clave = _columna(_norm(ws.cell(r, c).value))
                if clave:
                    encontradas.setdefault(clave, c)  # la primera columna que coincida
            if "descripcion" in encontradas and "cantidad" in encontradas:
                fila_hdr, cols = r, encontradas
                break

        if not fila_hdr:
            continue

        def valor(r, clave):
            return ws.cell(r, cols[clave]).value if clave in cols else None

        # Se leen TODAS las filas hasta el final de la hoja (sin límite de filas):
        # se saltan Subtotal / IVA / Total, títulos de sección y encabezados repetidos.
        partidas = []
        for r in range(fila_hdr + 1, ws.max_row + 1):
            textos = [_norm(ws.cell(r, c).value) for c in range(1, ws.max_column + 1)]
            if any(t.startswith(_RESUMEN) for t in textos if t):
                continue
            if any(_columna(t) == "descripcion" for t in textos):
                continue
            desc_raw = valor(r, "descripcion")
            desc = str(desc_raw).strip() if desc_raw is not None else ""
            codigo_raw = valor(r, "codigo")
            codigo = str(codigo_raw).strip() if codigo_raw is not None else ""
            unidad_raw = valor(r, "unidad")
            unidad = str(unidad_raw).strip() if unidad_raw is not None else ""
            cantidad = max(_a_decimal(valor(r, "cantidad")), Decimal("0"))
            cant_ejec = max(_a_decimal(valor(r, "cantidad_ejecutada")), Decimal("0"))
            pu = max(_a_decimal(valor(r, "pu")), Decimal("0"))
            total = max(_a_decimal(valor(r, "total")), Decimal("0"))
            if total == 0 and pu and cantidad:
                total = cantidad * pu  # Total = Cantidad × P.U.
            avance_raw = _a_decimal(valor(r, "avance"))
            # Si viene en porcentaje entero (ej. 50 en vez de 0.50) lo normaliza a fracción
            avance = avance_raw / Decimal("100") if avance_raw > Decimal("1") else avance_raw
            # Columna "Costo" (opcional) -> COSTO EMPRESA; vacía = automático (70 % del Total)
            costo_raw = valor(r, "costo")
            costo = None
            if costo_raw not in (None, ""):
                costo = max(_a_decimal(costo_raw), Decimal("0"))
                # Un Excel exportado por el sistema trae el 70 % automático: se deja automático
                if abs(costo - total * Decimal(str(FACTOR_COSTO_EMPRESA))) < Decimal("0.01"):
                    costo = None

            # Filas sin unidad, cantidad ni montos (vacías o títulos de sección): se saltan
            if not unidad and cantidad == 0 and cant_ejec == 0 and total == 0 and costo is None:
                continue
            if codigo and desc:
                desc = f"{codigo}\n{desc}"
            else:
                desc = desc or codigo

            partidas.append({
                "descripcion": desc,
                "unidad": unidad,
                "cantidad": cantidad,
                "cantidad_ejecutada": cant_ejec,
                "total": total,
                "avance": avance,
                "costo": costo,
            })

        if partidas:
            hojas_resultado.append({"nombre": ws.title, "partidas": partidas})

    if not hojas_resultado:
        raise ErrorImportacion("No se encontraron hojas con partidas válidas en el archivo.")

    return {"encabezado": encabezado, "hojas": hojas_resultado}


def exportar(presupuesto, cotizaciones, moneda: str = "$", logo_path=None) -> BytesIO:
    """Genera un archivo .xlsx con columnas y fórmulas de las capturas de referencia."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    simbolo = moneda if moneda in MONEDAS else (presupuesto.moneda or "$")
    fmt_moneda = f'"{simbolo}"#,##0.00' if simbolo != "$" else "$#,##0.00"
    fmt_pu = "#,##0.00000"
    fmt_pct_2 = "0.00%"
    fmt_pct_1 = "0.0%"
    fmt_pct_0 = "0%"

    font_titulo_sec = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    font_hdr = Font(name="Segoe UI", size=9, bold=True, color="FFFFFF")
    font_data = Font(name="Segoe UI", size=9, bold=False, color="111827")
    font_total = Font(name="Segoe UI", size=9, bold=True, color="FFFFFF")
    font_meta_lbl = Font(name="Segoe UI", size=9, bold=True, color="111827")
    font_meta_val = Font(name="Segoe UI", size=9, bold=False, color="111827")

    fill_navy = PatternFill("solid", fgColor="0F243E")
    fill_hdr = PatternFill("solid", fgColor="1F3864")
    fill_presup = PatternFill("solid", fgColor="FFF8E7")
    fill_avance = PatternFill("solid", fgColor="FDECC8")
    fill_blanco = PatternFill("solid", fgColor="FFFFFF")
    fill_total = PatternFill("solid", fgColor="162C4E")

    thin = Side(style="thin", color="CBD5E1")
    borde_celda = Border(left=thin, right=thin, top=thin, bottom=thin)

    encabezados = {
        1: "Part No.",
        2: "Descripción",
        3: "Unidad",
        4: "Cantidad",
        5: "CANTIDAD EJECUTADA",
        6: f"P.U. ({simbolo})",
        7: f"Total Presupuestado ({simbolo})",
        8: "Peso % ponderado",
        9: "% Avance",
        10: "Total ejecutado",
        11: "%Avance por partida",
        12: "Pendiente por ejecutar",
        13: "COSTO EMPRESA",
        14: "Costo ejecutado",
        15: "Costo por ejecutado",
    }

    anchos = {
        1: 9,
        2: 38,
        3: 10,
        4: 12,
        5: 16,
        6: 14,
        7: 18,
        8: 14,
        9: 12,
        10: 16,
        11: 16,
        12: 18,
        13: 16,
        14: 16,
        15: 16,
    }

    for cot in cotizaciones:
        ws = wb.create_sheet(title=f"Cotizacion {cot.numero}"[:31])
        ws.views.sheetView[0].showGridLines = True
        _poner_logo(ws, logo_path)

        # Bloque de metadatos de obra (filas 5 a 7)
        ws["B5"] = "Obra:"
        ws["C5"] = presupuesto.obra or ""
        ws["B6"] = "Ubicación:"
        ws["C6"] = presupuesto.ubicacion or ""
        ws["B7"] = "CLIENTE:"
        ws["C7"] = presupuesto.cliente or ""
        for r in (5, 6, 7):
            ws.cell(r, 2).font = font_meta_lbl
            ws.cell(r, 3).font = font_meta_val

        ws["N4"] = "FECHA:"
        ws["O4"] = (
            presupuesto.fecha_corte.strftime("%d/%m/%Y")
            if getattr(presupuesto, "fecha_corte", None)
            else ""
        )
        ws["N4"].font = font_meta_lbl
        ws["O4"].font = font_meta_lbl

        # Título de cotización (fila 9)
        ws.cell(9, 1, cot.titulo).font = Font(name="Segoe UI", size=10, bold=True, color="0F243E")

        # Grupos superiores (fila 10): PRESUPUESTO (A-H), VALUACION (I-L), COSTO EMPRESA (M-O)
        ws.merge_cells("A10:H10")
        ws["A10"] = "PRESUPUESTO"
        ws.merge_cells("I10:L10")
        ws["I10"] = "VALUACION"
        ws.merge_cells("M10:O10")
        ws["M10"] = "COSTO EMPRESA"
        for col_idx in range(1, 16):
            cel = ws.cell(10, col_idx)
            cel.fill = fill_navy
            cel.font = font_titulo_sec
            cel.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[10].height = 22

        # Cabeceras de columnas (fila 11)
        ws.row_dimensions[11].height = 28
        for col_idx, texto in encabezados.items():
            cel = ws.cell(11, col_idx, texto)
            cel.fill = fill_hdr
            cel.font = font_hdr
            cel.border = borde_celda
            cel.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        partidas = list(cot.partidas)
        fila_inicio = 12
        fila_fin = fila_inicio + max(len(partidas), 1) - 1
        fila_total = fila_fin + 1
        fila_iva = fila_fin + 2

        for idx, pa in enumerate(partidas):
            r = fila_inicio + idx
            ws.row_dimensions[r].height = 36

            cant = Decimal(str(pa.cantidad or 0))
            cant_ejec = Decimal(str(getattr(pa, "cantidad_ejecutada", 0) or 0))
            total_presup = Decimal(str(pa.total_presupuestado or 0))
            costo_emp = (
                Decimal(str(pa.costo_empresa))
                if getattr(pa, "costo_empresa", None) is not None
                else (total_presup * Decimal("0.7")).quantize(Decimal("0.0001"))
            )

            # Columnas base
            ws.cell(r, 1, pa.orden or (idx + 1)).alignment = Alignment(horizontal="center", vertical="center")
            ws.cell(r, 2, pa.descripcion or "").alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            ws.cell(r, 3, pa.unidad or "").alignment = Alignment(horizontal="center", vertical="center")
            ws.cell(r, 4, float(cant)).number_format = "#,##0.##"
            ws.cell(r, 5, float(cant_ejec) if cant_ejec else None).number_format = "#,##0.##"

            # F: P.U. ($): si Cantidad > 0, =G{r}/D{r}
            ws.cell(r, 6, f"=IF(D{r}>0,G{r}/D{r},0)").number_format = fmt_pu
            # G: Total Presupuestado ($)
            ws.cell(r, 7, float(total_presup)).number_format = fmt_moneda
            # H: Peso % ponderado: =G{r}/$G${fila_total}
            ws.cell(r, 8, f"=IF($G${fila_total}>0,G{r}/$G${fila_total},0)").number_format = fmt_pct_2

            # I: % Avance -> =E{r}/D{r} (como en imagen 1)
            ws.cell(r, 9, f"=IF(D{r}>0,E{r}/D{r},0)").number_format = fmt_pct_0
            # J: Total ejecutado -> =G{r}*I{r}
            ws.cell(r, 10, f"=G{r}*I{r}").number_format = fmt_moneda
            # K: %Avance por partida -> =IF($G${fila_total}>0,J{r}/$G${fila_total},0)
            ws.cell(r, 11, f"=IF($G${fila_total}>0,J{r}/$G${fila_total},0)").number_format = fmt_pct_1
            # L: Pendiente por ejecutar -> =G{r}-J{r}
            ws.cell(r, 12, f"=G{r}-J{r}").number_format = fmt_moneda

            # M: COSTO EMPRESA
            ws.cell(r, 13, float(costo_emp)).number_format = fmt_moneda
            # N: Costo ejecutado -> =M{r}*I{r} (como en imagen 2)
            ws.cell(r, 14, f"=M{r}*I{r}").number_format = fmt_moneda
            # O: Costo por ejecutado -> =M{r}-N{r} (como en imagen 3)
            ws.cell(r, 15, f"=M{r}-N{r}").number_format = fmt_moneda

            for c in range(1, 16):
                cel = ws.cell(r, c)
                cel.border = borde_celda
                if c != 2 and c != 1 and c != 3:
                    cel.alignment = Alignment(horizontal="right", vertical="center")
                if not cel.font or cel.font.name != "Segoe UI":
                    cel.font = font_data
                if c <= 8:
                    cel.fill = fill_presup
                elif c == 9:
                    cel.fill = fill_avance
                else:
                    cel.fill = fill_blanco

        # Fila TOTAL
        ws.row_dimensions[fila_total].height = 22
        ws.cell(fila_total, 6, "TOTAL")
        ws.cell(fila_total, 7, f"=SUM(G{fila_inicio}:G{fila_fin})").number_format = fmt_moneda
        ws.cell(fila_total, 8, f"=SUM(H{fila_inicio}:H{fila_fin})").number_format = fmt_pct_2
        ws.cell(fila_total, 10, f"=SUM(J{fila_inicio}:J{fila_fin})").number_format = fmt_moneda
        ws.cell(fila_total, 11, f"=SUM(K{fila_inicio}:K{fila_fin})").number_format = fmt_pct_1
        ws.cell(fila_total, 12, f"=SUM(L{fila_inicio}:L{fila_fin})").number_format = fmt_moneda
        ws.cell(fila_total, 13, f"=SUM(M{fila_inicio}:M{fila_fin})").number_format = fmt_moneda
        ws.cell(fila_total, 14, f"=SUM(N{fila_inicio}:N{fila_fin})").number_format = fmt_moneda
        ws.cell(fila_total, 15, f"=SUM(O{fila_inicio}:O{fila_fin})").number_format = fmt_moneda

        for c in range(6, 16):
            cel = ws.cell(fila_total, c)
            cel.fill = fill_total
            cel.font = font_total
            cel.border = borde_celda
            if c > 6:
                cel.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cel.alignment = Alignment(horizontal="center", vertical="center")

        # Fila IVA
        ws.row_dimensions[fila_iva].height = 20
        ws.cell(fila_iva, 6, "IVA")
        ws.cell(fila_iva, 7, f"=G{fila_total}*{IVA}").number_format = fmt_moneda
        for c in (6, 7):
            cel = ws.cell(fila_iva, c)
            cel.fill = fill_total
            cel.font = font_total
            cel.border = borde_celda
            cel.alignment = Alignment(horizontal="center" if c == 6 else "right", vertical="center")

        for col_idx, ancho in anchos.items():
            ws.column_dimensions[get_column_letter(col_idx)].width = ancho

    salida = BytesIO()
    wb.save(salida)
    salida.seek(0)
    return salida

def _poner_logo(ws, logo_path):
    """Logo de la empresa en la esquina superior izquierda (filas 1 a 4)."""
    if not logo_path:
        return
    try:
        from PIL import Image as PILImage
        from openpyxl.drawing.image import Image as XLImage

        with PILImage.open(logo_path) as img:
            img = img.convert("RGBA")
            alto = 80  # px ≈ filas 1-4
            ancho = max(1, round(img.width * alto / img.height))
            if ancho > 320:  # logos muy anchos: se limita el ancho
                ancho, alto = 320, max(1, round(img.height * 320 / img.width))
            buf = BytesIO()
            img.save(buf, format="PNG")  # Excel no admite WEBP: se pasa a PNG
        buf.seek(0)
        xl = XLImage(buf)
        xl.width, xl.height = ancho, alto
        ws.add_image(xl, "A1")
    except Exception:
        pass  # si el logo no se puede leer, se exporta igual sin él
