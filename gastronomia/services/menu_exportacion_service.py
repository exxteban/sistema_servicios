"""Exporta el menu de un negocio a un .zip para llevarlo al sistema nuevo.

El sistema nuevo (Gastronomia de sistema_silvio_cel) lo importa desde
Gastronomia -> "Traer el menu del sistema anterior". Contenido del .zip:

- `menu.json`: `{"formato": "gastronomia-menu", "version": 1, "cliente_id", "negocio",
  "exportado", "categorias", "productos", "grupos", "opciones"}`. Cada lista lleva las filas
  tal cual estan en la base (todas sus columnas), asi el formato no depende de esta version.
- `imagenes/<id_producto>.<ext>`: la imagen de cada producto que la tenga. Su fila de
  producto lleva `imagen_archivo` con esa ruta.

No incluye pedidos, ventas ni clientes: solo el menu.
"""
import io
import json
import os
import zipfile
from datetime import date, datetime
from decimal import Decimal

from gastronomia.models import (
    GastronomiaCategoria,
    GastronomiaGrupoOpciones,
    GastronomiaOpcionProducto,
    GastronomiaProducto,
)

FORMATO = 'gastronomia-menu'
VERSION = 1
PREFIJO_STATIC = '/static/'
EXTENSIONES_IMAGEN = {'.png', '.jpg', '.jpeg', '.webp', '.gif'}


def _valor(valor):
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    return valor


def _filas(modelo, cliente_id):
    columnas = [c.name for c in modelo.__table__.columns]
    consulta = modelo.query.filter(modelo.cliente_id == int(cliente_id))
    return [{c: _valor(getattr(fila, c)) for c in columnas} for fila in consulta.order_by(*modelo.__table__.primary_key)]


def _ruta_imagen(url, static_folder):
    """Archivo local de una imagen `/static/...`, o None si no esta o no es local."""
    if not url or not url.startswith(PREFIJO_STATIC) or not static_folder:
        return None
    base = os.path.normpath(static_folder)
    ruta = os.path.normpath(os.path.join(base, url[len(PREFIJO_STATIC):]))
    if not ruta.startswith(base + os.sep) or not os.path.isfile(ruta):
        return None
    if os.path.splitext(ruta)[1].lower() not in EXTENSIONES_IMAGEN:
        return None
    return ruta


def exportar_menu_zip(cliente_id, static_folder, negocio=None):
    """Bytes del .zip con el menu del negocio."""
    productos = _filas(GastronomiaProducto, cliente_id)
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, 'w', zipfile.ZIP_DEFLATED) as archivo:
        for producto in productos:
            ruta = _ruta_imagen(producto.get('imagen_url'), static_folder)
            if ruta:
                nombre = f'imagenes/{producto["id_producto"]}{os.path.splitext(ruta)[1].lower()}'
                archivo.write(ruta, nombre)
                producto['imagen_archivo'] = nombre
        datos = {
            'formato': FORMATO,
            'version': VERSION,
            'exportado': datetime.utcnow().isoformat(timespec='seconds') + 'Z',
            'cliente_id': int(cliente_id),
            'negocio': negocio,
            'categorias': _filas(GastronomiaCategoria, cliente_id),
            'productos': productos,
            'grupos': _filas(GastronomiaGrupoOpciones, cliente_id),
            'opciones': _filas(GastronomiaOpcionProducto, cliente_id),
        }
        archivo.writestr('menu.json', json.dumps(datos, ensure_ascii=False, indent=1))
    return salida.getvalue()
