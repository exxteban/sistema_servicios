"""Costo manual por unidad de un plato del menu.

Por mixin para no engordar `gastronomia/models.py`. Cuando el local no carga
recetas, pone aca cuanto le cuesta cada plato. Si tiene valor REEMPLAZA al
costo de receta + extra fijo (no se suman). NULL = se calcula por receta.
"""
from app import db


class ProductoCostoManualMixin:
    costo_manual = db.Column(db.Numeric(15, 2), nullable=True)

    @property
    def usa_costo_manual(self) -> bool:
        return self.costo_manual is not None

    def datos_costo_manual(self) -> dict:
        return {'costo_manual': float(self.costo_manual) if self.costo_manual is not None else None}


def costo_unitario_plato(costo_insumos: float, costo_extra, costo_manual) -> float:
    """Regla unica: el costo manual pisa a receta + extra; sin manual se suman."""
    if costo_manual is not None:
        return float(costo_manual)
    return float(costo_insumos or 0) + float(costo_extra or 0)
