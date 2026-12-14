"""Margen de ganancia del resumen: (ingresos - gastos) / ingresos, en %."""
from datetime import date

import pytest

from services.estadisticas_service import _margen, dashboard_api_service

HOY = date.today().isoformat()


@pytest.mark.parametrize("ingresos, gastos, esperado", [
    (1000, 600, 40.0),
    (1000, 0, 100.0),
    (1000, 1500, -50.0),   # pérdida: margen negativo
    (0, 300, None),        # sin ingresos no hay margen
])
def test_margen(ingresos, gastos, esperado):
    assert _margen(ingresos, gastos) == esperado


def test_api_expone_margen_y_comparacion_en_puntos(app):
    data, error = dashboard_api_service({"inicio": HOY, "fin": HOY, "id_negocio": "all", "modo": "dia"})
    assert error is None
    k = data["kpis"]
    assert k["margen"] == _margen(k["ingresos"], k["gastos"])
    assert "margen_pts" in k and "margen" in k["anterior"]
    if k["margen"] is not None and k["anterior"]["margen"] is not None:
        assert k["margen_pts"] == pytest.approx(k["margen"] - k["anterior"]["margen"], abs=0.1)
