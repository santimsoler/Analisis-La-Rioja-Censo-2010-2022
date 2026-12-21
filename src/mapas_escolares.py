# -*- coding: utf-8 -*-
"""Mapas de accesibilidad escolar del departamento Goya (lee salida/accesibilidad_escolar.gpkg)."""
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
from matplotlib.lines import Line2D
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capas_osm import fondo
from config import M, SAL, DATA   # municipio elegido (variable de entorno MUNICIPIO)

OUT = SAL
R = gpd.read_file(f"{OUT}/accesibilidad_escolar.gpkg")
E = gpd.read_file(f"{OUT}/accesibilidad_escolar.gpkg", layer="escuelas")
R["no_sec"] = 100 * R.noasis13_17 / R.p13_17.replace(0, np.nan)
R["no_prim"] = 100 * R.noasis6_12 / R.p6_12.replace(0, np.nan)
LIM = R.union_all().buffer(500)
xb = R.total_bounds
pad = 0.03 * (xb[2] - xb[0])
CAJA_D = (xb[0] - pad, xb[1] - pad, xb[2] + pad, xb[3] + pad)
from shapely.geometry import Point as _P
_c = gpd.GeoSeries([_P(*M["centro"])], crs=4326).to_crs(R.crs).iloc[0]            # centro de Goya
_U = R[R.urbano.astype(bool)]                                                      # radios urbanos de la ciudad:
_c = _U.centroid.iloc[int(np.argmin(_U.centroid.distance(_c).to_numpy()))]          # los cercanos al urbano mas
u = _U[_U.centroid.distance(_c) < 5000].total_bounds                                # proximo al centro
pu = 0.06 * max(u[2] - u[0], u[3] - u[1])
import areas
if areas.AREA:                       # area urbana de un municipio
    u = areas.limites(R, 2022)
    pu = 0.06 * max(u[2] - u[0], u[3] - u[1])
CAJA_C = (u[0] - pu, u[1] - pu, u[2] + pu, u[3] + pu)
FUENTE = ("Fuente: INDEC, Censo 2022 (microdatos); Ministerio de Educacion, Padron Oficial de Establecimientos 2026 "
          "y API Georef; red vial y calles OpenStreetMap; construcciones Overture Maps. Distancia por calles y caminos desde cada construccion, promediada por radio.")


def pagina(pdf, tit, sub, col, cortes, etiquetas, cmap, escala, puntos=None, unidad=""):
    if (escala == "ciudad" and not areas.HACER_CIUDAD) or (escala != "ciudad" and not areas.HACER_DPTO):
        return
    caja = CAJA_C if escala == "ciudad" else CAJA_D
    v = R[col]
    k = np.searchsorted(cortes, v.fillna(-1e9).to_numpy(), side="right")
    cm = plt.get_cmap(cmap)
    n = len(cortes) + 1
    colores = [cm(0.12 + 0.85 * i / (n - 1)) for i in range(n)]
    fc = [colores[c] if np.isfinite(x) else (0.8, 0.8, 0.8, 1) for c, x in zip(k, v)]
    fig = plt.figure(figsize=(8.3, 11.7))
    ax = fig.add_axes([0.04, 0.10, 0.92, 0.76])
    R.plot(ax=ax, color=fc, edgecolor="white" if escala == "ciudad" else "#888888", linewidth=0.4, zorder=1)
    ax.set_xlim(caja[0], caja[2]); ax.set_ylim(caja[1], caja[3]); ax.set_aspect("equal"); ax.axis("off")
    fondo(ax, escala, caja, limite=LIM)
    hand = [Patch(facecolor=c, edgecolor="#555", label=e) for c, e in zip(colores, etiquetas)]
    if puntos is not None:
        for (filtro, mk, color, et) in puntos:
            p = E[filtro(E)]
            ax.scatter(p.geometry.x, p.geometry.y, marker=mk, s=38 if escala == "ciudad" else 30, c=color,
                       edgecolors="white", linewidths=0.6, zorder=15)
            hand.append(Line2D([], [], marker=mk, ls="", markerfacecolor=color, markeredgecolor="white", markersize=8, label=et))
    fig.text(0.5, 0.955, tit, ha="center", fontsize=14, fontweight="bold")
    fig.text(0.5, 0.925, sub, ha="center", fontsize=10, color="#444")
    fig.legend(handles=hand, loc="lower center", ncol=min(4, len(hand)), fontsize=8.5, frameon=False,
               bbox_to_anchor=(0.5, 0.045), title=unidad, title_fontsize=9)
    fig.text(0.5, 0.012, FUENTE, ha="center", fontsize=6.3, color="#555", wrap=True)
    pdf.savefig(fig); plt.close(fig)


