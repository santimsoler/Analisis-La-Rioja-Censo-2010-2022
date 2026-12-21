# -*- coding: utf-8 -*-
"""Atlas social de Goya (lee salida/analisis_social.gpkg)."""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os
import sys
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Patch
from shapely.geometry import Point
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capas_osm import fondo
from config import M, SAL, DATA   # municipio elegido (variable de entorno MUNICIPIO)

OUT = SAL
import areas
NOM, CAB = M["nombre"], areas.nombre() or M.get("cabecera", M["nombre"])
RASTER_DPTO = os.environ.get("RASTER_DPTO", "") == "1"   # paginas del departamento como imagen
G = gpd.read_file(f"{OUT}/analisis_social.gpkg", layer="radios2022")
CR = gpd.read_file(f"{OUT}/analisis_social.gpkg", layer="crecimiento_radios2010")
ZO = gpd.read_file(f"{OUT}/analisis_social.gpkg", layer="zonas")
LIM = G.union_all().buffer(500)
b = G.total_bounds; p = 0.03 * (b[2] - b[0])
CAJA_D = (b[0] - p, b[1] - p, b[2] + p, b[3] + p)
c = gpd.GeoSeries([Point(*M["centro"])], crs=4326).to_crs(G.crs).iloc[0]
# radios urbanos de la ciudad: los que estan a menos de 5 km del radio urbano mas cercano al centro
_U = G[G.TIPO == "U"]
c = _U.centroid.iloc[int(np.argmin(_U.centroid.distance(c).to_numpy()))]
u = _U[_U.centroid.distance(c) < 5000].total_bounds
pu = 0.06 * max(u[2] - u[0], u[3] - u[1])
if areas.AREA:                       # area urbana de un municipio
    u = areas.limites(G, 2022)
    pu = 0.06 * max(u[2] - u[0], u[3] - u[1])
CAJA_C = (u[0] - pu, u[1] - pu, u[2] + pu, u[3] + pu)
FUENTE = "Fuente: INDEC, Censos 2010 y 2022 (microdatos); cartografia CONICET; calles y rutas OpenStreetMap."
fmt = lambda x: f"{x:,.1f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")


def cortes_q(v, n=5):
    q = np.unique(np.round(np.nanquantile(v.dropna(), np.linspace(0, 1, n + 1)[1:-1]), 0 if v.max() > 20 else 1))
    return list(q)


def pagina(pdf, D, col, tit, sub, cmap, escala, cortes=None, unidad="%", categorias=None, borde_zonas=False, etiquetas_zona=False):
    if (escala == "ciudad" and not areas.HACER_CIUDAD) or (escala != "ciudad" and not areas.HACER_DPTO):
        return
    caja = CAJA_C if escala == "ciudad" else CAJA_D
    fig = plt.figure(figsize=(8.3, 11.7))
    ax = fig.add_axes([0.04, 0.10, 0.92, 0.76])
    if categorias:
        colores = dict(zip(categorias, plt.get_cmap(cmap)(np.linspace(0.1, 0.95, len(categorias)))))
        fc = [colores.get(x, (0.85, 0.85, 0.85, 1)) for x in D[col]]
        hand = [Patch(facecolor=colores[k], edgecolor="#555", label=k) for k in categorias] + [Patch(facecolor=(0.85, 0.85, 0.85), label="sin dato (menos de 10 hogares)")]
    else:
        v = D[col]
        cortes = cortes or cortes_q(v)
        vmin = float(np.nanmin(v)) if v.notna().any() else 0.0
        cortes = sorted(set(c for c in cortes if c > vmin)) or [vmin + 1e-9]   # sin cortes por debajo del minimo (ej. 0%)
        k = np.searchsorted(cortes, v.fillna(-1e18).to_numpy(), side="right")
        n = len(cortes) + 1
        cm = plt.get_cmap(cmap)
        cols = [cm(0.1 + 0.85 * i / (n - 1)) for i in range(n)]
        fc = [cols[i] if np.isfinite(x) else (0.85, 0.85, 0.85, 1) for i, x in zip(k, v)]
        et = [f"{fmt(max(vmin, 0) if vmin >= 0 else vmin)} a {fmt(cortes[0])}"] + [f"{fmt(a)} a {fmt(b)}" for a, b in zip(cortes[:-1], cortes[1:])] + [f"{fmt(cortes[-1])} o mas"]
        hand = [Patch(facecolor=c_, edgecolor="#555", label=e) for c_, e in zip(cols, et)]
    D.plot(ax=ax, color=fc, edgecolor="white" if escala == "ciudad" else "#888", linewidth=0.4, zorder=1)
    ax.set_xlim(caja[0], caja[2]); ax.set_ylim(caja[1], caja[3]); ax.set_aspect("equal"); ax.axis("off")
    fondo(ax, escala, caja, limite=LIM)
    if borde_zonas:
        ZO.boundary.plot(ax=ax, color="black", linewidth=1.4, zorder=14)
    if etiquetas_zona:
        import matplotlib.patheffects as pe
        for _, f in D.iterrows():
            q = f.geometry.representative_point()
            ax.text(q.x, q.y, f"{f.zona}\n{fmt(f[col])}", ha="center", va="center", fontsize=8, fontweight="bold", zorder=16,
                    path_effects=[pe.withStroke(linewidth=2.5, foreground="white")])
    fig.text(0.5, 0.955, tit, ha="center", fontsize=14, fontweight="bold")
    fig.text(0.5, 0.925, sub, ha="center", fontsize=10, color="#444")
    fig.legend(handles=hand, loc="lower center", ncol=3, fontsize=8.5, frameon=False, bbox_to_anchor=(0.5, 0.04), title=unidad, title_fontsize=9)
    fig.text(0.5, 0.012, FUENTE, ha="center", fontsize=6.5, color="#555")
    if RASTER_DPTO and escala != "ciudad":
        ax.set_rasterization_zorder(11.5)
    pdf.savefig(fig, dpi=120 if (RASTER_DPTO and escala != "ciudad") else "figure"); plt.close(fig)


