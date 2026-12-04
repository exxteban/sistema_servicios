"""Export de las ventas cobradas para el sistema nuevo (gastronomia/services/ventas_exportacion_service.py).

El sistema nuevo (sistema_silvio_cel, gastronomia/historial) lee este formato: si cambia una
clave, cambia también allá."""
import io
import json
import zipfile

from app import create_app, db
from gastronomia.models import GastronomiaPedido
from gastronomia.services.ventas_exportacion_service import datos_ventas, exportar_ventas_zip
from test_gastronomia_caja import _abrir_caja, _crear_pedido_abierto, _crear_pedido_listo, _crear_producto, _csrf, _loguear


def test_exporta_solo_los_pedidos_cobrados_con_su_venta():
    app = create_app('testing')
    client = app.test_client()
    cliente_id, producto_id = _crear_producto(app, 'Resto Export', 'resto_export')
    _loguear(client, app, 'resto_export')
    _abrir_caja(app, 'resto_export')
    csrf = _csrf(client.get('/gastronomia/caja').get_data(as_text=True))
    cobrado = _crear_pedido_listo(client, csrf, producto_id)
    sin_cobrar = _crear_pedido_abierto(client, csrf, producto_id, 'Mesa sin cobrar')
    respuesta = client.post(
        f'/api/gastronomia/caja/pedidos/{cobrado}/cobrar',
        json={'metodo_pago': 'efectivo', 'descuento_monto': 5000},
        headers={'X-CSRFToken': csrf},
    )
    assert respuesta.status_code == 200

    with app.app_context():
        datos = datos_ventas(cliente_id, 'Resto Export')
        assert datos['formato'] == 'gastronomia-ventas' and datos['version'] == 1
        assert [p['id_pedido'] for p in datos['pedidos']] == [cobrado]
        assert db.session.get(GastronomiaPedido, sin_cobrar) is not None
        assert [i['nombre_producto'] for i in datos['items']] == ['Menu ejecutivo']
        pago = datos['pagos'][0]
        assert pago['pedido_id'] == cobrado
        assert pago['total_cobrado'] == '25000.00'
        assert pago['venta_estado'] == 'completada'
        assert pago['usuario'] == 'resto_export'
        assert [(f['id_venta'], f['monto']) for f in datos['pagos_venta']] == [(pago['id_venta'], '25000.00')]

        contenido = exportar_ventas_zip(cliente_id, 'Resto Export')
    with zipfile.ZipFile(io.BytesIO(contenido)) as archivo:
        leido = json.loads(archivo.read('ventas.json'))
    assert leido['negocio'] == 'Resto Export'
    assert len(leido['pedidos']) == 1


def test_la_descarga_es_solo_para_root():
    app = create_app('testing')
    client = app.test_client()
    _crear_producto(app, 'Resto Export 2', 'resto_export2')
    _loguear(client, app, 'resto_export2')
    assert client.get('/gastronomia/menu/exportar-ventas').status_code == 404
