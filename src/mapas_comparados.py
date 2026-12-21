# -*- coding: utf-8 -*-
"""
Mapas comparativos 2010 vs 2022 de Goya, con la misma escala de colores en los dos censos.
Uso: python3 mapas_comparados.py <shp radios 2010 (CONICET)> <shp radios 2022 (CONICET v1.0)> [salida.pdf]
Usa salida/radios2010.csv y salida/radios2022.csv (replica_wisconsin.py).
Los radios cambiaron entre censos: cada ano se dibuja con su propia cartografia; el recuadro de la ciudad es el mismo.
"""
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
from matplotlib.colors import to_rgba
from shapely.geometry import box
from config import M, SAL, DATA, NAC
import areas
import escala_rural as ER
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capas_osm import fondo
CIUDAD = areas.nombre()
COMPLETO = "completo" in os.environ.get("RADIOS2010", "")   # municipio elegido (variable de entorno MUNICIPIO)

SHP10, SHP22 = sys.argv[1], sys.argv[2]
OUT = os.environ.get("OUT", SAL)
PDF = sys.argv[3] if len(sys.argv) > 3 else os.path.join(OUT, f"Mapas_{M['nombre']}_comparados_2010_2022.pdf")
CMAP = plt.get_cmap("YlOrRd")
GRIS_SD, GRIS_FUERA = to_rgba("#9e9e9e"), to_rgba("#eeeeee")


def cargar(anio, shp, cod):
    R = pd.read_csv(os.environ.get(f"RADIOS{anio}", os.path.join(NAC, f"radios{anio}.csv")))
    R = R[R.dpto == M["dpto"]]
    g = gpd.read_file(shp)
    g["radio"] = pd.to_numeric(g[cod], errors="coerce")
    g = g[g.radio // 10000 == M["dpto"]].to_crs(EPSG).dissolve("radio", aggfunc="first").reset_index()
    g["km2"] = g.geometry.area / 1e6
    g["geometry"] = g.geometry.simplify(20)         # 20 m: no se nota en el mapa y el PDF pesa mucho menos
    G = g.merge(R, on="radio", how="left")
    G["urbano"] = (G.h_en_cab if "h_en_cab" in G else G.h_en_goya) / G.hogares >= 0.5
    if "TIPO" in G:
        G["urbano"] = G.urbano & (G.TIPO == "U")

    # radios sin hogares en la muestra (2010): son urbanos si caen dentro de la mancha de los radios urbanos
    _mancha = G[G.urbano].union_all().convex_hull
    _sd = G.hogares.isna() | (G.hogares == 0)
    G.loc[_sd & G.geometry.representative_point().within(_mancha), "urbano"] = True
    if areas.AREA:                       # area urbana de un municipio
        G["urbano"] = areas.mascara(G, anio)
    return G


G = {2010: cargar(2010, SHP10, "COD_2010"), 2022: cargar(2022, SHP22, "LINK")}
CAJA = box(*(areas.limites(G[2022], 2022) if areas.AREA else G[2022][G[2022].urbano].total_bounds)).buffer(150)


def ind(G, anio):
    p = lambda a, b: 100 * G[a] / G[b].replace(0, np.nan)
    nbi = "h_nbi" if anio == 2010 else "h_of_nbi_tot"
    return {
        "Densidad de la poblacion (hab/km2)": G.pob / G.km2,
        "Poblacion de 0 a 14 anos (%)": p("p0_14", "pob"),
        "Poblacion de 60 anos y mas (%)": p("p60m", "pob"),
        "Poblacion con NBI (%)": p("pob_nbi", "pers_hog"),
        "Hogares con NBI (%)": p(nbi, "hogares"),
        "Hogares con hacinamiento critico (%)": p("h_hac", "hogares"),
        "Hogares con condiciones sanitarias inadecuadas (%)": p("h_san", "hogares"),
        "Hogares con vivienda inadecuada (%)": p("h_viv_nbi", "hogares"),
        "Hogares con conexion satisfactoria a agua y cloaca (%)": p("h_incal_sat", "hogares"),
        "Hogares con conexion insuficiente a agua y cloaca (%)": p("h_incal_insuf", "hogares"),
        "Hogares sin agua de red publica (%)": 100 - p("h_proc_red", "hogares"),
        "Hogares sin desague a cloaca (%)": 100 - p("h_des_cloaca", "hogares"),
        "Hogares con computadora (%)": p("h_compu", "hogares"),
        "Poblacion de 20 a 29 anos con secundario completo o mas (%)": p("sec20_29", "p20_29"),
        "Tasa de desocupacion, 14 anos y mas (%)": 100 * G.desoc14m / (G.ocup14m + G.desoc14m),
        "Poblacion de 18 a 64 anos no economicamente activa (%)": p("inac18_64", "p18_64") if "inac18_64" in G else np.nan * G.pob,
        "Poblacion de 25 a 54 anos no economicamente activa, criterio Wisconsin (%)": p("inac25_54", "p25_54"),
    }


I = {a: ind(G[a], a) for a in G}
fmt = lambda x: f"{x:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")

