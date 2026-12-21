# -*- coding: utf-8 -*-
"""Riesgo hidrico y expansion urbana de cada area urbana.

Riesgo hidrico (exposicion de las construcciones, no un modelo hidraulico):
- Agua: frecuencia con que el lugar estuvo bajo agua entre 1984 y 2021 (JRC Global Surface Water, 30 m).
  "Alguna vez bajo agua" = frecuencia mayor a 0.
- Relieve: altura sobre el nivel del agua de referencia = altura del terreno (Copernicus DEM, 30 m) menos la altura
  tipica (mediana) de los pixeles con agua permanente (frecuencia de 75% o mas) cerca de la ciudad. El DEM es un
  modelo de superficie: incluye techos y arboles, asi que en el centro las alturas estan algo sobreestimadas.
  "Baja" = menos de 5 m sobre ese nivel (el error vertical del DEM es de 2 a 4 m).
- Expuesta = alguna vez bajo agua o baja. Para cada radio: % de las construcciones expuestas (Overture), cruzado
  con el NBI 2022.
Expansion urbana: superficie construida 2010 y 2020 (JRC GHSL, 100 m). Celda urbanizada = 10% o mas de su
superficie construida (1.000 m2). Se mide cuanto crecio la mancha y se compara con la poblacion y las viviendas.

Uso: python src/riesgo_expansion.py
Salidas: atlas/<departamento>/Riesgo_hidrico_y_expansion_<Departamento>.pdf,
         salidas/provincias/<prov>/Riesgo_hidrico_radios_2022.csv, Riesgo_y_expansion_areas.csv
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, sys, warnings
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.warp import transform as rtransform
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.colors import ListedColormap
from matplotlib.backends.backend_pdf import PdfPages
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import areas
from config import MUNICIPIOS
from capas_osm import fondo
warnings.filterwarnings("ignore")

CRS = CRS
SAT = f"data/provincias/{PROV}/satelite"
NOMDPTO = {v["dpto"]: (k, v["nombre"]) for k, v in MUNICIPIOS.items() if not v.get("provincia_entera") and v.get("prov") == PROV}
AU = areas.tabla()
AU = AU[AU.mapa]
F = pd.read_csv(f"salidas/provincias/{PROV}/Fichas_municipales_2010_2022.csv") if os.path.exists(f"salidas/provincias/{PROV}/Fichas_municipales_2010_2022.csv") else None


def muestrear(tif, xs, ys, crs_pts=CRS):
    with rasterio.open(tif) as r:
        x, y = rtransform(crs_pts, r.crs, list(xs), list(ys))
        v = np.array([a[0] for a in r.sample(zip(x, y))], dtype=float)
        if r.nodata is not None:
            v[v == r.nodata] = np.nan
    return v


filas, todos = [], []
for d, grupo in AU.groupby("dpto"):
    slug, nom = NOMDPTO[d]
    gp = f"salidas/{slug}/accesibilidad_escolar.gpkg"
    if not os.path.exists(gp):
        continue
    R = gpd.read_file(gp, layer="accesibilidad_escolar").to_crs(CRS)
    C = gpd.read_file(gp, layer="casas").to_crs(CRS)
    paginas = []
    for _, a in grupo.sort_values("pob", ascending=False).iterrows():
        cod = int(a.codloc)
        fdem, fagua = f"{SAT}/dem/dem_{cod}.tif", f"{SAT}/agua/agua_{cod}.tif"
        f10, f20 = f"{SAT}/construido/construido2010_{cod}.tif", f"{SAT}/construido/construido2020_{cod}.tif"
        if not all(os.path.exists(x) for x in [fdem, fagua, f10, f20]):
            print("  faltan rasteres:", a.localidad); continue
        areas.AREA = cod; areas.radios_2022.cache_clear(); areas.poligono.cache_clear()
        g = R[R.radio.isin(areas.radios_2022())].copy()
        c = C[C.radio.isin(g.radio)].copy()
        if g.empty or c.empty:
            continue
        # ----- nivel del agua de referencia: mediana del terreno donde hay agua casi siempre (cerca de la ciudad)
        with rasterio.open(fagua) as ra, rasterio.open(fdem) as rd:
            occ = ra.read(1).astype(float)
            # se lleva el DEM a la grilla del agua por muestreo de los centros de pixel
            rr, cc = np.where(occ >= 75)
            if len(rr) > 20:
                xs, ys = rasterio.transform.xy(ra.transform, rr, cc)
                zs = np.array([v[0] for v in rd.sample(zip(xs, ys))], dtype=float)
                zs = zs[(zs > 0)]
                nivel = float(np.nanmedian(zs)) if len(zs) else np.nan
            else:
                nivel = np.nan
        c["agua"] = muestrear(fagua, c.geometry.x, c.geometry.y)
        z = muestrear(fdem, c.geometry.x, c.geometry.y)
        z[z <= 0] = np.nan
        c["altura"] = z - nivel if np.isfinite(nivel) else np.nan
        c["alguna_vez_agua"] = c.agua > 0
        c["baja"] = c.altura < 5
        c["expuesta"] = c.alguna_vez_agua | c.baja.fillna(False)
        e = c.groupby("radio").agg(n=("expuesta", "size"), exp=("expuesta", "sum"), agua=("alguna_vez_agua", "sum"),
                                    baja=("baja", "sum"), alt=("altura", "median"))
        g = g.merge(e, left_on="radio", right_index=True, how="left")
        g["pct_expuesta"] = 100 * g.exp / g.n
        g["localidad"] = a.localidad; g["dpto"] = d
        nbi_c = 100 * g.h_of_nbi_tot.sum() / g.hogares.sum()
        alto = (g.pct_nbi >= max(1.5 * nbi_c, 10)) & (g.hogares >= 20)
        g["nbi_alto_expuesto"] = alto & (g.pct_expuesta >= 25)
        g["alt_media"] = g.alt
        todos.append(g.drop(columns="geometry"))
        # ----- expansion urbana (GHSL)
        with rasterio.open(f10) as r10, rasterio.open(f20) as r20:
            b10, b20 = r10.read(1).astype(float), r20.read(1).astype(float)
            b10[b10 == r10.nodata] = np.nan; b20[b20 == r20.nodata] = np.nan
            tr, crs_g = r20.transform, r20.crs
        # solo las celdas dentro de 1 km de la mancha urbana 2022
        pol = areas.poligono(CRS).buffer(1000)
        rr, cc = np.indices(b20.shape)
        xs, ys = rasterio.transform.xy(tr, rr.ravel(), cc.ravel())
        px, py = rtransform(crs_g, CRS, list(xs), list(ys))
        dentro = gpd.GeoSeries(gpd.points_from_xy(px, py), crs=CRS).within(pol).to_numpy().reshape(b20.shape)
        u10, u20 = (b10 >= 1000) & dentro, (b20 >= 1000) & dentro
        km10, km20 = u10.sum() * 0.01, u20.sum() * 0.01
        cons10, cons20 = np.nansum(np.where(dentro, b10, 0)) / 1e6, np.nansum(np.where(dentro, b20, 0)) / 1e6
        pob = viv = (np.nan, np.nan)
        if F is not None:
            fm = F[(F.municipio == a.municipio) & (F.area_urbana == a.localidad)]
        r = dict(dpto=d, localidad=a.localidad, nivel_agua_m=round(nivel, 1) if np.isfinite(nivel) else np.nan,
                 construcciones=len(c), pct_alguna_vez_agua=100 * c.alguna_vez_agua.mean(), pct_bajas=100 * c.baja.mean(),
                 pct_expuestas=100 * c.expuesta.mean(),
                 hogares_nbi_en_radios_nbi_alto_expuestos=float(g.h_of_nbi_tot[g.nbi_alto_expuesto].sum()),
                 mancha_km2_2010=km10, mancha_km2_2020=km20, crec_mancha_pct=100 * (km20 / km10 - 1) if km10 else np.nan,
                 sup_construida_km2_2010=cons10, sup_construida_km2_2020=cons20,
                 crec_construido_pct=100 * (cons20 / cons10 - 1) if cons10 else np.nan)
        filas.append(r)
        paginas.append((a, g, c, r, (b10, b20, u10, u20, tr, crs_g, dentro)))
    if not paginas:
        continue
    with PdfPages(f"atlas/{slug}/Riesgo_hidrico_y_expansion_{nom.replace(' ', '_')}.pdf") as pdf:
        for a, g, c, r, (b10, b20, u10, u20, tr, crs_g, dentro) in paginas:
            x0, y0, x1, y1 = g[g.geometry.area < 3e6].total_bounds if (g.geometry.area < 3e6).any() else g.total_bounds
            pad = 500; caja = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
            # --- pagina 1: exposicion hidrica por radio
            fig = plt.figure(figsize=(8.27, 11.69))
            ax = fig.add_axes([0.04, 0.12, 0.92, 0.78])
            br = [-1e9, 3, 5, 8, 12, 1e9]
            etq = ["menos de 3 m", "3 a 5 m", "5 a 8 m", "8 a 12 m", "mas de 12 m"]
            cols = ["#08306b", "#4292c6", "#c6dbef", "#f6e8c3", "#bf812d"]
            k = np.clip(np.searchsorted(br, g.alt_media.fillna(1e8), side="right") - 1, 0, 4)
            g.plot(ax=ax, color=[cols[i] if np.isfinite(v) else "#eeeeee" for i, v in zip(k, g.alt_media)],
                   edgecolor="#777", linewidth=0.3, zorder=2)
            g[g.nbi_alto_expuesto].boundary.plot(ax=ax, color="#d7301f", linewidth=2.0, zorder=11)
            try:
                fondo(ax, "ciudad", caja)
            except Exception:
                pass
            ax.set_xlim(caja[0], caja[2]); ax.set_ylim(caja[1], caja[3]); ax.set_aspect("equal"); ax.set_axis_off()
            fig.text(0.05, 0.955, f"{a.localidad}: altura sobre el nivel del agua y exposicion", fontsize=14, weight="bold")
            nv = f"{r['nivel_agua_m']:.0f} m" if np.isfinite(r["nivel_agua_m"]) else "sin dato"
            fig.text(0.05, 0.925, "\n".join(__import__("textwrap").wrap(
                f"Altura mediana de las construcciones de cada radio sobre el nivel del agua permanente cercana ({nv} sobre el mar). "
                f"{r['pct_bajas']:.0f}% de las construcciones esta a menos de 5 m y {r['pct_alguna_vez_agua']:.1f}% estuvo bajo agua "
                f"alguna vez entre 1984 y 2021. Rojo: radios con NBI alto y 25% o mas de construcciones bajas o que estuvieron bajo agua.", 150)),
                fontsize=7.6, color="#444", va="top")
            hand = [Patch(color=cc_, label=etq[i]) for i, cc_ in enumerate(cols)]
            hand.append(Patch(facecolor="none", edgecolor="#d7301f", linewidth=2, label="NBI alto y expuesto"))
            fig.legend(handles=hand, loc="lower center", ncol=3, fontsize=8, frameon=False, bbox_to_anchor=(0.5, 0.055))
            fig.text(0.05, 0.035, "\n".join(__import__("textwrap").wrap("Altura relativa, no prediccion de inundaciones: el DEM tiene 2 a 4 m de error e incluye techos y arboles. "
                     "Agua: JRC Global Surface Water 1984-2021; relieve: Copernicus DEM 30 m (modelo de superficie); construcciones: Overture Maps; "
                     "NBI: censo 2022 (INDEC).", 170)), fontsize=6.2, color="#666", va="top")
            pdf.savefig(fig); plt.close(fig)
            # --- pagina 2: expansion urbana 2010-2020
            fig = plt.figure(figsize=(8.27, 11.69))
            ax = fig.add_axes([0.04, 0.12, 0.92, 0.78])
            cat = np.zeros(b20.shape)
            cat[u10] = 1; cat[u20 & ~u10] = 2
            cat[~dentro] = 0
            (xa, ya), (xb, yb) = [rtransform(crs_g, CRS, [p[0]], [p[1]]) for p in
                                  [rasterio.transform.xy(tr, b20.shape[0] - 1, 0, offset="ll"), rasterio.transform.xy(tr, 0, b20.shape[1] - 1, offset="ur")]]
            ax.imshow(np.ma.masked_equal(cat, 0), cmap=ListedColormap(["#9e9e9e", "#e6550d"]), vmin=1, vmax=2,
                      extent=(xa[0], xb[0], ya[0], yb[0]), interpolation="nearest", zorder=2, alpha=0.85)
            g.boundary.plot(ax=ax, color="#444", linewidth=0.4, zorder=3)
            try:
                fondo(ax, "ciudad", caja)
            except Exception:
                pass
            ax.set_xlim(caja[0], caja[2]); ax.set_ylim(caja[1], caja[3]); ax.set_aspect("equal"); ax.set_axis_off()
            fig.text(0.05, 0.955, f"{a.localidad}: crecimiento de la mancha urbana 2010-2020", fontsize=14, weight="bold")
            txt = (f"Mancha urbana (celdas de 1 ha con 10% o mas construido): {r['mancha_km2_2010']:.1f} km2 en 2010 y "
                   f"{r['mancha_km2_2020']:.1f} km2 en 2020 ({r['crec_mancha_pct']:+.0f}%). Superficie construida: "
                   f"{r['crec_construido_pct']:+.0f}%.")
            fig.text(0.05, 0.933, txt, fontsize=8, color="#444")
            fig.legend(handles=[Patch(color="#9e9e9e", label="urbanizado en 2010"), Patch(color="#e6550d", label="nuevo entre 2010 y 2020")],
                       loc="lower center", ncol=2, fontsize=9, frameon=False, bbox_to_anchor=(0.5, 0.045))
            fig.text(0.05, 0.02, "Fuente: JRC GHSL GHS-BUILT-S R2023A (100 m), radios 2022 (INDEC). Se mide hasta 1 km alrededor de los radios del area urbana.",
                     fontsize=6.2, color="#666")
            pdf.savefig(fig); plt.close(fig)
    print(nom, "listo", flush=True)

pd.concat(todos).round(3).to_csv(f"salidas/provincias/{PROV}/Riesgo_hidrico_radios_2022.csv", index=False)
T = pd.DataFrame(filas)
T.round(2).to_csv(f"salidas/provincias/{PROV}/Riesgo_y_expansion_areas.csv", index=False)
print(T[["localidad", "nivel_agua_m", "pct_alguna_vez_agua", "pct_bajas", "pct_expuestas",
         "hogares_nbi_en_radios_nbi_alto_expuestos", "mancha_km2_2010", "mancha_km2_2020", "crec_mancha_pct"]]
      .sort_values("pct_expuestas", ascending=False).round(1).to_string(index=False))