km = [0.5, 1, 2, 5, 10]
ekm = ["hasta 0,5", "0,5 a 1", "1 a 2", "2 a 5", "5 a 10", "mas de 10"]
pct = [5, 10, 20, 30]
epct = ["menos de 5", "5 a 10", "10 a 20", "20 a 30", "30 o mas"]
SEC = [(lambda d: d.secundario.astype(bool), "^", "#08306b", "Escuela secundaria")]
PRI = [(lambda d: d.primario.astype(bool), "o", "#00441b", "Escuela primaria")]

with PdfPages(f"{OUT}/Atlas_escolar_{M['nombre'].replace(' ', '_')}_2022.pdf") as pdf:
    pagina(pdf, "Distancia a la escuela secundaria mas cercana", f"Departamento {M['nombre']} - por radio censal 2022",
           "km_sec", km, ekm, "OrRd", "departamento", SEC, "km por calles y caminos")
    pagina(pdf, "Jovenes de 13 a 17 anos que no asisten a la escuela", f"Departamento {M['nombre']} - porcentaje por radio censal 2022",
           "no_sec", pct, epct, "Reds", "departamento", SEC, "% de los jovenes de 13 a 17")
    pagina(pdf, "Distancia a la escuela primaria mas cercana", f"Departamento {M['nombre']} - por radio censal 2022",
           "km_prim", km, ekm, "YlGn", "departamento", PRI, "km por calles y caminos")
    pagina(pdf, "Distancia a la escuela secundaria mas cercana", f"Ciudad de {areas.nombre() or M.get('cabecera', M['nombre'])} - por radio censal 2022",
           "km_sec", [0.5, 1, 1.5, 2, 3], ["hasta 0,5", "0,5 a 1", "1 a 1,5", "1,5 a 2", "2 a 3", "mas de 3"], "OrRd", "ciudad", SEC,
           "km por calles")
    pagina(pdf, "Jovenes de 13 a 17 anos que no asisten a la escuela", f"Ciudad de {areas.nombre() or M.get('cabecera', M['nombre'])} - porcentaje por radio censal 2022",
           "no_sec", pct, epct, "Reds", "ciudad", SEC, "% de los jovenes de 13 a 17")
    pagina(pdf, "Distancia a la escuela primaria mas cercana", f"Ciudad de {areas.nombre() or M.get('cabecera', M['nombre'])} - por radio censal 2022",
           "km_prim", [0.25, 0.5, 0.75, 1, 1.5], ["hasta 0,25", "0,25 a 0,5", "0,5 a 0,75", "0,75 a 1", "1 a 1,5", "mas de 1,5"], "YlGn",
           "ciudad", PRI, "km por calles")
    # casa por casa: distancia a la secundaria desde cada construccion
    try:
        C = gpd.read_file(f"{OUT}/accesibilidad_escolar.gpkg", layer="casas")
        for escala, caja, cortes, et, s_ in [("departamento", CAJA_D, km, ekm, 1.2),
                                             ("ciudad", CAJA_C, [0.5, 1, 1.5, 2, 3], ["hasta 0,5", "0,5 a 1", "1 a 1,5", "1,5 a 2", "2 a 3", "mas de 3"], 1.5)]:
            if (escala == "ciudad" and not areas.HACER_CIUDAD) or (escala != "ciudad" and not areas.HACER_DPTO):
                continue
            v = C.d_secundario / 1000
            k = np.searchsorted(cortes, v.fillna(1e9).to_numpy(), side="right")
            cm = plt.get_cmap("OrRd"); n = len(cortes) + 1
            colores = [cm(0.25 + 0.75 * i / (n - 1)) for i in range(n)]
            fig = plt.figure(figsize=(8.3, 11.7))
            ax = fig.add_axes([0.04, 0.10, 0.92, 0.76])
            R.boundary.plot(ax=ax, color="#bbbbbb", linewidth=0.3, zorder=1)
            ax.set_xlim(caja[0], caja[2]); ax.set_ylim(caja[1], caja[3]); ax.set_aspect("equal"); ax.axis("off")
            fondo(ax, escala, caja, limite=LIM)
            ax.scatter(C.geometry.x, C.geometry.y, s=s_, c=[colores[i] for i in k], linewidths=0, zorder=9)
            p = E[E.secundario.astype(bool)]
            ax.scatter(p.geometry.x, p.geometry.y, marker="^", s=45, c="#08306b", edgecolors="white", linewidths=0.6, zorder=15)
            hand = [Patch(facecolor=c, label=e) for c, e in zip(colores, et)] + [
                Line2D([], [], marker="^", ls="", markerfacecolor="#08306b", markeredgecolor="white", markersize=8, label="Escuela secundaria")]
            fig.text(0.5, 0.955, "Distancia a la escuela secundaria desde cada vivienda", ha="center", fontsize=14, fontweight="bold")
            fig.text(0.5, 0.925, f"{'Departamento ' + M['nombre'] if escala == 'departamento' else 'Ciudad de ' + (areas.nombre() or M.get('cabecera', M['nombre']))} - cada punto es una construccion de 20 a 600 m2",
                     ha="center", fontsize=10, color="#444")
            fig.legend(handles=hand, loc="lower center", ncol=4, fontsize=8.5, frameon=False, bbox_to_anchor=(0.5, 0.045),
                       title="km por calles y caminos", title_fontsize=9)
            fig.text(0.5, 0.012, FUENTE.replace("promedio de los puntos de la red de cada radio", "desde cada construccion (Overture Maps)"),
                     ha="center", fontsize=6.3, color="#555", wrap=True)
            pdf.savefig(fig, dpi=200); plt.close(fig)
    except Exception as e:
        print("sin capa de casas:", e)
    # grafico: asistencia segun distancia (va solo con las paginas del departamento)
    if not areas.HACER_DPTO:
        raise SystemExit(0)            # cierra el PDF con lo hecho
    res = pd.read_csv(f"{OUT}/accesibilidad_escolar_resumen.csv")
    fig, axs = plt.subplots(2, 1, figsize=(8.3, 11.7))
    for ax, niv, colr in [(axs[0], "secundario", "#cb181d"), (axs[1], "primario", "#238b45")]:
        t = res[res.nivel == niv]
        b = ax.bar(range(len(t)), t["% no asiste"], color=colr)
        for i, (p, c) in enumerate(zip(t["% no asiste"], t.chicos)):
            if np.isfinite(p) and c >= 20:
                ax.text(i, p + 0.5, f"{p:.1f}%".replace(".", ","), ha="center", fontsize=9)
                ax.text(i, -3.2, f"{int(c):,} chicos".replace(",", "."), ha="center", fontsize=7.5, color="#555")
        ax.set_xticks(range(len(t)), ekm); ax.set_ylim(-5, max(42, t["% no asiste"].max() + 5))
        ax.set_ylabel("% que no asiste"); ax.set_xlabel("km por calles y caminos a la escuela mas cercana")
        ax.set_title(f"{'Jovenes de 13 a 17' if niv == 'secundario' else 'Chicos de 6 a 12'}: no asistencia segun distancia a la escuela {niv}",
                     fontsize=11, fontweight="bold")
        ax.spines[["top", "right"]].set_visible(False); ax.axhline(0, color="black", lw=0.6)
    fig.text(0.5, 0.012, FUENTE, ha="center", fontsize=6.3, color="#555", wrap=True)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    pdf.savefig(fig); plt.close(fig)
print("ok")
