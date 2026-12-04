"""Exporta las ventas de gastronomia de un negocio a un .zip para llevarlas al sistema nuevo.

El sistema nuevo (Gastronomia de sistema_silvio_cel) las importa como **historial de solo
consulta**: no entran a su caja, su balance ni su stock. Contenido del .zip:

- `ventas.json`: `{"formato": "gastronomia-ventas", "version": 1, "cliente_id", "negocio",
  "exportado", "pedidos", "items", "modificadores", "pagos", "pagos_venta"}`.
  - `pedidos`, `items`, `modificadores`, `pagos`: las filas tal cual estan en la base (todas sus
    columnas), solo de los pedidos **cobrados** (los que tienen fila en `gastronomia_pedido_pagos`).
  - Cada pago suma `venta_estado`, `venta_comprobante` y `usuario` (de la venta central y del
    usuario que cobro), para que el sistema nuevo pueda saltear las anuladas y mostrar la factura.
  - `pagos_venta`: `{id_venta, metodo, monto}` de cada medio de la venta central (pagos mixtos).

Las anuladas tambien viajan (con `venta_estado = 'anulada'`): decide el sistema nuevo.
"""
import io
import json
import zipfile
from datetime import datetime

from app import db
from app.models import MetodoPago, PagoVenta, Usuario, Venta
from gastronomia.models import (
    GastronomiaPedido,
    GastronomiaPedidoItem,
    GastronomiaPedidoItemModificador,
    GastronomiaPedidoPago,
)
from gastronomia.services.menu_exportacion_service import _valor

FORMATO = 'gastronomia-ventas'
VERSION = 1
_LOTE = 500


def _fila(modelo, objeto):
    return {c.name: _valor(getattr(objeto, c.name)) for c in modelo.__table__.columns}


def _en_lotes(ids):
    ids = sorted(ids)
    for inicio in range(0, len(ids), _LOTE):
        yield ids[inicio:inicio + _LOTE]


def _pagos(cliente_id):
    consulta = (
        db.session.query(GastronomiaPedidoPago, Venta.estado, Venta.numero_factura, Venta.numero_comprobante,
                         Usuario.username)
        .outerjoin(Venta, Venta.id_venta == GastronomiaPedidoPago.id_venta)
        .outerjoin(Usuario, Usuario.id_usuario == GastronomiaPedidoPago.usuario_id)
        .filter(GastronomiaPedidoPago.cliente_id == int(cliente_id))
        .order_by(GastronomiaPedidoPago.id_pago.asc())
    )
    filas = []
    for pago, estado, factura, comprobante, usuario in consulta:
        fila = _fila(GastronomiaPedidoPago, pago)
        fila['venta_estado'] = estado
        fila['venta_comprobante'] = factura or comprobante
        fila['usuario'] = usuario
        filas.append(fila)
    return filas


def _por_pedido(modelo, columna, cliente_id, ids_pedido):
    filas = []
    for lote in _en_lotes(ids_pedido):
        consulta = modelo.query.filter(modelo.cliente_id == int(cliente_id), columna.in_(lote))
        filas.extend(_fila(modelo, o) for o in consulta.order_by(*modelo.__table__.primary_key))
    return filas


def _modificadores(cliente_id, ids_item):
    filas = []
    for lote in _en_lotes(ids_item):
        consulta = GastronomiaPedidoItemModificador.query.filter(
            GastronomiaPedidoItemModificador.cliente_id == int(cliente_id),
            GastronomiaPedidoItemModificador.item_id.in_(lote),
        )
        filas.extend(_fila(GastronomiaPedidoItemModificador, o)
                     for o in consulta.order_by(GastronomiaPedidoItemModificador.id_modificador.asc()))
    return filas


def _pagos_venta(ids_venta):
    filas = []
    for lote in _en_lotes(ids_venta):
        consulta = (
            db.session.query(PagoVenta.id_venta, MetodoPago.nombre, PagoVenta.monto)
            .outerjoin(MetodoPago, MetodoPago.id_metodo_pago == PagoVenta.id_metodo_pago)
            .filter(PagoVenta.id_venta.in_(lote))
            .order_by(PagoVenta.id_pago.asc())
        )
        filas.extend({'id_venta': id_venta, 'metodo': metodo, 'monto': _valor(monto)}
                     for id_venta, metodo, monto in consulta)
    return filas


def datos_ventas(cliente_id, negocio=None):
    """El contenido de `ventas.json`, como dict."""
    pagos = _pagos(cliente_id)
    ids_pedido = {p['pedido_id'] for p in pagos}
    items = _por_pedido(GastronomiaPedidoItem, GastronomiaPedidoItem.pedido_id, cliente_id, ids_pedido)
    return {
        'formato': FORMATO,
        'version': VERSION,
        'exportado': datetime.utcnow().isoformat(timespec='seconds') + 'Z',
        'cliente_id': int(cliente_id),
        'negocio': negocio,
        'pedidos': _por_pedido(GastronomiaPedido, GastronomiaPedido.id_pedido, cliente_id, ids_pedido),
        'items': items,
        'modificadores': _modificadores(cliente_id, {i['id_item'] for i in items}),
        'pagos': pagos,
        'pagos_venta': _pagos_venta({p['id_venta'] for p in pagos if p.get('id_venta')}),
    }


def exportar_ventas_zip(cliente_id, negocio=None):
    """Bytes del .zip con las ventas cobradas del negocio."""
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, 'w', zipfile.ZIP_DEFLATED) as archivo:
        archivo.writestr('ventas.json', json.dumps(datos_ventas(cliente_id, negocio), ensure_ascii=False))
    return salida.getvalue()
