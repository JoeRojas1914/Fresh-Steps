"""Registrar pago a una venta pendiente o lista, sin entregarla.
Todo pago antes de la entrega se guarda como prepago.

`venta_pendiente` tiene total $150.00 y ningún pago."""
import json

import pytest


def _pagos(db_conn, id_venta):
    db_conn.commit()  # cierra el snapshot anterior para ver lo que la app ya guardó
    cur = db_conn.cursor(dictionary=True)
    cur.execute(
        "SELECT monto, tipo_pago, tipo_pago_venta FROM pago_venta WHERE id_venta = %s ORDER BY id_pago",
        (id_venta,),
    )
    filas = cur.fetchall()
    cur.close()
    return filas


def _abonar(client, id_venta, monto, metodo="efectivo"):
    return client.post("/ventas/abono", json={"id_venta": id_venta, "monto": monto, "metodo_pago": metodo})


def test_abono_en_pendiente_registra_pago(logged_client, db_conn, venta_pendiente):
    id_venta = venta_pendiente["id_venta"]
    res = _abonar(logged_client, id_venta, "50.00", "transferencia")
    assert res.status_code == 200
    assert res.get_json()["ok"] is True

    pagos = _pagos(db_conn, id_venta)
    assert len(pagos) == 1
    assert float(pagos[0]["monto"]) == 50.0
    assert pagos[0]["tipo_pago"] == "transferencia"
    assert pagos[0]["tipo_pago_venta"] == "prepago"


def test_abono_en_lista_no_la_entrega(logged_client, db_conn, venta_pendiente):
    id_venta = venta_pendiente["id_venta"]
    logged_client.post(f"/ventas/marcar-lista/{id_venta}")
    assert _abonar(logged_client, id_venta, "150.00").get_json()["ok"] is True

    cur = db_conn.cursor(dictionary=True)
    cur.execute("SELECT fecha_entrega FROM venta WHERE id_venta = %s", (id_venta,))
    assert cur.fetchone()["fecha_entrega"] is None
    cur.close()

    # Ya liquidada: se entrega sin pago final
    assert logged_client.post(f"/ventas/entregar/{id_venta}").get_json()["ok"] is True


def test_varios_abonos_reducen_el_saldo(logged_client, db_conn, venta_pendiente):
    id_venta = venta_pendiente["id_venta"]
    assert _abonar(logged_client, id_venta, "100").get_json()["ok"] is True
    res = _abonar(logged_client, id_venta, "60")
    assert res.status_code == 400
    assert "saldo pendiente" in res.get_json()["error"]
    assert _abonar(logged_client, id_venta, "50").get_json()["ok"] is True
    assert sum(float(p["monto"]) for p in _pagos(db_conn, id_venta)) == 150.0

    res = _abonar(logged_client, id_venta, "1")
    assert res.status_code == 400
    assert "no tiene saldo" in res.get_json()["error"]


@pytest.mark.parametrize("monto, metodo, error", [
    ("0", "efectivo", "mayor a 0"),
    ("-5", "efectivo", "mayor a 0"),
    ("abc", "efectivo", "no es válido"),
    ("", "efectivo", "incompletos"),
    ("10", "cripto", "Método de pago no válido"),
    ("10", "", "incompletos"),
])
def test_abono_datos_invalidos(logged_client, db_conn, venta_pendiente, monto, metodo, error):
    res = _abonar(logged_client, venta_pendiente["id_venta"], monto, metodo)
    assert res.status_code == 400
    assert error in res.get_json()["error"]
    assert _pagos(db_conn, venta_pendiente["id_venta"]) == []


def test_abono_sin_id_venta_400(logged_client):
    res = logged_client.post("/ventas/abono", json={"monto": "10", "metodo_pago": "efectivo"})
    assert res.status_code == 400


def test_abono_venta_entregada_rechazado(logged_client, db_conn, venta_pendiente):
    id_venta = venta_pendiente["id_venta"]
    logged_client.post(f"/ventas/marcar-lista/{id_venta}")
    logged_client.post("/ventas/pago-final", json={"id_venta": id_venta, "monto": "150.00", "metodo_pago": "efectivo"})
    res = _abonar(logged_client, id_venta, "10")
    assert res.status_code == 400
    assert "entregada" in res.get_json()["error"]


def test_abono_venta_eliminada_rechazado(logged_client, venta_pendiente):
    id_venta = venta_pendiente["id_venta"]
    logged_client.post(f"/ventas/eliminar/{id_venta}")
    res = _abonar(logged_client, id_venta, "10")
    assert res.get_json()["ok"] is False


def test_abono_queda_en_historial_de_la_venta(logged_client, venta_pendiente):
    id_venta = venta_pendiente["id_venta"]
    _abonar(logged_client, id_venta, "40", "tarjeta")
    historial = logged_client.get(f"/ventas/{id_venta}/historial").get_json()
    abono = next(h for h in historial if h["accion"] == "PAGO")
    datos = abono["datos_despues"]
    datos = json.loads(datos) if isinstance(datos, str) else datos
    assert float(datos["monto"]) == 40.0
    assert datos["metodo_pago"] == "tarjeta"
    assert float(datos["saldo"]) == 110.0


def test_caja_puede_registrar_abono(logged_client_caja, venta_pendiente):
    res = _abonar(logged_client_caja, venta_pendiente["id_venta"], "25")
    assert res.status_code == 200
    assert res.get_json()["ok"] is True


def test_boton_registrar_pago_solo_con_saldo(logged_client, venta_pendiente):
    id_venta = venta_pendiente["id_venta"]
    url = f"/ventas/pendientes?partial=1&id_venta={id_venta}"
    assert b"btn-registrar-pago" in logged_client.get(url).data

    _abonar(logged_client, id_venta, "150")
    assert b"btn-registrar-pago" not in logged_client.get(url).data


def test_paginas_incluyen_modal_registrar_pago(logged_client):
    for url in ("/ventas/pendientes", "/ventas/listas"):
        html = logged_client.get(url).data
        assert b'id="modalRegistrarPago"' in html
        assert b"js/pages/registrar_pago.js" in html


def test_historial_muestra_quien_registro_cada_pago(logged_client, venta_pendiente, usuario_admin):
    id_venta = venta_pendiente["id_venta"]
    _abonar(logged_client, id_venta, "20")
    html = logged_client.get(f"/ventas/historial?partial=1&id_venta={id_venta}").data.decode()
    inicio = html.index(f'id="detalles-{id_venta}"')
    fila = html[inicio:html.index("</tr>", inicio)]
    assert f"por {usuario_admin['usuario']}" in fila
    assert 'class="detalles-cols"' in fila


def test_pago_aparece_como_prepago_en_pagos(logged_client, venta_pendiente):
    _abonar(logged_client, venta_pendiente["id_venta"], "30")
    html = logged_client.get("/pagos?partial=1&tipo_pago_venta=prepago").data.decode()
    assert f"#{venta_pendiente['id_venta']}" in html
