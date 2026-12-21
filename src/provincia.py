# -*- coding: utf-8 -*-
"""Provincia que procesa este repositorio. Se toma de la variable de entorno PROV o del archivo PROVINCIA de la raiz.

PROV: codigo INDEC de la provincia. EPSG/CRS: proyeccion plana para medir distancias y areas (POSGAR 94, faja
Gauss-Kruger que corresponde a la provincia). NOMBRE_PROV: nombre para los titulos.
"""
import os

_raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROV = int(os.environ.get("PROV") or open(os.path.join(_raiz, "PROVINCIA")).read().strip())
NOMBRES = {2: "Ciudad de Buenos Aires", 6: "Buenos Aires", 10: "Catamarca", 14: "Cordoba", 18: "Corrientes", 22: "Chaco",
           26: "Chubut", 30: "Entre Rios", 34: "Formosa", 38: "Jujuy", 42: "La Pampa", 46: "La Rioja", 50: "Mendoza",
           54: "Misiones", 58: "Neuquen", 62: "Rio Negro", 66: "Salta", 70: "San Juan", 74: "San Luis", 78: "Santa Cruz",
           82: "Santa Fe", 86: "Santiago del Estero", 90: "Tucuman", 94: "Tierra del Fuego"}
NOMBRE_PROV = NOMBRES[PROV]
# faja Gauss-Kruger (POSGAR 94: EPSG 22181 a 22187) segun la longitud central de la provincia
FAJA = {46: 2, 18: 5, 10: 3, 70: 2, 50: 2, 66: 3, 38: 3, 90: 3, 86: 4, 22: 5, 34: 5, 54: 7, 30: 5, 82: 5, 14: 4}
EPSG = 22180 + FAJA.get(PROV, 4)
CRS = f"EPSG:{EPSG}"
