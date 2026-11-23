"""API de configuracion del inventario gastronomico."""
from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from gastronomia.services.access import cliente_id_actual_gastronomia
from gastronomia.services.costos_service import (
    aplicar_costo_extra_categoria,
    costo_plato,
    guardar_costo_extra,
    guardar_costo_manual,
    guardar_precio_compra_insumo,
    insumos_en_recetas,
    resumen_costos_platos,
)
from gastronomia.services.permisos import PERMISO_MENU, PERMISO_POS, requiere_permiso_gastronomia
from gastronomia.services.stock_preview_service import previsualizar_stock_carrito
from gastronomia.services.stock_service import (
    ajustar_stock,
    configurar_insumo,
    eliminar_presentacion,
    guardar_presentacion,
    guardar_receta,
    listar_insumos,
    listar_resumen_recetas,
    obtener_receta,
    registrar_entrada,
    serializar_insumo,
)


gastronomia_stock_api_bp = Blueprint('gastronomia_stock_api', __name__)


def _cliente_o_error():
    cliente_id = cliente_id_actual_gastronomia()
    if not cliente_id:
        return None, (jsonify({'error': 'gastronomia_no_activa'}), 403)
    return cliente_id, None


def _payload():
    return request.get_json(silent=True) or {}


@gastronomia_stock_api_bp.route('/stock/previsualizar-pedido', methods=['POST'])
@login_required
@requiere_permiso_gastronomia(PERMISO_POS)
def previsualizar_pedido():
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    data = _payload()
    items = data.get('items') or []
    if not isinstance(items, list):
        return jsonify({'error': 'validation_error', 'mensaje': 'Los items deben ser una lista.'}), 400
    return jsonify({'ok': True, 'alertas': previsualizar_stock_carrito(cliente_id, items)})


@gastronomia_stock_api_bp.route('/stock/insumos', methods=['GET'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def insumos():
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    return jsonify({
        'ok': True,
        'insumos': [serializar_insumo(item) for item in listar_insumos(cliente_id)],
    })


@gastronomia_stock_api_bp.route('/stock/insumos/<int:insumo_id>', methods=['PUT'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def actualizar_insumo(insumo_id):
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    try:
        insumo = configurar_insumo(cliente_id, insumo_id, _payload())
    except ValueError as exc:
        return jsonify({'error': 'validation_error', 'mensaje': str(exc)}), 400
    return jsonify({'ok': True, 'insumo': serializar_insumo(insumo)})


@gastronomia_stock_api_bp.route('/stock/insumos/<int:insumo_id>/presentaciones', methods=['POST'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def crear_presentacion(insumo_id):
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    try:
        presentacion = guardar_presentacion(cliente_id, insumo_id, _payload())
    except ValueError as exc:
        return jsonify({'error': 'validation_error', 'mensaje': str(exc)}), 400
    return jsonify({'ok': True, 'presentacion': presentacion.to_dict()}), 201


@gastronomia_stock_api_bp.route('/stock/presentaciones/<int:presentacion_id>', methods=['DELETE'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def borrar_presentacion(presentacion_id):
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    if not eliminar_presentacion(cliente_id, presentacion_id):
        return jsonify({'error': 'not_found'}), 404
    return jsonify({'ok': True})


@gastronomia_stock_api_bp.route('/stock/insumos/<int:insumo_id>/entradas', methods=['POST'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def crear_entrada(insumo_id):
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    try:
        insumo = registrar_entrada(cliente_id, current_user.id_usuario, insumo_id, _payload())
    except ValueError as exc:
        return jsonify({'error': 'validation_error', 'mensaje': str(exc)}), 400
    return jsonify({'ok': True, 'insumo': serializar_insumo(insumo)})


@gastronomia_stock_api_bp.route('/stock/insumos/<int:insumo_id>/ajuste', methods=['PUT'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def ajustar_insumo(insumo_id):
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    try:
        insumo = ajustar_stock(cliente_id, current_user.id_usuario, insumo_id, _payload())
    except ValueError as exc:
        return jsonify({'error': 'validation_error', 'mensaje': str(exc)}), 400
    return jsonify({'ok': True, 'insumo': serializar_insumo(insumo)})


@gastronomia_stock_api_bp.route('/stock/productos/<int:producto_id>/receta', methods=['GET'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def receta(producto_id):
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    try:
        data = obtener_receta(cliente_id, producto_id)
    except ValueError as exc:
        return jsonify({'error': 'not_found', 'mensaje': str(exc)}), 404
    return jsonify({'ok': True, 'receta': data})


@gastronomia_stock_api_bp.route('/stock/recetas/resumen', methods=['GET'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def resumen_recetas():
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    return jsonify({'ok': True, 'productos': listar_resumen_recetas(cliente_id)})


@gastronomia_stock_api_bp.route('/stock/productos/<int:producto_id>/receta', methods=['PUT'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def actualizar_receta(producto_id):
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    try:
        data = guardar_receta(cliente_id, producto_id, _payload())
    except ValueError as exc:
        return jsonify({'error': 'validation_error', 'mensaje': str(exc)}), 400
    return jsonify({'ok': True, 'receta': data})


@gastronomia_stock_api_bp.route('/stock/productos/<int:producto_id>/costo', methods=['GET'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def costo_producto(producto_id):
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    try:
        data = costo_plato(cliente_id, producto_id)
    except ValueError as exc:
        return jsonify({'error': 'not_found', 'mensaje': str(exc)}), 404
    return jsonify({'ok': True, 'costo': data})


@gastronomia_stock_api_bp.route('/stock/productos/<int:producto_id>/costo-extra', methods=['PUT'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def actualizar_costo_extra(producto_id):
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    data = _payload()
    try:
        actualizados = 0
        if data.get('aplicar_categoria'):
            actualizados = aplicar_costo_extra_categoria(cliente_id, producto_id, data.get('monto'))
        costo = guardar_costo_extra(cliente_id, producto_id, data.get('monto'))
    except ValueError as exc:
        return jsonify({'error': 'validation_error', 'mensaje': str(exc)}), 400
    return jsonify({'ok': True, 'costo': costo, 'actualizados': actualizados})


@gastronomia_stock_api_bp.route('/stock/productos/<int:producto_id>/costo-manual', methods=['PUT'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def actualizar_costo_manual(producto_id):
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    try:
        costo = guardar_costo_manual(cliente_id, producto_id, _payload().get('monto'))
    except ValueError as exc:
        return jsonify({'error': 'validation_error', 'mensaje': str(exc)}), 400
    return jsonify({'ok': True, 'costo': costo})


@gastronomia_stock_api_bp.route('/stock/costos/resumen', methods=['GET'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def resumen_costos():
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    return jsonify({'ok': True, 'productos': resumen_costos_platos(cliente_id)})


@gastronomia_stock_api_bp.route('/stock/insumos/precios', methods=['GET'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def precios_insumos():
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    return jsonify({'ok': True, 'insumos': insumos_en_recetas(cliente_id)})


@gastronomia_stock_api_bp.route('/stock/insumos/<int:insumo_id>/precio-compra', methods=['PUT'])
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def actualizar_precio_compra(insumo_id):
    cliente_id, error = _cliente_o_error()
    if error:
        return error
    try:
        insumo = guardar_precio_compra_insumo(cliente_id, insumo_id, _payload().get('precio_compra'))
    except ValueError as exc:
        return jsonify({'error': 'validation_error', 'mensaje': str(exc)}), 400
    return jsonify({'ok': True, 'insumo': serializar_insumo(insumo)})