with PdfPages(PDF) as pdf:
    for tit in I[2010]:
        v10, v22 = I[2010][tit].replace([np.inf, -np.inf], np.nan), I[2022][tit].replace([np.inf, -np.inf], np.nan)
        for escala in [e for e in ["ciudad", "departamento"] if (e == "ciudad" and areas.HACER_CIUDAD) or (e == "departamento" and areas.HACER_DPTO)]:
            dpto = escala == "departamento"
            if dpto and ER.es_servicio_urbano(tit):        # servicios de red: solo en las paginas de la ciudad
                continue
            todos = pd.concat([v10, v22]).dropna()
            if dpto and ER.es_densidad(tit):
                inner = [c for c in ER.cortes_densidad(1.0) if todos.min() < c < todos.max()]
                br = np.array([todos.min()] + inner + [todos.max()])
            else:
                # misma escala para los dos censos: quintiles de los radios urbanos (ciudad) o de todos (departamento)
                base = todos if dpto else pd.concat([v10[G[2010].urbano], v22[G[2022].urbano]]).dropna()
                br = np.unique(np.round(np.nanquantile(base, [0, .2, .4, .6, .8, 1]), 1))
                br[0], br[-1] = min(br[0], todos.min()), max(br[-1], todos.max())
            n = len(br) - 1
            col = [CMAP(0.15 + 0.8 * i / max(n - 1, 1)) for i in range(n)]
            fig, axes = plt.subplots(1, 2, figsize=(11.7, 8.3))
            lugar = f"{CIUDAD} - area urbana" if (escala == "ciudad" and CIUDAD) else f"{M['nombre']} - {escala}"
            fig.suptitle(f"{tit}\n{lugar} - Censo 2010 y Censo 2022 (misma escala)", fontsize=13, fontweight="bold")
            for j, anio in enumerate([2010, 2022]):
                Gd = G[anio].copy(); Gd["_v"] = (v10 if anio == 2010 else v22).to_numpy()
                k = np.clip(np.searchsorted(br, Gd._v, side="right") - 1, 0, n - 1)
                sd = ~np.isfinite(Gd._v.to_numpy())
                Gd["_c"] = [GRIS_SD if s_ else col[c] for c, s_ in zip(k, sd)]
                ax = axes[j]
                if escala == "ciudad":
                    U = gpd.clip(Gd, CAJA)
                    U = U[U.geometry.area > 500].copy()
                    U["_c"] = [c if u else GRIS_FUERA for c, u in zip(U._c, U.urbano.fillna(False))]
                    U.plot(ax=ax, color=list(U._c), edgecolor="#4d4d4d", linewidth=0.4)
                    U[(~np.isfinite(U._v)) & U.urbano.fillna(False)].plot(ax=ax, facecolor="none", edgecolor="#4d4d4d", hatch="///", linewidth=0.4)
                    x0, y0, x1, y1 = CAJA.bounds; ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
                    try:                                          # calles, agua y referencias
                        fondo(ax, "ciudad", (x0, y0, x1, y1))
                    except Exception as e_:
                        print("  sin fondo:", type(e_).__name__)
                    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
                else:
                    Gd.plot(ax=ax, color=list(Gd._c), edgecolor="#4d4d4d", linewidth=0.25)
                    x0, y0, x1, y1 = G[2022].total_bounds; pad = 0.03 * max(x1 - x0, y1 - y0)
                    ax.set_xlim(x0 - pad, x1 + pad); ax.set_ylim(y0 - pad, y1 + pad)
                    try:                                          # rios, rutas y localidades
                        fondo(ax, "departamento", (x0 - pad, y0 - pad, x1 + pad, y1 + pad), G[2022].union_all().buffer(500))
                    except Exception as e_:
                        print("  sin fondo:", type(e_).__name__)
                    G[2022].dissolve().boundary.plot(ax=ax, color="black", linewidth=0.9, zorder=10)
                    ax.set_xlim(x0 - pad, x1 + pad); ax.set_ylim(y0 - pad, y1 + pad); ax.set_aspect("equal")
                ax.set_title(str(anio), fontsize=12, fontweight="bold")
                ax.set_axis_off()
            hand = [Patch(facecolor=c, edgecolor="#4d4d4d", label=f"{fmt(br[i])} a {fmt(br[i + 1])}") for i, c in enumerate(col)]
            hand.append(Patch(facecolor=GRIS_SD, edgecolor="#4d4d4d", hatch="///",
                              label="Sin poblacion" if COMPLETO else "2010: radio sin hogares en la muestra"))
            if escala == "ciudad":
                hand.append(Patch(facecolor=GRIS_FUERA, edgecolor="#999999", label="Fuera de la ciudad"))
            uni = tit[tit.rfind("(") + 1:tit.rfind(")")] if "(" in tit else ""
            uni = {"%": "Porcentaje (%)", "hab/km2": "Habitantes por km2"}.get(uni, uni)
            fig.legend(handles=hand, loc="lower center", ncol=4, fontsize=9, frameon=False, bbox_to_anchor=(0.5, 0.03),
                       title=uni, title_fontsize=10)
            fig.text(0.01, 0.008, "Elaboracion propia con microdatos INDEC, censos 2010 (" +
                     ("censo completo, REDATAM CPV2010B" if COMPLETO else "cuestionario ampliado, expandido") + ") y "
                     "2022 (REDATAM, pachadotdev/redatam-microdata 2.0.2). Cartografia: CONICET. "
                     "NBI 2022: indicador de INDEC.", fontsize=6.5, color="#444444")
            fig.subplots_adjust(left=0.02, right=0.98, top=0.88, bottom=0.12, wspace=0.03)
            rast = os.environ.get("RASTER_DPTO") == "1" and escala == "departamento"
            if rast:                   # departamento (zona rural) como imagen; la ciudad en vectores
                for a_ in axes:
                    a_.set_rasterization_zorder(11.5)
            pdf.savefig(fig, dpi=120 if rast else "figure"); plt.close(fig)
print("mapas comparados:", len(I[2010]), "->", PDF)