IND = [("% ocupados sin aportes", "Ocupados sin descuento ni aporte jubilatorio", "Reds"),
       ("% sin obra social, prepaga ni plan", "Poblacion sin obra social, prepaga ni plan estatal", "Purples"),
       ("% 65+ que cobra jubilacion o pension", "Mayores de 65 que cobran jubilacion o pension", "Greens"),
       ("% poblacion 65+", "Poblacion de 65 anos y mas", "Blues"),
       ("% asalariados sin descuento", "Asalariados sin descuento jubilatorio", "Reds"),
       ("% ocupados en Agro (de los que declararon rama)", "Ocupados en el agro", "YlGn"),
       ("% ocupados en Comercio (de los que declararon rama)", "Ocupados en el comercio", "Oranges"),
       ("% ocupados en Construccion (de los que declararon rama)", "Ocupados en la construccion", "YlOrBr"),
       ("% ocupados en Servicio domestico (de los que declararon rama)", "Ocupados en el servicio domestico", "PuBu"),
       ("% ocupados en Administracion publica (de los que declararon rama)", "Ocupados en la administracion publica", "Blues"),
       ("% hogares con privacion convergente (IPMH)", "Hogares con privacion convergente (IPMH)", "OrRd"),
       ("% hogares materiales calidad III-IV", "Hogares en viviendas con materiales de calidad III y IV", "YlOrBr"),
       ("% propietarios sin documentacion", "Hogares propietarios sin documentacion de la vivienda", "PuRd"),
       ("% hogares sin internet", "Hogares sin internet", "GnBu"),
       ("% mujeres 15-19 que son madres", "Mujeres de 15 a 19 anos que tuvieron al menos un hijo", "RdPu"),
       ("chicos 0-5 / chicos 6-12", "Chicos de 0 a 5 por cada chico de 6 a 12 (demanda escolar futura)", "BuGn")]
TIPOS = ["A - Consolidado", "B - Intermedio", "C - Vulnerable", "D - Muy vulnerable", "E - Critico"]

with PdfPages(f"{OUT}/Atlas_social_{NOM.replace(' ', '_')}.pdf") as pdf:
    # tipologia
    for esc in ["departamento", "ciudad"]:
        pagina(pdf, G, "tipologia", "Tipologia de radios censales", f"{'Departamento ' + NOM if esc == 'departamento' else 'Ciudad de ' + CAB} - censo 2022 (componentes principales y k-medias)",
               "RdYlGn_r", esc, categorias=TIPOS, unidad="tipo de radio")
    if not areas.AREA:   # zonas: en los municipios se arman por barrios (pendiente de la descarga de barrios)
        # evolucion por zona
        pagina(pdf, ZO, "Indice de bienestar (0-100) 2010", "Indice de bienestar por zona - 2010", f"Ciudad de {CAB} (0 = peor, 100 = mejor entre zonas y anos)",
               "RdYlGn", "ciudad", cortes=[30, 45, 60, 75], unidad="indice", etiquetas_zona=True)
        pagina(pdf, ZO, "Indice de bienestar (0-100) 2022", "Indice de bienestar por zona - 2022", f"Ciudad de {CAB} (misma escala que 2010)",
               "RdYlGn", "ciudad", cortes=[30, 45, 60, 75], unidad="indice", etiquetas_zona=True)
        pagina(pdf, ZO, "Indice de bienestar (0-100) cambio", "Evolucion del indice de bienestar 2010-2022", f"Ciudad de {CAB} - puntos de cambio por zona",
               "RdYlGn", "ciudad", cortes=[-5, 0, 5, 10], unidad="puntos", etiquetas_zona=True)
        pagina(pdf, ZO, "% hogares con NBI cambio", "Cambio en hogares con NBI 2010-2022", f"Ciudad de {CAB} - puntos porcentuales por zona",
               "RdYlGn_r", "ciudad", cortes=[-8, -3, 0, 3], unidad="puntos porcentuales", etiquetas_zona=True)
        pagina(pdf, CR, "crec_pob_%", "Crecimiento de la poblacion 2010-2022", f"Ciudad de {CAB} - por radio censal 2010", "RdBu",
               "ciudad", cortes=[-10, 0, 10, 25, 50], unidad="% de variacion", borde_zonas=not areas.AREA)
    pagina(pdf, CR, "crec_pob_%", "Crecimiento de la poblacion 2010-2022", f"Departamento {NOM} - por radio censal 2010", "RdBu",
           "departamento", cortes=[-10, 0, 10, 25, 50], unidad="% de variacion")
    for col, tit, cm in IND:
        for esc in ["ciudad", "departamento"]:
            pagina(pdf, G, col, tit, f"{'Departamento ' + NOM if esc == 'departamento' else 'Ciudad de ' + CAB} - por radio censal 2022", cm, esc,
                   cortes=cortes_q(G[col]), unidad="cociente" if "/" in col else "%")
print("ok")
