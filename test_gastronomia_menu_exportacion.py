"""Descarga del menu en .zip para importarlo en el sistema nuevo."""
import io
import json
import os
import zipfile

from PIL import Image

from app import create_app, db
from app.models import Cliente, Configuracion, Usuario
from app.services.ia_backoffice.settings import CLAVE_SYSTEM_ROOT_USER_ID
from gastronomia.models import (
    GastronomiaCategoria,
    GastronomiaClienteConfig,
    GastronomiaGrupoOpciones,
    GastronomiaOpcionProducto,
    GastronomiaProducto,
)


def _restaurante(app, nombre, username):
    with app.app_context():
        cliente = Cliente(nombre=nombre, ruc_ci=username, tipo='minorista', activo=True)
        db.session.add(cliente)
        db.session.flush()
        usuario = Usuario(id_cliente=cliente.id_cliente, username=username, nombre_completo=nombre,
                          id_rol=1, activo=True)
        usuario.set_password('clave123')
        db.session.add(usuario)
        db.session.add(GastronomiaClienteConfig(cliente_id=cliente.id_cliente, modo_operacion='gastronomia',
                                                gastronomia_activo=True))
        db.session.commit()
        return cliente.id_cliente, usuario.id_usuario


def _menu(cliente_id, nombre_producto, imagen_url=None):
    categoria = GastronomiaCategoria(cliente_id=cliente_id, nombre='Lomitos', orden=1)
    db.session.add(categoria)
    db.session.flush()
    producto = GastronomiaProducto(cliente_id=cliente_id, categoria_id=categoria.id_categoria,
                                   nombre=nombre_producto, precio=35000, imagen_url=imagen_url)
    db.session.add(producto)
    db.session.flush()
    grupo = GastronomiaGrupoOpciones(cliente_id=cliente_id, producto_id=producto.id_producto,
                                     nombre='Adicionales', tipo='extra', max_selecciones=2)
    db.session.add(grupo)
    db.session.flush()
    db.session.add(GastronomiaOpcionProducto(cliente_id=cliente_id, grupo_id=grupo.id_grupo,
                                             nombre='Queso', precio_delta=3000))
    db.session.commit()
    return producto.id_producto


def _cliente_http(app, user_id):
    client = app.test_client()
    with client.session_transaction() as sesion:
        sesion['_user_id'] = str(user_id)
        sesion['_fresh'] = True
    return client


def test_solo_root_ve_y_descarga_el_menu():
    app = create_app('testing')
    _, admin_id = _restaurante(app, 'Lomiteria Dos', 'lomi_dos')
    admin = _cliente_http(app, admin_id)
    assert 'gastronomia/menu/exportar' not in admin.get('/gastronomia/menu').get_data(as_text=True)
    assert admin.get('/gastronomia/menu/exportar').status_code == 404


def test_descarga_el_menu_del_negocio_con_imagenes():
    app = create_app('testing')
    cliente_id, user_id = _restaurante(app, 'Lomiteria Uno', 'lomi_uno')
    otro_id, _ = _restaurante(app, 'Otro Resto', 'otro_resto')
    with app.app_context():
        # Este usuario es el root de la instalacion (es_usuario_root mira esta clave).
        Configuracion.establecer(CLAVE_SYSTEM_ROOT_USER_ID, str(user_id))
        db.session.commit()
    carpeta = os.path.join(app.static_folder, 'uploads', 'test_exportacion')
    os.makedirs(carpeta, exist_ok=True)
    ruta_imagen = os.path.join(carpeta, 'lomito.png')
    Image.new('RGB', (8, 8), 'red').save(ruta_imagen)
    try:
        with app.app_context():
            id_lomito = _menu(cliente_id, 'Lomito arabe', '/static/uploads/test_exportacion/lomito.png')
            _menu(otro_id, 'Pizza de otro negocio')

        client = _cliente_http(app, user_id)

        assert 'gastronomia/menu/exportar' in client.get('/gastronomia/menu').get_data(as_text=True)
        respuesta = client.get('/gastronomia/menu/exportar')
        assert respuesta.status_code == 200
        assert respuesta.mimetype == 'application/zip'
        assert 'menu_gastronomia_lomiteria-uno_' in respuesta.headers['Content-Disposition']

        with zipfile.ZipFile(io.BytesIO(respuesta.data)) as archivo:
            datos = json.loads(archivo.read('menu.json'))
            assert (datos['formato'], datos['version'], datos['negocio']) == ('gastronomia-menu', 1, 'Lomiteria Uno')
            assert [p['nombre'] for p in datos['productos']] == ['Lomito arabe']
            producto = datos['productos'][0]
            assert producto['precio'] == '35000.00' and producto['id_producto'] == id_lomito
            assert producto['imagen_archivo'] == f'imagenes/{id_lomito}.png'
            assert archivo.read(producto['imagen_archivo'])[:4] == b'\x89PNG'
            assert [g['nombre'] for g in datos['grupos']] == ['Adicionales']
            assert [o['nombre'] for o in datos['opciones']] == ['Queso']
            assert {c['cliente_id'] for c in datos['categorias']} == {cliente_id}
    finally:
        os.remove(ruta_imagen)
        os.rmdir(carpeta)
