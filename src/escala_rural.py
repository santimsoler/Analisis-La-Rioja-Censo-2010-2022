# -*- coding: utf-8 -*-
"""Reglas para los mapas a escala de departamento (o provincia), donde casi todo el territorio es rural.

- Servicios de red (agua de red, cloaca, conexion a agua y desague, pavimento, alumbrado, recoleccion, bocas de
  tormenta, transporte publico): solo existen en los ejidos urbanos; en el departamento no se mapean (estan en las
  paginas de cada ciudad).
- Densidades: los cortes por quintiles quedan dominados por los radios urbanos y todo el campo cae en la primera
  clase. Se usan cortes fijos en escala logaritmica (1, 5, 25, 100, 500 y 2.000 habitantes por km2), multiplicados
  por la proporcion del grupo en la poblacion (por ejemplo, 0,25 para los menores de 15).
- Porcentajes: quintiles de todos los radios del departamento, no solo de los urbanos.
"""
import re
import unicodedata
import numpy as np

_SERV = re.compile(r"cloaca|agua de red|red publica|conexion (satisfactoria|insuficiente)|recoleccion|boca de tormenta|"
                   r"alumbrado|pavimento|transporte publico")


def _n(s):
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()


def es_servicio_urbano(titulo):
    return bool(_SERV.search(_n(titulo)))


def es_densidad(titulo, unidad=""):
    return "/km2" in str(unidad) or "densidad" in _n(titulo)


def _redondo(x):
    if x <= 0:
        return 0.0
    e = 10 ** np.floor(np.log10(x))
    m = min([1, 2, 2.5, 5, 10], key=lambda k: abs(np.log(x / e) - np.log(k)))
    return float(round(m * e, 6))


def cortes_densidad(factor=1.0):
    """Cortes interiores (sin minimo ni maximo) para una densidad de un grupo que es 'factor' de la poblacion."""
    f = min(max(float(factor), 0.01), 1.0) if np.isfinite(factor) else 1.0
    c = sorted({_redondo(b * f) for b in [1, 5, 25, 100, 500, 2000]})
    return [x for x in c if x > 0]
