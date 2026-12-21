# -*- coding: utf-8 -*-
"""Areas urbanas de los municipios (para las paginas de "ciudad" de los atlas de cada departamento).

En Corrientes cada municipio es independiente: no hay una ciudad cabecera del departamento. Cada atlas de departamento
tiene sus paginas del departamento entero y, ademas, las de cada area urbana que vale la pena mapear:
localidades del censo 2022 con 2.000 habitantes o mas (criterio urbano del INDEC) y al menos 2 radios
(data/provincias/<prov>/areas_urbanas.csv, columna "mapa").

Variables de entorno que leen los scripts de mapas:
  AREA     codigo de localidad del censo 2022 (8 digitos) del area urbana a mapear
  ESCALAS  "departamento", "ciudad" o ambas separadas por coma (por defecto, ambas)
Si AREA no esta, los scripts funcionan como antes (Goya).
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os
from functools import lru_cache
import pandas as pd
import geopandas as gpd

AREA = int(os.environ["AREA"]) if os.environ.get("AREA") else None
ESCALAS = os.environ.get("ESCALAS", "ciudad,departamento").split(",")
HACER_CIUDAD = "ciudad" in ESCALAS
HACER_DPTO = "departamento" in ESCALAS
PROV = str(AREA)[:2] if AREA else str(PROV)


@lru_cache(None)
def tabla():
    return pd.read_csv(f"data/provincias/{PROV}/areas_urbanas.csv")


def nombre():
    """Nombre de la localidad del area (o None)."""
    if AREA is None:
        return None
    t = tabla().set_index("codloc")
    return t.localidad.get(AREA, str(AREA))


def areas_del_departamento(dpto):
    t = tabla()
    return t[(t.dpto == dpto) & t.mapa].sort_values("pob", ascending=False)


@lru_cache(None)
def radios_2022():
    """Radios 2022 (redcoden) con la mayoria de la poblacion en la localidad AREA."""
    v = pd.read_parquet(f"salidas/provincias/{PROV}/viviendas_municipio_2022.parquet")
    r = v.groupby(["redcoden", "codloc"]).totpobv.sum().reset_index().sort_values("totpobv").groupby("redcoden").tail(1)
    return frozenset(r[r.codloc == AREA].redcoden)


@lru_cache(None)
def poligono(crs=CRS):
    """Mancha del area urbana: union de sus radios 2022."""
    import glob
    g = gpd.read_file(glob.glob(f"data/provincias/{PROV}/cartografia/radios2022_*.shp")[0])
    g = g[pd.to_numeric(g.LINK, errors="coerce").isin(radios_2022())].to_crs(crs)
    return g.union_all()


def mascara(G, anio, col="radio"):
    """True para los radios de G que forman el area urbana AREA. En 2022 por codigo de radio; en 2010 (los codigos
    son otros), los radios con su punto interior dentro de la mancha 2022 (100 m de tolerancia)."""
    if int(anio) == 2022:
        return pd.to_numeric(G[col], errors="coerce").isin(radios_2022()).to_numpy()
    pol = poligono(G.crs.to_string()).buffer(100)
    return G.geometry.representative_point().within(pol).to_numpy()


def limites(G, anio):
    """Cuadro del area urbana: sus radios chicos (menos de 3 km2), para que los radios periurbanos grandes
    no achiquen la ciudad en el mapa. Si todos son grandes, todos."""
    m = mascara(G, anio)
    g = G[m]
    chicos = g[g.geometry.area < 3e6]
    return (chicos if len(chicos) else g).total_bounds
