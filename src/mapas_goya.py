# -*- coding: utf-8 -*-
"""
Mapas por radio censal de Goya (radio urbano y departamento), como en "Mapas y Estadisticas de Goya" (2015).
Uso: python3 mapas_goya.py 2010 <shapefile de radios> [salida.pdf]
Usa salida/radios{anio}.csv, generado por replica_wisconsin.py.
El shapefile 2010 es el de CONICET (Rodriguez, 2022), campo COD_2010 de 9 digitos (prov, dpto, fraccion, radio).
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, textwrap
import sys
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Patch
from matplotlib.colors import to_rgba
from shapely.geometry import box
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capas_osm import fondo
import escala_rural as ER
from config import M, SAL, DATA, NAC   # municipio elegido (variable de entorno MUNICIPIO)

ANIO = int(sys.argv[1])
SHP = sys.argv[2]
OUT = os.environ.get("OUT", SAL)
PDF = sys.argv[3] if len(sys.argv) > 3 else os.path.join(OUT, f"Mapas_{M['nombre']}_{ANIO}.pdf")
RASTER = os.environ.get("RASTER", "") == "1"
RASTER_DPTO = os.environ.get("RASTER_DPTO", "") == "1"   # solo las paginas del departamento como imagen
COD = sys.argv[4] if len(sys.argv) > 4 else ("COD_2010" if ANIO == 2010 else "cod_indec")

R = pd.read_csv(os.environ.get("RADIOS", os.path.join(NAC, f"radios{ANIO}.csv")))
R = R[R.radio.astype(str).str.startswith(str(M["dpto"]))].copy()   # departamento (5 digitos) o provincia (2)
g = gpd.read_file(SHP)
g["radio"] = pd.to_numeric(g[COD], errors="coerce")
g = g[g.radio.astype("Int64").astype(str).str.startswith(str(M["dpto"]))].to_crs(EPSG)          # POSGAR 2007 faja 5, en metros
g = g.dissolve("radio", aggfunc="first").reset_index()
g["km2"] = g.geometry.area / 1e6
g["geometry"] = g.geometry.simplify(float(os.environ.get("SIMPLIFICAR", "5")))   # metros: no se nota y el PDF pesa menos
G = g.merge(R, on="radio", how="left")
# 2010 con censo completo: la tabla del REDATAM todavia no trae la franja 18-64; mientras tanto se toma de la
# muestra del cuestionario ampliado (expandida, solo radios de la ciudad) y el titulo lo aclara
NOTA1864 = ""
_m = os.path.join(NAC, "radios2010.csv")
if ANIO == 2010 and "inac18_64" not in G and os.path.exists(_m):
    _c = ["p18_64", "inac18_64", "v18_64", "vinac18_64", "m18_64", "minac18_64"]
    _s = pd.read_csv(_m)[["radio"] + _c]
    G = G.merge(_s, on="radio", how="left"); NOTA1864 = " (muestra del cuestionario ampliado)"
G["urbano"] = (G.h_en_cab if "h_en_cab" in G else G.h_en_goya) / G.hogares >= 0.5
if "TIPO" in G:                              # 2022: el shapefile marca el tipo de radio (U urbano, M mixto, R rural)
    G["urbano"] = G.urbano & (G.TIPO == "U")

# radios sin hogares en la muestra (2010): son urbanos si caen dentro de la mancha de los radios urbanos
_mancha = G[G.urbano].union_all().convex_hull
_sd = G.hogares.isna() | (G.hogares == 0) | G.hogares.isna()
G.loc[_sd & G.geometry.representative_point().within(_mancha), "urbano"] = True
LIMITE = G.union_all().buffer(500)
import areas
if areas.AREA:                                # area urbana de un municipio (atlas por departamento de la provincia)
    G["urbano"] = areas.mascara(G, ANIO)
CIUDAD = areas.nombre() or M.get("cabecera", M["nombre"])
if M.get("provincia_entera"):
    DEPTOS = G.assign(_d=G.radio // 10000).dissolve("_d")[["geometry"]]
_b = areas.limites(G, ANIO) if areas.AREA else G[G.urbano].total_bounds
CAJA_URB = box(*_b).buffer(150)               # recuadro ajustado a la ciudad
print("radios en el mapa:", len(G), "| sin datos:", G.pob.isna().sum(), "| urbanos:", G.urbano.sum())

NADA = pd.Series(np.nan, index=G.index)
pct = lambda a, b: 100 * G[a] / G[b].replace(0, np.nan) if a in G and b in G else NADA
den = lambda a: G[a] / G.km2 if a in G else NADA
col = lambda a: G[a] if a in G else NADA

IND = [  # (seccion, titulo, serie, unidad)
    ("Poblacion", "Densidad de la poblacion", den("pob"), "hab/km2"),
    ("Poblacion", "Poblacion de 0 a 14 anos", pct("p0_14", "pob"), "%"),
    ("Poblacion", "Densidad de la poblacion de 0 a 14 anos", den("p0_14"), "hab/km2"),
    ("Poblacion", "Poblacion de 60 anos y mas", pct("p60m", "pob"), "%"),
    ("Poblacion", "Densidad de la poblacion de 60 anos y mas", den("p60m"), "hab/km2"),
    ("Educacion", "Tasa de analfabetismo (10 anos y mas)", pct("analf10m", "p10m"), "%"),
    ("Educacion", "Poblacion de 5 a 9 anos que asiste a un establecimiento educativo", pct("asis5_9", "p5_9"), "%"),
    ("Educacion", "Poblacion de 10 a 14 anos que asiste a un establecimiento educativo", pct("asis10_14", "p10_14"), "%"),
    ("Educacion", "Poblacion de 5 a 14 anos que asiste a un establecimiento educativo", pct("asis5_14", "p5_14"), "%"),
    ("Educacion", "Poblacion de 20 a 29 anos que finalizo el secundario", pct("sec20_29", "p20_29"), "%"),
    ("Educacion", "Poblacion de 3 anos y mas que utiliza computadora", pct("usacomp3m", "p3m"), "%"),
    ("NBI", "Poblacion con NBI", pct("pob_nbi", "pers_hog"), "%"),
    ("NBI", "Densidad de la poblacion con NBI", den("pob_nbi"), "hab/km2"),
    ("NBI", "Hogares con NBI", pct("h_nbi" if ANIO == 2010 else "h_of_nbi_tot", "hogares"), "%"),
    ("NBI", "Densidad de hogares con NBI", den("h_nbi" if ANIO == 2010 else "h_of_nbi_tot"), "hogares/km2"),
    ("NBI", "Poblacion de 0 a 14 anos con NBI", pct("p0_14_nbi", "p0_14"), "%"),
    ("NBI", "Densidad de la poblacion de 0 a 14 anos con NBI", den("p0_14_nbi"), "hab/km2"),
    ("NBI", "Hogares con hacinamiento critico", pct("h_hac", "hogares"), "%"),
    ("NBI", "Hogares con condiciones sanitarias inadecuadas", pct("h_san", "hogares"), "%"),
    ("NBI", "Hogares con capacidad de subsistencia inadecuada",
     pct("h_sub" if ANIO == 2010 else "h_of_nbi_sub", "hogares"), "%"),
    ("NBI", "Hogares con vivienda inadecuada", pct("h_viv_nbi", "hogares"), "%"),
    ("Desocupacion", "Tasa de desocupacion (14 anos y mas)", 100 * col("desoc14m") / (col("ocup14m") + col("desoc14m")), "%"),
    ("Desocupacion", "Tasa de desocupacion de varones (14 anos y mas)", 100 * col("vdesoc14m") / (col("vocup14m") + col("vdesoc14m")), "%"),
    ("Desocupacion", "Tasa de desocupacion de mujeres (14 anos y mas)", 100 * col("mdesoc14m") / (col("mocup14m") + col("mdesoc14m")), "%"),
    ("Desocupacion", "Tasa de desocupacion de 20 a 24 anos", 100 * col("desoc20_24") / (col("ocup20_24") + col("desoc20_24")), "%"),
    ("Desocupacion", "Tasa de desocupacion de 25 a 29 anos", 100 * col("desoc25_29") / (col("ocup25_29") + col("desoc25_29")), "%"),
    ("Desocupacion", "Tasa de desocupacion de 30 a 34 anos", 100 * col("desoc30_34") / (col("ocup30_34") + col("desoc30_34")), "%"),
    ("Desocupacion", "Poblacion de 18 a 64 anos no economicamente activa" + NOTA1864, pct("inac18_64", "p18_64"), "%"),
    ("Desocupacion", "Mujeres de 18 a 64 anos no economicamente activas" + NOTA1864, pct("minac18_64", "m18_64"), "%"),
    ("Desocupacion", "Varones de 18 a 64 anos no economicamente activos" + NOTA1864, pct("vinac18_64", "v18_64"), "%"),
    ("Desocupacion", "Densidad de la poblacion de 18 a 64 anos no economicamente activa" + NOTA1864, den("inac18_64"), "hab/km2"),
    # mismo indicador con la franja de Wisconsin (25 a 54), para comparar ambos criterios
    ("Desocupacion", "Poblacion de 25 a 54 anos no economicamente activa (criterio Wisconsin)", pct("inac25_54", "p25_54"), "%"),
    ("Desocupacion", "Mujeres de 25 a 54 anos no economicamente activas (criterio Wisconsin)", pct("minac25_54", "m25_54"), "%"),
    ("Desocupacion", "Varones de 25 a 54 anos no economicamente activos (criterio Wisconsin)", pct("vinac25_54", "v25_54"), "%"),
    ("Desocupacion", "Densidad de la poblacion de 25 a 54 anos no economicamente activa (criterio Wisconsin)", den("inac25_54"), "hab/km2"),
    ("Hogares", "Viviendas con 2 o mas hogares", pct("viv_2mas_hog", "viviendas"), "%"),
    ("Hogares", "Promedio de personas por hogar", col("pers_hog") / col("hogares"), "personas"),
    ("Hogares", "Hogares con conexion satisfactoria a agua y desague", pct("h_incal_sat", "hogares"), "%"),
    ("Hogares", "Densidad de hogares con conexion satisfactoria a agua y desague", den("h_incal_sat"), "hogares/km2"),
    ("Hogares", "Hogares con conexion insuficiente a agua y desague", pct("h_incal_insuf", "hogares"), "%"),
    ("Hogares", "Densidad de hogares con conexion insuficiente a agua y desague", den("h_incal_insuf"), "hogares/km2"),
    ("Hogares", "Hogares sin agua de red publica", 100 - pct("h_proc_red", "hogares"), "%"),
    ("Hogares", "Hogares con agua de pozo, cisterna, lluvia o rio", 100 * (col("h_proc_pozo") + col("h_proc_otra")) / col("hogares"), "%"),
    ("Hogares", "Hogares con agua de bomba", 100 * (col("h_proc_bomba_motor") + col("h_proc_bomba_manual")) / col("hogares"), "%"),
    ("Hogares", "Hogares sin desague a red publica (cloaca)", 100 - pct("h_des_cloaca", "hogares"), "%"),
    ("Hogares", "Hogares con agua fuera de la vivienda pero dentro del terreno", pct("h_agua_terreno", "hogares"), "%"),
    ("Hogares", "Hogares con agua fuera del terreno", pct("h_agua_fuera", "hogares"), "%"),
    ("Hogares", "Hogares con computadora", pct("h_compu", "hogares"), "%"),
]
if ANIO == 2010:
    IND += [
        ("Hogares", "Hogares con heladera", pct("h_heladera", "hogares"), "%"),
        ("Hogares", "Hogares con telefono celular", pct("h_celular", "hogares"), "%"),
        ("Hogares", "Hogares con acceso a recoleccion de residuos", pct("h_ent_recoleccion", "hogares"), "%"),
        ("Hogares", "Densidad de hogares sin acceso a recoleccion de residuos",
         den("hogares") - den("h_ent_recoleccion"), "hogares/km2"),
        ("Hogares", "Hogares con acceso a boca de tormenta", pct("h_ent_boca_tormenta", "hogares"), "%"),
        ("Hogares", "Hogares con acceso al alumbrado publico", pct("h_ent_alumbrado", "hogares"), "%"),
        ("Hogares", "Hogares con acceso al pavimento", pct("h_ent_pavimento", "hogares"), "%"),
        ("Hogares", "Hogares con acceso al transporte publico (a menos de 300 m)", pct("h_ent_transporte", "hogares"), "%"),
    ]
else:
    IND += [("Hogares", "Hogares con celular con internet", pct("h_celular", "hogares"), "%")]

FUENTE = (f"Elaboracion propia con microdatos INDEC, Censo {ANIO} (REDATAM, pachadotdev/redatam-microdata 2.0.2). "
          "Cartografia: CONICET; calles y referencias: OpenStreetMap." + ((" 2010: censo completo (REDATAM INDEC CPV2010B)." if "completo" in os.environ.get("RADIOS", "") else " 2010: cuestionario ampliado (muestra en la ciudad), expandido.") if ANIO == 2010 else ""))
CMAP = plt.get_cmap("YlOrRd")
GRIS_FUERA, GRIS_SD = to_rgba("#eeeeee"), to_rgba("#9e9e9e")
fmt = lambda x: f"{x:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")


def cortes(v):
    v = v.replace([np.inf, -np.inf], np.nan).dropna()
    if len(v) == 0 or v.max() == v.min():
        return None
    q = np.unique(np.round(np.nanquantile(v, [0, .2, .4, .6, .8, 1]), 1))
    return q if len(q) >= 3 else np.unique(np.linspace(v.min(), v.max(), 5).round(1))


def pagina(pdf, tit, sec, uni, sub, urbano, escala):
    """Una pagina por mapa. En la ciudad, los radios que no son urbanos van en gris claro como contexto."""
    fuera = (~sub.urbano.fillna(False)).to_numpy() if urbano else np.zeros(len(sub), bool)
    base = sub.loc[~fuera, "_v"]
    br = cortes(base)
    if br is None:
        return False
    if not urbano and ER.es_densidad(tit, uni):     # departamento: cortes logaritmicos fijos (ver escala_rural.py)
        v = base.replace([np.inf, -np.inf], np.nan).dropna()
        fac = (sub["_v"] * sub.km2).replace([np.inf, -np.inf], np.nan).sum() / max(sub.pob.sum(), 1)
        inner = [c for c in ER.cortes_densidad(fac) if v.min() < c < v.max()]
        br = np.array([round(v.min(), 1)] + inner + [round(v.max(), 1)])
    n = len(br) - 1
    if n < 1:                     # un solo valor en el area: no hay nada que mostrar
        return False
    col = [CMAP(0.12 + 0.83 * i / max(n - 1, 1)) for i in range(n)]
    clase = np.clip(np.searchsorted(br, sub["_v"], side="right") - 1, 0, n - 1)
    sd = ~np.isfinite(sub["_v"].to_numpy())
    fc = [GRIS_FUERA if f else (GRIS_SD if s else col[c]) for c, s, f in zip(clase, sd, fuera)]
    fig = plt.figure(figsize=(8.3, 11.7))
    ax = fig.add_axes([0.04, 0.08, 0.92, 0.78])
    sub.plot(ax=ax, color=fc, edgecolor="#4d4d4d", linewidth=0.5 if urbano else 0.35)
    if urbano:
        sub[sd & ~fuera].plot(ax=ax, facecolor="none", edgecolor="#4d4d4d", hatch="///", linewidth=0.5)
        x0, y0, x1, y1 = CAJA_URB.bounds
        ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
    else:
        x0, y0, x1, y1 = G.total_bounds
        pad = 0.03 * max(x1 - x0, y1 - y0)
        ax.set_xlim(x0 - pad, x1 + pad); ax.set_ylim(y0 - pad, y1 + pad)
    xa, xb = ax.get_xlim(); ya, yb = ax.get_ylim()
    fondo(ax, "ciudad" if urbano else "departamento", (xa, ya, xb, yb), None if urbano else LIMITE)
    # el limite de los radios vuelve a dibujarse encima, en amarillo como en el estudio original
    sub.boundary.plot(ax=ax, color="#e6c200" if urbano else "#7a6a00", linewidth=0.6 if urbano else (0.12 if M.get("provincia_entera") else 0.3), zorder=9)
    if M.get("provincia_entera") and not urbano:       # limites de los departamentos
        DEPTOS.boundary.plot(ax=ax, color="black", linewidth=0.7, zorder=12)
    if not urbano:
        G.dissolve().boundary.plot(ax=ax, color="black", linewidth=1.0, zorder=10)
        ax.set_xlim(xa, xb); ax.set_ylim(ya, yb)
    ax.set_axis_off()
    if RASTER or (RASTER_DPTO and escala == "departamento"):   # el mapa va como imagen (los textos siguen siendo texto)
        ax.set_rasterization_zorder(11.5)
    fig.suptitle(textwrap.fill(tit, 62) + (f"\n{CIUDAD} - area urbana - Censo {ANIO}" if (urbano and areas.AREA) else f"\n{M['nombre']} - {'por radio censal' if M.get('provincia_entera') else escala} - Censo {ANIO}"), fontsize=14, fontweight="bold", y=0.97)
    hand = [Patch(facecolor=c, edgecolor="#4d4d4d", label=f"{fmt(br[i])} a {fmt(br[i + 1])}") for i, c in enumerate(col)]
    if sd[~fuera].any():
        hand.append(Patch(facecolor=GRIS_SD, edgecolor="#4d4d4d", hatch="///" if urbano else None,
                          label="Sin hogares en la muestra" if (ANIO == 2010 and ("completo" not in os.environ.get("RADIOS", "") or "muestra" in tit)) else "Sin poblacion"))
    if fuera.any():
        hand.append(Patch(facecolor=GRIS_FUERA, edgecolor="#999999", label="Fuera de la ciudad"))
    fig.legend(handles=hand, title=uni, loc="lower center", ncol=min(4, len(hand)), fontsize=9, title_fontsize=10,
               frameon=False, bbox_to_anchor=(0.5, 0.025))
    fig.text(0.04, 0.008, FUENTE + f" Seccion: {sec}.", fontsize=6.5, color="#444444")
    pdf.savefig(fig, dpi=int(os.environ.get("RASTER_DPI", 120)) if (RASTER or (RASTER_DPTO and escala == "departamento")) else "figure"); plt.close(fig)
    return True


hechas = 0
with PdfPages(PDF) as pdf:
    for sec, tit, serie, uni in IND:
        G["_v"] = serie.replace([np.inf, -np.inf], np.nan)
        if G["_v"].fillna(0).abs().sum() == 0:
            print("  sin datos en este censo, se omite:", tit)
            continue
        URB = gpd.clip(G, CAJA_URB)
        URB = URB[URB.geometry.area > 500]
        a = pagina(pdf, tit, sec, uni, URB, True, "radio urbano") if areas.HACER_CIUDAD else 0
        b = pagina(pdf, tit, sec, uni, G, False, "departamento") if (areas.HACER_DPTO and not ER.es_servicio_urbano(tit)) else 0
        hechas += a + b
print("paginas:", hechas, "->", PDF)
G.drop(columns="geometry").to_csv(PDF.replace(".pdf", "_radios.csv"), index=False)
