"""Verifica las fórmulas contra la hoja de ejemplo (COTIZACIÓN 1)."""
from datetime import date

import pytest

from app import redondear
from models.calculos import calcular_cotizacion, calcular_partida, consolidar, control_tiempo


def round(v, d):  # noqa: A001 - mismo redondeo que se muestra en pantalla (como Excel)
    return float(redondear(v, d))

COT_1 = [
    ("345.2", "5225.07"), ("345.2", "5725.06"), ("2", "2644.18"),
    ("6", "1583.25"), ("68", "8934.22"), ("3", "940.65"),
]


def _cot():
    return calcular_cotizacion({"cantidad": c, "total": t, "avance": 0.5} for c, t in COT_1)


def test_fila_12_igual_a_excel():
    f = _cot()["filas"][0]
    assert f["pu"] == pytest.approx(15.13635574, abs=1e-8)       # =F12/D12
    assert round(f["peso"], 4) == 0.2086                          # =SI.ERROR(F12/$F$18;0)
    assert round(f["ejecutado"], 2) == 2612.54                    # =F12*H12
    assert round(f["avance_partida"], 3) == 0.104                 # =G12*H12
    assert round(f["pendiente"], 2) == 2612.54                    # =F12-I12
    assert round(f["costo_empresa"], 2) == 3657.55                # =F12*0,7
    assert round(f["costo_por_ejecutar"], 2) == 762.84            # =L12*G12
    assert round(f["resta_por_gastar"], 2) == 2894.71             # =L12-M12


def test_fila_18_totales_e_iva():
    c = _cot()
    t = c["totales"]
    assert round(t["total"], 2) == 25052.43
    assert t["peso"] == pytest.approx(1.0)
    assert round(t["ejecutado"], 2) == 12526.22
    assert t["avance_partida"] == pytest.approx(0.5)
    assert round(t["pendiente"], 2) == 12526.22
    assert round(t["costo_empresa"], 2) == 17536.70
    assert round(t["costo_por_ejecutar"], 2) == 4199.07
    assert round(t["resta_por_gastar"], 2) == 13337.64
    assert round(c["iva"], 2) == 4008.39                          # =F18*16%
    assert round(c["total_con_iva"], 2) == 29060.82               # =SUMA(F18:F19)


def test_division_entre_cero():
    assert calcular_partida(0, 100, 0.5, 0)["pu"] == 0
    assert calcular_partida(0, 100, 0.5, 0)["peso"] == 0
    vacia = calcular_cotizacion([{"cantidad": 0, "total": 0, "avance": 0}])
    assert vacia["totales"]["peso"] == 0 and not vacia["tiene_datos"]


def test_consolidado():
    c = consolidar([_cot(), calcular_cotizacion([])])
    assert c["cantidad"] == 2 and c["con_datos"] == 1
    assert c["avance_real"] == pytest.approx(0.5)


def test_control_tiempo():
    t = control_tiempo(date(2026, 11, 10), date(2026, 11, 19), 30, 0.5)
    assert (t["dias_transcurridos"], t["dias_restantes"], t["semanas"]) == (9, 21, 5)
    assert t["pct_tiempo"] == pytest.approx(0.3) and t["estado"] == "A TIEMPO"
    assert control_tiempo(date(2026, 11, 10), date(2026, 11, 19), 30, 0.1)["estado"] == "ATRASADO"
    assert control_tiempo(date(2026, 11, 10), date(2026, 12, 30), 30, 0.8)["estado"] == "VENCIDA"
