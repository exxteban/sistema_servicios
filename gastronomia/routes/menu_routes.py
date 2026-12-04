"""Vistas HTML para configurar el menu gastronomico."""
import re
from datetime import date

from flask import Response, abort, current_app, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from gastronomia.routes.dashboard_routes import gastronomia_bp
from gastronomia.services.access import cliente_id_actual_gastronomia, mensaje_contexto_gastronomia
from gastronomia.services.menu_exportacion_service import exportar_menu_zip
from gastronomia.services.ventas_exportacion_service import exportar_ventas_zip
from gastronomia.services.menu_service import agrupar_por_categoria, listar_categorias, listar_productos
from gastronomia.services.menu_plantillas_service import listar_plantillas
from gastronomia.services.menu_combo_service import resumen_productos_para_combo
from gastronomia.services.channel_price_service import CANALES_PRECIOS, listar_precios_canal
from gastronomia.services.menu_tv_service import obtener_o_preparar_config_tv, serializar_config_tv
from gastronomia.services.permisos import PERMISO_MENU, requiere_permiso_gastronomia
from gastronomia.services.peso_service import venta_por_peso_habilitada


@gastronomia_bp.route('/menu')
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def menu_config():
    from app.models.tienda import TiendaConfig
    from app.services.tienda_promociones import list_admin_promotions, serialize_admin_promotion

    cliente_id = cliente_id_actual_gastronomia()
    if not cliente_id:
        flash(mensaje_contexto_gastronomia(), 'warning')
        return redirect(url_for('main.dashboard'))
    categorias = listar_categorias(cliente_id)
    productos = listar_productos(cliente_id)
    precios_por_canal = {
        canal: listar_precios_canal(cliente_id, canal, productos)
        for canal in CANALES_PRECIOS
    }
    grupos_precios_canal = {
        canal: agrupar_por_categoria(categorias, items, lambda item: item['producto'])
        for canal, items in precios_por_canal.items()
    }
    menu_tv_config = obtener_o_preparar_config_tv(cliente_id)
    menu_tv_data = serializar_config_tv(menu_tv_config) if menu_tv_config else None
    puede_gestionar_promociones = current_user.es_admin() or current_user.tiene_permiso('editar_configuracion')
    tienda_config = TiendaConfig.query.filter_by(id_cliente=int(cliente_id)).first()
    promociones = []
    if puede_gestionar_promociones:
        promociones = [
            serialize_admin_promotion(item)
            for item in list_admin_promotions(int(cliente_id))
            if item.gastronomia_productos_rel
        ]
    return render_template(
        'gastronomia/menu_config.html',
        venta_por_peso=venta_por_peso_habilitada(cliente_id),
        categorias=categorias,
        productos=productos,
        menu_plantillas=listar_plantillas(),
        menu_productos_combo=resumen_productos_para_combo(productos),
        canales_precios=CANALES_PRECIOS,
        precios_por_canal=precios_por_canal,
        grupos_precios_canal=grupos_precios_canal,
        grupos_productos=agrupar_por_categoria(categorias, productos),
        menu_tv_config=menu_tv_data,
        puede_gestionar_promociones=puede_gestionar_promociones,
        promociones=promociones,
        promociones_catalogo='gastronomia',
        promociones_cliente_gastronomia_id=int(cliente_id),
        promociones_return_url=url_for(
            'gastronomia.menu_config',
            gastro_main_tab='menu-cargado',
            gastro_menu_tab='promociones',
        ),
        tienda_config=tienda_config,
        menu_tv_public_url=(
            url_for('gastronomia.menu_tv_publico', slug=menu_tv_data['slug'])
            if menu_tv_data else ''
        ),
    )


def _negocio_para_exportar():
    """`(cliente_id, negocio)` del negocio actual. Solo root: es una herramienta de la migracion,
    no del negocio; para cualquier otro no existe (404). Sin negocio en contexto, `(None, None)`."""
    from app.models import Cliente
    from app.services.ia_backoffice.security import es_usuario_root

    if not es_usuario_root(current_user):
        abort(404)
    cliente_id = cliente_id_actual_gastronomia()
    if not cliente_id:
        return None, None
    cliente = Cliente.query.get(int(cliente_id))
    return cliente_id, getattr(cliente, 'nombre', None)


def _descarga_zip(contenido, prefijo, negocio):
    slug = re.sub(r'[^a-z0-9]+', '-', (negocio or 'negocio').lower()).strip('-') or 'negocio'
    nombre = f'{prefijo}_{slug}_{date.today():%Y%m%d}.zip'
    return Response(contenido, mimetype='application/zip',
                    headers={'Content-Disposition': f'attachment; filename="{nombre}"'})


@gastronomia_bp.route('/menu/exportar')
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def menu_exportar():
    """Descarga el menu en un .zip para importarlo en el sistema nuevo."""
    cliente_id, negocio = _negocio_para_exportar()
    if not cliente_id:
        flash(mensaje_contexto_gastronomia(), 'warning')
        return redirect(url_for('main.dashboard'))
    contenido = exportar_menu_zip(cliente_id, current_app.static_folder, negocio)
    return _descarga_zip(contenido, 'menu_gastronomia', negocio)


@gastronomia_bp.route('/menu/exportar-ventas')
@login_required
@requiere_permiso_gastronomia(PERMISO_MENU)
def ventas_exportar():
    """Descarga los pedidos cobrados en un .zip: el sistema nuevo los guarda como historial de consulta."""
    cliente_id, negocio = _negocio_para_exportar()
    if not cliente_id:
        flash(mensaje_contexto_gastronomia(), 'warning')
        return redirect(url_for('main.dashboard'))
    return _descarga_zip(exportar_ventas_zip(cliente_id, negocio), 'ventas_gastronomia', negocio)
