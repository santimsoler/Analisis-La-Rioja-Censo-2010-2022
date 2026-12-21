# -*- coding: utf-8 -*-
"""
Atlas con la metodologia exacta de "Mapas y Estadisticas de Goya" (Municipalidad de Goya y Univ. de Wisconsin, 2015):
- departamento por FRACCION censal; ciudad por RADIO, salvo los porcentajes de NBI (por fraccion), como en el estudio;
- los mismos cortes de clase de cada leyenda del estudio (leidos del PDF);
- calles, rio, rutas y nombres de OpenStreetMap.

Uso:
  python3 mapas_wisconsin.py 2010 <radios.csv> <shp radios 2010> <salida.pdf>
  python3 mapas_wisconsin.py 2022 <radios2022.csv> <shp radios 2010> <salida.pdf> <shp radios 2022>
Con 2022 los datos se llevan a la geografia de 2010 (cada radio 2022 se asigna al radio 2010 con el que mas se
superpone), asi los mapas se comparan pagina por pagina con el estudio original.
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os
import sys
import textwrap
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Patch
from shapely.geometry import box

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capas_osm import fondo
from config import M, SAL, DATA, NAC   # municipio elegido (variable de entorno MUNICIPIO)

ANIO, ARCH, SHP10, PDF = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
SHP22 = sys.argv[5] if len(sys.argv) > 5 else None

# ---------------------------------------------------------------- geografia 2010
g = gpd.read_file(SHP10)
g = g[g.COD_2010.str.startswith(str(M["dpto"]))].to_crs(EPSG)
g["radio"] = pd.to_numeric(g.COD_2010)
G10 = g.dissolve("radio").reset_index()[["radio", "geometry"]]
G10["geometry"] = G10.geometry.simplify(float(os.environ.get("SIMPLIFICAR", "3")))   # metros: no se nota y el PDF pesa menos
G10["frac"] = G10.radio // 100

# ---------------------------------------------------------------- datos por radio (en la geografia 2010)
R = pd.read_csv(ARCH)
R = R[R.radio.astype(str).str.startswith(str(M["dpto"]))].copy()
if ANIO == 2022:
    # NBI oficial del INDEC 2022
    for a, b in [("h_nbi", "h_of_nbi_tot"), ("h_viv_nbi", "h_of_nbi_viv"), ("h_san", "h_of_nbi_san"),
                 ("h_hac", "h_of_nbi_hac"), ("h_esc", "h_of_nbi_esc"), ("h_sub", "h_of_nbi_sub")]:
        if b in R:
            R[a] = R[b]
    g22 = gpd.read_file(SHP22)
    g22 = g22[g22.LINK.astype(str).str.startswith(str(M["dpto"]))].to_crs(EPSG)
    g22["radio"] = pd.to_numeric(g22.LINK)
    g22 = g22.dissolve("radio").reset_index()[["radio", "geometry"]]
    inter = gpd.overlay(g22.rename(columns={"radio": "r22"}), G10[["radio", "geometry"]].rename(columns={"radio": "r10"}),
                        how="intersection", keep_geom_type=True)
    inter["a"] = inter.area
    asign = inter.sort_values("a").groupby("r22").tail(1).set_index("r22").r10
    print("radios 2022 asignados a radios 2010:", len(asign), "de", len(g22))
    R["radio"] = R.radio.map(asign)
    R = R.dropna(subset=["radio"])
    R["radio"] = R.radio.astype(int)
num = [c for c in R.columns if c not in ("radio", "dpto", "prov") and pd.api.types.is_numeric_dtype(R[c])]
R = R.groupby("radio")[num].sum().reset_index()
RAD = G10.merge(R, on="radio", how="left")
RAD["km2"] = RAD.area / 1e6
FRA = G10.dissolve("frac").reset_index()[["frac", "geometry"]].merge(
    R.assign(frac=R.radio // 100).drop(columns="radio").groupby("frac").sum().reset_index(), on="frac", how="left")
FRA["km2"] = FRA.area / 1e6

CIUDAD_FR = M.get("fracciones_ciudad_2010")
if not CIUDAD_FR:   # resto de los departamentos: fracciones 2010 con radios mayormente en la cabecera
    _m = pd.read_csv(os.path.join(NAC, "radios2010.csv"))
    _m = _m[_m.radio.astype(str).str.startswith(str(M["dpto"])) & (_m.hogares > 0)]
    _urb = _m[_m.h_en_cab / _m.hogares >= 0.5].radio
    CIUDAD_FR = sorted((_urb // 100).unique().tolist())
    CIUDAD_RAD = set(_urb)
# paginas del departamento (zona rural) como imagen comprimida; las de la ciudad quedan en vectores (nitidas)
RASTER_DPTO = os.environ.get("RASTER_DPTO", "") == "1"
RASTER_CIUDAD = int(os.environ.get("RASTER_CIUDAD", 0))   # dpi de la imagen de la ciudad (0: todo en vectores)
# cuadro de la ciudad: los radios de la cabecera (en Goya, sus fracciones urbanas, como en el estudio)
# (sin los radios grandes de borde, que tienen la mayoria de sus hogares en la ciudad pero se extienden por el campo)
x0, y0, x1, y1 = (RAD[RAD.radio.isin(CIUDAD_RAD) & (RAD.km2 < 3)].total_bounds if "CIUDAD_RAD" in globals()
                  else FRA[FRA.frac.isin(CIUDAD_FR)].total_bounds)
import areas
import escala_rural as ER
CIUDAD = areas.nombre()
if areas.AREA:                       # area urbana de un municipio: el cuadro son sus radios
    x0, y0, x1, y1 = areas.limites(RAD, 2010)   # el atlas comparable usa la geometria 2010 en los dos censos
pad = 0.06 * max(x1 - x0, y1 - y0)
CAJA = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
LIMITE = FRA.union_all().buffer(500)


def ser(D, expr):
    """Evalua el indicador sobre la tabla D (radios o fracciones); NaN si falta una columna."""
    try:
        with np.errstate(divide="ignore", invalid="ignore"):
            v = expr(D)
        return pd.Series(v, index=D.index).replace([np.inf, -np.inf], np.nan)
    except (KeyError, AttributeError):
        return pd.Series(np.nan, index=D.index)


p = lambda a, b: (lambda D: 100 * D[a] / D[b].replace(0, np.nan))
d = lambda a: (lambda D: D[a] / D.km2)
tasa = lambda des, oc: (lambda D: 100 * D[des] / (D[oc] + D[des]).replace(0, np.nan))

# (seccion, titulo del estudio, indicador, unidad de medida, cortes ciudad, cortes departamento, ciudad por fraccion?)
IND = [
    ("Poblacion", "Poblacion total: densidad", d("pob"), "hab/km2", [1000, 3500, 5000, 8000], [5, 15, 30, 40], False),
    ("Poblacion", "Poblacion de 0 a 14 anos: porcentaje", p("p0_14", "pob"), "%", [20, 30, 40], [20, 30, 40], False),
    ("Poblacion", "Poblacion de 0 a 14 anos: densidad", d("p0_14"), "hab/km2", [250, 800, 1500, 3000], [3, 10, 15], False),
    ("Poblacion", "Poblacion de 60 anos y mas: porcentaje", p("p60m", "pob"), "%", [10, 15, 20], [10, 15, 20], False),
    ("Poblacion", "Poblacion de 60 anos y mas: densidad", d("p60m"), "hab/km2", [100, 400, 750, 1000], [0.5, 2.5, 5], False),
    ("Educacion", "Tasa de analfabetismo", p("analf10m", "p10m"), "%", [2.5, 5, 10], [5, 10, 20], False),
    ("Educacion", "Poblacion de 20 a 29 anos que finalizo el nivel secundario", p("secsolo20_29", "p20_29"), "%", [10, 20, 30], [10, 20, 30], False),
    ("Educacion", "Poblacion de 5 a 9 anos que asiste a un establecimiento educativo", p("asis5_9", "p5_9"), "%", [70, 90, 95], [70, 80, 90], False),
    ("Educacion", "Poblacion de 10 a 14 anos que asiste a un establecimiento educativo", p("asis10_14", "p10_14"), "%", [85, 90, 95], [75, 85, 90], False),
    ("Educacion", "Poblacion de 5 a 14 anos que asiste a un establecimiento educativo", p("asis5_14", "p5_14"), "%", [70, 85, 95], [70, 85, 95], False),
    ("Educacion", "Poblacion de 3 anos y mas que utiliza computadora", p("usacomp3m", "p3m"), "%", [15, 30, 45, 60], [10, 25, 40], False),
    ("NBI", "Poblacion con Necesidades Basicas Insatisfechas (NBI)", p("pob_nbi", "pers_hog"), "%", [12, 20, 30, 40], [15, 25, 35, 50], True),
    ("NBI", "Poblacion con NBI: densidad", d("pob_nbi"), "hab/km2", [2, 10, 370], [1, 3, 10, 370], False),
    ("NBI", "Hogares con Necesidades Basicas Insatisfechas (NBI)", p("h_nbi", "hogares"), "%", [5, 10, 15, 20], [10, 20, 30, 40], True),
    ("NBI", "Hogares con NBI: densidad", d("h_nbi"), "hogares/km2", [5, 50, 100], [0.2, 0.4, 1.2, 80], False),
    ("NBI", "Poblacion de 0 a 14 anos con NBI", p("p0_14_nbi", "p0_14"), "%", [20, 30, 40, 50], [20, 35, 45, 55], True),
    ("NBI", "Poblacion de 0 a 14 anos con NBI: densidad", d("p0_14_nbi"), "hab/km2", [2.5, 100, 200, 350], [0.55, 1.5, 2.5, 150], False),
    ("NBI", "Hogares con hacinamiento", p("h_hac", "hogares"), "%", [5, 10, 15], [5, 15, 25], False),
    ("NBI", "Hogares con condiciones sanitarias inadecuadas", p("h_san", "hogares"), "%", [2.5, 5, 10], [2.5, 5, 15, 25], False),
    ("NBI", "Hogares con capacidad de subsistencia inadecuada", p("h_sub", "hogares"), "%", [1.5, 4, 10], [1.5, 5, 10], False),
    ("NBI", "Hogares con vivienda inadecuada", p("h_viv_nbi", "hogares"), "%", [1.5, 5, 10], [2, 5, 10], False),
    ("Desocupacion", "Tasa de desocupacion de la poblacion de 14 anos y mas", tasa("desoc14m", "ocup14m"), "%", [1.75, 5, 10, 15], [1.75, 5, 10, 15], False),
    ("Desocupacion", "Tasa de desocupacion de varones de 14 anos y mas", tasa("vdesoc14m", "vocup14m"), "%", [5, 10, 15], [5, 10, 15], False),
    ("Desocupacion", "Tasa de desocupacion de mujeres de 14 anos y mas", tasa("mdesoc14m", "mocup14m"), "%", [5, 10, 15], [5, 10, 15], False),
    ("Desocupacion", "Tasa de desocupacion de la poblacion de 30 a 34 anos", tasa("desoc30_34", "ocup30_34"), "%", [2.5, 5, 10], [2.5, 5, 10], False),
    ("Desocupacion", "Tasa de desocupacion de la poblacion de 25 a 29 anos", tasa("desoc25_29", "ocup25_29"), "%", [5, 10, 15, 20], [5, 10, 15, 20], False),
    ("Desocupacion", "Tasa de desocupacion de la poblacion de 20 a 24 anos", tasa("desoc20_24", "ocup20_24"), "%", [5, 10, 15, 20], [5, 10, 15, 20], False),
    ("Desocupacion", "Poblacion de 25 a 54 anos no economicamente activa: porcentaje (sobre la poblacion total, como en el estudio)", p("inac25_54", "pob"), "%", [5, 10, 15], [5, 10, 15, 20], False),
    ("Desocupacion", "Poblacion de 25 a 54 anos no economicamente activa: densidad", d("inac25_54"), "hab/km2", [170, 470, 850], [170, 470, 850], False),
    ("Desocupacion", "Mujeres de 25 a 54 anos no economicamente activas: densidad", d("minac25_54"), "hab/km2", [100, 250, 500, 800], "no", False),
    ("Desocupacion", "Varones de 25 a 54 anos no economicamente activos: densidad", d("vinac25_54"), "hab/km2", [15, 45, 90], "no", False),
    ("Hogares", "Viviendas con 2 o mas hogares", p("viv_2mas_hog", "viviendas"), "%", [5, 10, 20], [2.5, 8, 20], False),
    ("Hogares", "Promedio de personas por hogar", lambda D: D.pers_hog / D.hogares.replace(0, np.nan), "personas", [3, 3.75, 4.5], [3, 3.75, 4.5], False),
    ("Hogares", "Hogares con conexion SATISFACTORIA a servicios basicos (agua y desague)", p("h_incal_sat", "hogares"), "%", [10, 30, 55, 85], [25, 30], False),
    ("Hogares", "Hogares con conexion SATISFACTORIA: densidad", d("h_incal_sat"), "hogares/km2", [250, 700, 1400], "no", False),
    ("Hogares", "Hogares con conexion INSUFICIENTE a servicios basicos (agua y desague)", p("h_incal_insuf", "hogares"), "%", [10, 25, 50, 75], [25, 70], False),
    ("Hogares", "Hogares con conexion INSUFICIENTE: densidad", d("h_incal_insuf"), "hogares/km2", [75, 215, 450, 800], "no", False),
    ("Hogares", "Hogares sin acceso al agua por red publica", lambda D: 100 - 100 * D.h_proc_red / D.hogares.replace(0, np.nan), "%", [5, 10], [20, 60, 80], False),
    ("Hogares", "Hogares con agua de pozo, transporte por cisterna, lluvia o laguna",
     lambda D: 100 * (D.h_proc_pozo + D.h_proc_otra) / D.hogares.replace(0, np.nan), "%", [3, 10, 20, 45], [7, 20, 45], False),
    ("Hogares", "Hogares con agua que proviene de bomba (a motor o manual)",
     lambda D: 100 * (D.h_proc_bomba_motor + D.h_proc_bomba_manual) / D.hogares.replace(0, np.nan), "%", [15, 45, 85], [15, 45, 85], False),
    ("Hogares", "Hogares sin disponibilidad de desague a red publica (cloaca)",
     lambda D: 100 - 100 * D.h_des_cloaca / D.hogares.replace(0, np.nan), "%", [25, 50, 75], [35, 70, 85], False),
    ("Hogares", "Hogares con acceso al agua fuera de la vivienda pero dentro del terreno", p("h_agua_terreno", "hogares"), "%", [15, 40, 70], [15, 40, 70], False),
    ("Hogares", "Hogares con acceso al agua fuera de la vivienda y fuera del terreno", p("h_agua_fuera", "hogares"), "%", [10, 25, 50], [10, 25, 50], False),
    ("Hogares", "Hogares con heladera", p("h_heladera", "hogares"), "%", [60, 70, 80, 90], [60, 70, 80, 90], False),
    ("Hogares", "Hogares con computadora", p("h_compu", "hogares"), "%", [5, 15, 30, 45], [5, 15, 30, 45], False),
    ("Hogares", "Hogares con telefono celular", p("h_celular", "hogares"), "%", [60, 70, 80, 90], [60, 75, 90], False),
    ("Hogares", "Hogares con acceso a recoleccion de residuos en el segmento", p("h_ent_recoleccion", "hogares"), "%", [30, 75, 90], [30, 75, 90], False),
    ("Hogares", "Hogares sin acceso a recoleccion de residuos: densidad",
     lambda D: (D.hogares - D.h_ent_recoleccion) / D.km2, "hogares/km2", [10, 65, 140, 300], "no", False),
    ("Hogares", "Hogares con acceso a boca de tormenta en el segmento", p("h_ent_boca_tormenta", "hogares"), "%", [15, 35, 60, 80], [15, 35, 60, 80], False),
    ("Hogares", "Hogares con acceso al alumbrado publico en el segmento", p("h_ent_alumbrado", "hogares"), "%", [15, 40, 65, 90], [15, 40, 65, 85], False),
    ("Hogares", "Hogares con acceso al pavimento en el segmento", p("h_ent_pavimento", "hogares"), "%", [10, 30, 50, 75], [15, 30, 50, 75], False),
    ("Hogares", "Hogares con acceso al transporte publico en el segmento", p("h_ent_transporte", "hogares"), "%", [15, 40, 60, 85], [15, 40, 60, 85], False),
]
PALETA = {"Poblacion": "Purples", "Educacion": "Oranges", "NBI": "BuPu", "Desocupacion": "Reds", "Hogares": "YlGnBu"}
fmt = lambda x: f"{x:,.2f}".rstrip("0").rstrip(".").replace(",", "X").replace(".", ",").replace("X", ".")
FUENTE = ("Metodologia: Sullivan y Equipo SIG de Goya (2015). Datos: INDEC, " +
          ("Censo 2010 completo (REDATAM CPV2010B)." if ANIO == 2010 else
           "Censo 2022 (REDATAM, pachadotdev 2.0.2), llevado a los radios y fracciones de 2010.") +
          " Cartografia CONICET; calles OpenStreetMap.")


def pagina(pdf, sec, tit, v, D, cortes, uni, ciudad, por_fraccion):
    if v.notna().sum() == 0:
        return False
    if cortes is None:   # densidades sin leyenda legible en el estudio: quintiles
        base = v[D.geometry.representative_point().within(box(*CAJA))] if ciudad else v
        cortes = list(np.unique(np.round(np.nanquantile(base.dropna(), [.2, .4, .6, .8]), 1)))
    n = len(cortes) + 1
    cm = plt.get_cmap(PALETA[sec])
    col = [cm(0.15 + 0.8 * i / (n - 1)) for i in range(n)]
    if "INSUFICIENTE" in tit and not ciudad and "densidad" not in tit:   # el estudio invirtio los colores en este mapa
        col = col[::-1]
    k = np.searchsorted(cortes, v.fillna(-1e9).to_numpy(), side="right")
    fc = [col[c] if np.isfinite(x) else (0.75, 0.75, 0.75, 1) for c, x in zip(k, v)]
    fig = plt.figure(figsize=(8.3, 11.7))
    ax = fig.add_axes([0.04, 0.09, 0.92, 0.77])
    if ciudad:          # solo los poligonos que se ven: los radios rurales grandes y detallados no entran al PDF
        vis = D.intersects(box(*CAJA)).to_numpy()
        D = D[vis].copy(); D["_fc"] = [c for c, m in zip(fc, vis) if m]
        D["geometry"] = D.geometry.make_valid()
        D = gpd.clip(D, box(*CAJA).buffer(300))                            # sin las partes fuera del cuadro
        D = D[D.geom_type.isin(["Polygon", "MultiPolygon"])]
        fc = list(D._fc)
    D.plot(ax=ax, color=fc, edgecolor="none", zorder=1)
    if ciudad:
        ax.set_xlim(CAJA[0], CAJA[2]); ax.set_ylim(CAJA[1], CAJA[3])
    else:
        a, b, c_, e = FRA.total_bounds; pd_ = 0.03 * max(c_ - a, e - b)
        ax.set_xlim(a - pd_, c_ + pd_); ax.set_ylim(b - pd_, e + pd_)
    xa, xb = ax.get_xlim(); ya, yb = ax.get_ylim()
    fondo(ax, "ciudad" if ciudad else "departamento", (xa, ya, xb, yb), None if ciudad else LIMITE)
    if M.get("provincia_entera") and not ciudad:       # limites de los departamentos
        FRA.assign(_d=FRA.frac // 100).dissolve("_d").boundary.plot(ax=ax, color="black", linewidth=0.7, zorder=12)
    D.boundary.plot(ax=ax, color="#e6c200" if ciudad else "#555555", linewidth=0.8 if ciudad else 0.4, zorder=9)
    if not ciudad:
        FRA.dissolve().boundary.plot(ax=ax, color="black", linewidth=1.1, zorder=10)
    ax.set_xlim(xa, xb); ax.set_ylim(ya, yb)
    ax.set_axis_off()
    unidad = "fraccion" if (por_fraccion or not ciudad) else "radio"
    if RASTER_DPTO and not ciudad:
        ax.set_rasterization_zorder(11.5)
    elif RASTER_CIUDAD and ciudad:      # ciudad: colores, agua y calles como imagen de alta resolucion; bordes y textos en vectores
        ax.set_rasterization_zorder(8.5)
    fig.suptitle(f"{tit}\n" + (f"{CIUDAD} - area urbana" if (ciudad and CIUDAD) else f"{M['nombre']} - {'radio urbano' if ciudad else ('por fraccion censal' if M.get('provincia_entera') else 'departamento')}") + f" - Censo {ANIO}",
                 fontsize=13, fontweight="bold", y=0.975)
    lab = [f"Menos de {fmt(cortes[0])}"] + [f"{fmt(cortes[i])} - {fmt(cortes[i + 1])}" for i in range(n - 2)] + \
          [f"Mas de {fmt(cortes[-1])}"]
    hand = [Patch(facecolor=c, edgecolor="#555555", label=l) for c, l in zip(col, lab)]
    if v.isna().any():
        hand.append(Patch(facecolor=(0.75, 0.75, 0.75), edgecolor="#555555", label="Sin datos"))
    fig.legend(handles=hand, title=f"Censo {ANIO} - {uni} (por {unidad})", loc="lower center", ncol=3,
               fontsize=9, title_fontsize=9.5, frameon=False, bbox_to_anchor=(0.5, 0.025))
    fig.text(0.04, 0.006, "\n".join(textwrap.wrap(FUENTE, 150)), fontsize=6.3, color="#444444")
    pdf.savefig(fig, dpi=120 if (RASTER_DPTO and not ciudad) else (RASTER_CIUDAD if (RASTER_CIUDAD and ciudad) else "figure")); plt.close(fig)
    return True


hechas = 0
with PdfPages(PDF) as pdf:
    for sec, tit, f, uni, c_urb, c_dep, urb_frac in IND:
        Dc = FRA if urb_frac else RAD
        vc = ser(Dc, f)
        if areas.HACER_CIUDAD:
            hechas += pagina(pdf, sec, tit, vc, Dc, c_urb, uni, True, urb_frac)
        if c_dep != "no" and areas.HACER_DPTO:
            vd = ser(FRA, f)
            if os.environ.get("MUNICIPIO", "goya") != "goya":   # Goya conserva los cortes del estudio (replica)
                if ER.es_servicio_urbano(tit):
                    continue
                if ER.es_densidad(tit, uni):
                    fac = (vd * FRA.km2).sum() / max(FRA.pob.sum(), 1)
                    c_dep = [c for c in ER.cortes_densidad(fac) if c < np.nanmax(vd)]
                elif c_dep is not None:
                    c_dep = None if not M.get("provincia_entera") else c_dep
            hechas += pagina(pdf, sec, tit, vd, FRA, c_dep, uni, False, True)
print("paginas:", hechas, "->", PDF)
