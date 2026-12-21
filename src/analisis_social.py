# -*- coding: utf-8 -*-
"""
Analisis social de Goya con los censos 2010 y 2022:
 A) indicadores 2022 por radio: informalidad, rama de actividad, sector publico, jubilaciones, cobertura de salud,
    privacion material (IPMH), materiales, piso, tenencia, internet, fecundidad, demanda escolar futura;
 B) comparacion 2010 (muestra) - 2022 (censo completo) de informalidad, rama y jubilaciones, dpto y ciudad;
 C) indices de evolucion 2010-2022 por zona de la ciudad (sobre la geografia 2010);
 D) crecimiento de poblacion y viviendas por radio 2010-2022;
 E) tipologia de radios (componentes principales + k-medias).
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, zipfile
import numpy as np
import pandas as pd
import geopandas as gpd
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.cluster import KMeans
from config import M, SAL, DATA   # municipio elegido (variable de entorno MUNICIPIO)

RAW, OUT = "data/censo_raw", SAL
# para los demas departamentos de la provincia se pasan las rutas provinciales por variables de entorno
SHP10 = os.environ.get("SHP10", f"data/provincias/{PROV}/cartografia/radios2010_prov.shp")
SHP22 = os.environ.get("SHP22", f"data/provincias/{PROV}/cartografia/radios2022_prov.shp")
EDIF = os.environ.get("EDIF", f"data/provincias/{PROV}/construcciones/construcciones.csv.gz")
RAD10 = os.environ.get("RAD10", f"salidas/provincias/{PROV}/radios2010_completo.csv")
from config import NAC
ES_GOYA = M["dpto"] == 18070
NOMBRE = M["nombre"].replace(" ", "_")
GOYA = M["dpto"]
pct = lambda a, b: 100 * a / b.replace(0, np.nan) if isinstance(b, pd.Series) else (100 * a / b if b else np.nan)

# ===================================================================== A) 2022 por radio
H = pd.read_parquet(f"{NAC}/nbi_hogar2022.parquet")
H = H[H.radio // 10000 == GOYA]
if not ES_GOYA:   # "ciudad" = cabecera del departamento
    H["en_goya"] = H["en_cab"]
Z = zipfile.ZipFile(f"{RAW}/ARG2022.zip")
hc = ["hogar_ref_id", "totpobh", "inmat", "h10", "h23", "h24a", "h24c", "eduhog", "ipmh", "h18"]
ho = pd.concat([c[c.hogar_ref_id.isin(set(H.hogar_ref_id))] for c in pd.read_csv(Z.open("hogar.csv"), usecols=hc, chunksize=3_000_000)])
ho = ho.merge(H[["hogar_ref_id", "radio", "nbi", "en_goya"]], on="hogar_ref_id")
pc = ["hogar_ref_id", "edad", "p02", "p19", "p20", "p21", "descapor", "p30", "p33", "letra", "condact", "mni", "p35", "p10"]
pe = pd.concat([c[c.hogar_ref_id.isin(set(H.hogar_ref_id))] for c in pd.read_csv(Z.open("persona.csv"), usecols=pc, chunksize=3_000_000)])
pe = pe.merge(H[["hogar_ref_id", "radio", "en_goya"]], on="hogar_ref_id")
print(f"2022 {M['nombre']}: hogares", len(ho), "personas", len(pe))

LETRA = {1: "A", 2: "B", 3: "C", 4: "D", 5: "E", 6: "F", 7: "G", 8: "H", 9: "I", 10: "J", 11: "K", 12: "L", 13: "M", 14: "N",
         15: "O", 16: "P", 17: "Q", 18: "R", 19: "S", 20: "T", 21: "U"}
GRUPO = {"A": "Agro", "C": "Industria", "F": "Construccion", "G": "Comercio", "O": "Administracion publica", "P": "Ensenanza",
         "Q": "Salud", "T": "Servicio domestico", "H": "Transporte", "I": "Hoteles y restaurantes"}
grupo = lambda l: GRUPO.get(l, "Otros servicios" if isinstance(l, str) and l else "Sin dato")

oc = pe[pe.condact == 1].copy()
oc["rama"] = oc.letra.map(LETRA).map(grupo)          # letra 22-23 = no especificada -> "Sin dato"
oc["informal"] = oc.descapor == 3
oc["asal"] = oc.p30.isin([1, 2])
oc["publico"] = oc.p33 == 2
oc["p33_conocido"] = ~oc.p33.isin([0, 99])
m65 = pe.edad >= 65
fem = pe.p02 == 1
hijos = pe.p35.where(pe.p35 < 100)

g = lambda d: d.groupby("radio")
R = pd.DataFrame({
    "pob": g(pe).size(), "hogares": g(ho).size(),
    "ocupados": g(oc).size(), "ocup_informal": g(oc[oc.informal]).size(),
    "asalariados": g(oc[oc.asal]).size(), "asal_informal": g(oc[oc.asal & oc.informal]).size(),
    "ocup_publico": g(oc[oc.publico]).size(), "ocupados_p33": g(oc[oc.p33_conocido]).size(),
    "p65m": g(pe[m65]).size(), "p65m_jub": g(pe[m65 & (pe.p20 == 1)]).size(),
    "p65m_pnc": g(pe[m65 & (pe.p21 == 4)]).size(),
    "sin_cobertura": g(pe[pe.p19 == 3]).size(), "solo_plan_estatal": g(pe[pe.p19 == 2]).size(),
    "m15_19": g(pe[fem & pe.edad.between(15, 19)]).size(), "m15_19_madre": g(pe[fem & pe.edad.between(15, 19) & (hijos >= 1)]).size(),
    "p0_5": g(pe[pe.edad <= 5]).size(), "p6_12": g(pe[pe.edad.between(6, 12)]).size(), "p13_17": g(pe[pe.edad.between(13, 17)]).size(),
    "h_nbi": g(ho[ho.nbi == 1]).size(),
    "h_ipmh_conv": g(ho[ho.ipmh == 4]).size(), "h_ipmh_alguna": g(ho[ho.ipmh.isin([2, 3, 4])]).size(),
    "h_mat_IV": g(ho[ho.inmat == 4]).size(), "h_mat_III_IV": g(ho[ho.inmat.isin([3, 4])]).size(),
    "h_piso_tierra": g(ho[ho.h10 == 3]).size(),
    "h_sin_papeles": g(ho[ho.h23 == 4]).size(), "h_tenencia_resp": g(ho[ho.h23.isin([1, 2, 3, 4])]).size(),
    "h_sin_internet": g(ho[ho.h24a == 2]).size(), "h_sin_compu": g(ho[ho.h24c == 2]).size(),
    "h_clima_bajo": g(ho[ho.eduhog.isin([1, 2])]).size(),
}).fillna(0)
for r in sorted(oc.rama.unique()):
    R["rama_" + r] = g(oc[oc.rama == r]).size()
R = R.fillna(0)
I = pd.DataFrame(index=R.index)
I["% ocupados sin aportes"] = pct(R.ocup_informal, R.ocupados)
I["% asalariados sin descuento"] = pct(R.asal_informal, R.asalariados)
I["% ocupados en el sector publico"] = pct(R.ocup_publico, R.ocupados_p33)
I["% 65+ que cobra jubilacion o pension"] = pct(R.p65m_jub, R.p65m)
I["% 65+ con solo pension de otro tipo (censo, subdeclara PNC)"] = pct(R.p65m_pnc, R.p65m)
I["% poblacion 65+"] = pct(R.p65m, R.pob)
I["% sin obra social, prepaga ni plan"] = pct(R.sin_cobertura, R.pob)
I["% mujeres 15-19 que son madres"] = pct(R.m15_19_madre, R.m15_19)
I["% hogares con NBI"] = pct(R.h_nbi, R.hogares)
I["% hogares con privacion convergente (IPMH)"] = pct(R.h_ipmh_conv, R.hogares)
I["% hogares con alguna privacion (IPMH)"] = pct(R.h_ipmh_alguna, R.hogares)
I["% hogares materiales calidad III-IV"] = pct(R.h_mat_III_IV, R.hogares)
I["% hogares con piso de tierra"] = pct(R.h_piso_tierra, R.hogares)
I["% propietarios sin documentacion"] = pct(R.h_sin_papeles, R.h_tenencia_resp)
I["% hogares sin internet"] = pct(R.h_sin_internet, R.hogares)
I["% hogares sin computadora"] = pct(R.h_sin_compu, R.hogares)
I["% hogares clima educativo bajo"] = pct(R.h_clima_bajo, R.hogares)
declar = R.ocupados - R.get("rama_Sin dato", 0)
for r in ["Agro", "Comercio", "Construccion", "Servicio domestico", "Administracion publica", "Ensenanza", "Industria", "Salud"]:
    if "rama_" + r in R:
        I[f"% ocupados en {r} (de los que declararon rama)"] = pct(R["rama_" + r], declar)
I["chicos 0-5 / chicos 6-12"] = R.p0_5 / R.p6_12.replace(0, np.nan)

# totales dpto y ciudad 2022
def tot22(m_p, m_h):
    o = oc[m_p.reindex(oc.index, fill_value=False)]
    p, h = pe[m_p], ho[m_h]
    t = {"Poblacion": len(p), "Ocupados": len(o),
         "% ocupados sin aportes": pct((o.informal).sum(), len(o)),
         "% asalariados sin descuento": pct((o.asal & o.informal).sum(), o.asal.sum()),
         "% ocupados en el sector publico (sobre todos los ocupados)": pct(o.publico.sum(), len(o)),
         "% ocupados en el sector publico (sobre los que declararon)": pct(o.publico.sum(), o.p33_conocido.sum()),
         "% ocupados que no declararon rama": pct((o.rama == "Sin dato").sum(), len(o)),
         "% 65+ que cobra jubilacion o pension": pct(((p.edad >= 65) & (p.p20 == 1)).sum(), (p.edad >= 65).sum()),
         "% 65+ con solo pension no contributiva / de otro tipo (censo, subdeclarado)": pct(((p.edad >= 65) & (p.p21 == 4)).sum(), (p.edad >= 65).sum()),
         "Personas con solo pension no contributiva / de otro tipo (censo, subdeclarado)": (p.p21 == 4).sum(),
         "% sin obra social, prepaga ni plan": pct((p.p19 == 3).sum(), len(p)),
         "% mujeres 15-19 que son madres": pct(((p.p02 == 1) & p.edad.between(15, 19) & (p.p35.between(1, 99))).sum(), ((p.p02 == 1) & p.edad.between(15, 19)).sum()),
         "Hijos promedio, mujeres 40-49": p[(p.p02 == 1) & p.edad.between(40, 49) & (p.p35 < 100)].p35.mean(),
         "% hogares con privacion convergente (IPMH)": pct((h.ipmh == 4).sum(), len(h)),
         "% propietarios sin documentacion": pct((h.h23 == 4).sum(), h.h23.isin([1, 2, 3, 4]).sum()),
         "% hogares sin internet": pct((h.h24a == 2).sum(), len(h))}
    ok = o[o.rama != "Sin dato"]
    for r, n in ok.rama.value_counts().items():
        t[f"rama: {r} (% de los que declararon)"] = pct(n, len(ok))
    return t

T22 = pd.DataFrame({"Departamento 2022": tot22(pe.edad >= 0, ho.hogar_ref_id >= 0),
                    "Ciudad 2022": tot22(pe.en_goya == 1, ho.en_goya == 1)})
# fecundidad completa por nivel educativo (mujeres 40-49)
mm = pe[(pe.p02 == 1) & pe.edad.between(40, 49) & (pe.p35 < 100)].copy()
mm.loc[(mm.mni == 99) & mm.p10.isin([6, 7, 8]), "mni"] = 6   # nivel superior sin dato de completitud
mm["educ"] = pd.cut(mm.mni, [0, 3, 4, 5, 11], labels=["hasta primario", "sec. incompleto", "sec. completo", "superior"])
FEC = mm.groupby("educ", observed=True).p35.agg(["mean", "size"]).round(2).rename(columns={"mean": "hijos promedio", "size": "mujeres 40-49"})

# ===================================================================== B) 2010 (muestra) para comparar
Z10 = zipfile.ZipFile(f"{RAW}/ARG2010.zip")
H10 = pd.read_parquet(f"{NAC}/nbi_hogar2010.parquet")
H10 = H10[H10.radio // 10000 == GOYA]
if not ES_GOYA:
    H10["en_goya"] = H10["en_cab"]
ex = pd.read_csv(Z10.open("hogar.csv"), sep=";", usecols=["hogar_ref_id", "exph"])
H10 = H10.merge(ex, on="hogar_ref_id")
c10 = ["hogar_ref_id", "p03", "p15", "p16", "p32", "p33", "p34", "p35", "actletra", "p2513", "p2614", "p2715"]
p10 = pd.concat([c[c.hogar_ref_id.isin(set(H10.hogar_ref_id))] for c in
                 pd.read_csv(Z10.open("persona.csv"), sep=";", usecols=c10, chunksize=3_000_000, dtype={"actletra": str})])
p10 = p10.merge(H10[["hogar_ref_id", "exph", "en_goya"]], on="hogar_ref_id")
p10["ocup"] = (p10.p2513 == 1) | (p10.p2614 == 1) | (p10.p2715 == 1)


def tot10(d):
    w = d.exph
    o = d[d.ocup]; wo = o.exph
    asal = o.p32 == 1
    inf = (asal & (o.p34 == 2)) | (o.p32.isin([2, 3]) & (o.p35 == 2)) | (o.p32 == 4)
    t = {"Poblacion": w.sum(), "Ocupados": wo.sum(),
         "% ocupados sin aportes": pct(wo[inf].sum(), wo.sum()),
         "% asalariados sin descuento": pct(wo[asal & (o.p34 == 2)].sum(), wo[asal].sum()),
         "% ocupados en el sector publico (sobre todos los ocupados)": pct(wo[o.p33.isin([1, 2, 3])].sum(), wo.sum()),
         "% 65+ que cobra jubilacion o pension": pct(w[(d.p03 >= 65) & (d.p15 == 1)].sum(), w[d.p03 >= 65].sum()),
         "% 65+ con solo pension no contributiva / de otro tipo (censo, subdeclarado)": pct(w[(d.p03 >= 65) & (d.p16 == 4)].sum(), w[d.p03 >= 65].sum()),
         "Personas con solo pension no contributiva / de otro tipo (censo, subdeclarado)": w[d.p16 == 4].sum()}
    ra = o.actletra.fillna("").str.strip().map(grupo)
    t["% ocupados que no declararon rama"] = pct(wo[ra == "Sin dato"].sum(), wo.sum())
    ok = ra != "Sin dato"
    for r in ra[ok].unique():
        t[f"rama: {r} (% de los que declararon)"] = pct(wo[ra == r].sum(), wo[ok].sum())
    return t


T10 = pd.DataFrame({"Departamento 2010 (muestra)": tot10(p10), "Ciudad 2010 (muestra)": tot10(p10[p10.en_goya == 1])})
COMP = T10.join(T22, how="outer")
orden = [c for c in COMP.index if not c.startswith("rama")] + sorted([c for c in COMP.index if c.startswith("rama")])
COMP = COMP.loc[orden, ["Departamento 2010 (muestra)", "Departamento 2022", "Ciudad 2010 (muestra)", "Ciudad 2022"]].round(1)
print(COMP.to_string())
print(FEC)

# ===================================================================== C/D) geografia 2010: evolucion por zona y crecimiento
g10 = gpd.read_file(SHP10)
g10 = g10[g10.COD_2010.str.startswith(str(M["dpto"]))].to_crs(EPSG)
g10["radio"] = pd.to_numeric(g10.COD_2010)
G10 = g10.dissolve("radio").reset_index()[["radio", "geometry"]]
g22 = gpd.read_file(SHP22)
g22 = g22[g22.LINK.astype(str).str.startswith(str(M["dpto"]))].to_crs(EPSG)
g22["radio"] = pd.to_numeric(g22.LINK)
G22 = g22.dissolve("radio", aggfunc="first").reset_index()[["radio", "TIPO", "geometry"]]
inter = gpd.overlay(G22.rename(columns={"radio": "r22"})[["r22", "geometry"]], G10.rename(columns={"radio": "r10"}), how="intersection", keep_geom_type=True)
inter["a"] = inter.area
asign = inter.sort_values("a").groupby("r22").tail(1).set_index("r22").r10

A10 = pd.read_csv(RAD10)
A10 = A10[A10.radio // 10000 == GOYA].copy()
if not ES_GOYA:
    A10["h_en_goya"] = A10["h_en_cab"]
A22 = pd.read_csv(f"{NAC}/radios2022.csv")
A22 = A22[A22.radio // 10000 == GOYA].copy()
A22["h_nbi"] = A22.h_of_nbi_tot
num = lambda d: [c for c in d.columns if c not in ("radio", "dpto", "prov", "r22", "r10", "w") and pd.api.types.is_numeric_dtype(d[c])]
# interpolacion areal: cada radio 2022 se reparte entre los radios 2010 segun la superficie compartida
inter["w"] = inter.a / inter.groupby("r22").a.transform("sum")
W_ = inter[["r22", "r10", "w"]]
cols22 = num(A22)
A22 = W_.merge(A22, left_on="r22", right_on="radio")
A22[cols22] = A22[cols22].mul(A22.w, axis=0)
A22 = A22.groupby("r10")[cols22].sum().reset_index().rename(columns={"r10": "radio"})

# zonas de la ciudad. Centro: la plaza principal (data/provincias/<prov>/centros_urbanos.csv, de centros_urbanos.py; en Goya
# Plaza Mitre, en Corrientes la peatonal Junin). "Centro" = radios a menos de R de ese punto (R crece con el tamano de la
# ciudad, entre 400 m y 1,5 km); el resto se agrupa por cercania (k-medias pesado por hogares) y cada grupo se nombra por
# su rumbo desde la plaza ("Norte", "Norte lejano", ...).
urb = A10[(A10.h_en_goya / A10.hogares) >= 0.5].radio
GU = G10[G10.radio.isin(urb)].copy()
_fc = f"data/provincias/{PROV}/centros_urbanos.csv"
_c = None
if os.path.exists(_fc):
    _t = pd.read_csv(_fc)
    _t = _t[_t.codloc == M.get("localidad", -1)] if M.get("localidad") else _t[_t.dpto == M["dpto"]].head(0)
    if len(_t):
        _c = gpd.GeoSeries(gpd.points_from_xy(_t.lon, _t.lat), crs=4326).to_crs(EPSG).iloc[0]
if _c is None:
    _c = gpd.GeoSeries(gpd.points_from_xy([M["centro"][0]], [M["centro"][1]]), crs=4326).to_crs(EPSG).iloc[0]
c0 = np.array([_c.x, _c.y])
pts = GU.geometry.representative_point()
xy = np.c_[pts.x, pts.y]
R_CENTRO = float(np.clip(250 * np.sqrt(GU.area.sum() / 1e6), 400, 1500))
en_centro = np.hypot(xy[:, 0] - c0[0], xy[:, 1] - c0[1]) < R_CENTRO
NZ = min(10, max(2, len(GU) // 3))   # 10 zonas en Goya; menos en ciudades chicas (unos 3 radios por zona)
resto = ~en_centro
GU["zona_n"] = -1
k_ = max(1, min(NZ - 1, int(resto.sum())))
if resto.sum():
    km = KMeans(k_, n_init=20, random_state=1).fit(xy[resto], sample_weight=A10.set_index("radio").loc[GU.radio[resto], "hogares"].to_numpy())
    GU.loc[resto, "zona_n"] = km.labels_
    centros_z = km.cluster_centers_
else:
    centros_z = np.zeros((0, 2))
rumbos = ["Este", "Noreste", "Norte", "Noroeste", "Oeste", "Sudoeste", "Sur", "Sudeste"]
nombre = {-1: "Centro"}
cuenta = {}
for z in sorted(range(len(centros_z)), key=lambda z: np.hypot(*(centros_z[z] - c0))):
    dx, dy = centros_z[z] - c0
    n = rumbos[int((((np.degrees(np.arctan2(dy, dx)) + 360) % 360 + 22.5) % 360) // 45)]
    cuenta[n] = cuenta.get(n, 0) + 1
    nombre[z] = n if cuenta[n] == 1 else (f"{n} lejano" if cuenta[n] == 2 else f"{n} {cuenta[n]}")
print("centro de la ciudad:", _c, "| radio del centro:", round(R_CENTRO), "m | radios en el centro:", int(en_centro.sum()))
GU["zona"] = GU.zona_n.map(nombre)
zona_de = GU.set_index("radio").zona


def ind_zona(A):
    A = A[A.radio.isin(zona_de.index)].assign(zona=lambda d: d.radio.map(zona_de)).groupby("zona")[num(A)].sum()
    return pd.DataFrame({
        "Poblacion": A.pob, "Hogares": A.hogares,
        "% hogares con NBI": pct(A.h_nbi, A.hogares),
        "% hacinamiento critico": pct(A.h_hac, A.hogares),
        "% sin agua de red": 100 - pct(A.h_proc_red, A.hogares),
        "% sin cloaca": 100 - pct(A.h_des_cloaca, A.hogares),
        "% conexion insuficiente": pct(A.h_incal_insuf, A.hogares),
        "% hogares con computadora": pct(A.h_compu, A.hogares),
        "% 20-29 con secundario completo o mas": pct(A.sec20_29, A.p20_29),
        "Tasa de desocupacion": pct(A.desoc14m, A.ocup14m + A.desoc14m),
        "% poblacion 65+": pct(A.p65m, A.pob),
    })


Z10i, Z22i = ind_zona(A10), ind_zona(A22)
# indice de bienestar 0-100 por zona y ano (min-max sobre zonas y anos juntos; positivo = mejor)
comp = {"% hogares con NBI": -1, "% hacinamiento critico": -1, "% sin agua de red": -1, "% sin cloaca": -1,
        "% hogares con computadora": 1, "% 20-29 con secundario completo o mas": 1, "Tasa de desocupacion": -1}
both = pd.concat([Z10i.assign(anio=2010), Z22i.assign(anio=2022)])
sc = pd.DataFrame({k: (both[k] - both[k].min()) / (both[k].max() - both[k].min()) * (1 if s > 0 else -1) + (0 if s > 0 else 1)
                   for k, s in comp.items()})
both["Indice de bienestar (0-100)"] = 100 * sc.mean(axis=1)
Z10i["Indice de bienestar (0-100)"] = both[both.anio == 2010]["Indice de bienestar (0-100)"]
Z22i["Indice de bienestar (0-100)"] = both[both.anio == 2022]["Indice de bienestar (0-100)"]
EVO = pd.concat({"2010": Z10i, "2022": Z22i, "cambio": Z22i - Z10i}, axis=1)
EVO.columns = [f"{b} {a}" for a, b in EVO.columns]
cols = []
for k in Z10i.columns:
    cols += [f"{k} 2010", f"{k} 2022", f"{k} cambio"]
EVO = EVO[cols].round(1)
EVO["Crecimiento poblacion %"] = (100 * (Z22i.Poblacion / Z10i.Poblacion - 1)).round(1)
EVO = EVO.sort_values("Indice de bienestar (0-100) cambio", ascending=False)
print(EVO[[c for c in EVO.columns if "Indice" in c or "Crecimiento" in c or "NBI" in c]].to_string())

# crecimiento por radio 2010 y viviendas detectadas (techos)
CR = G10.merge(A10[["radio", "pob", "hogares"]], on="radio", how="left").merge(
    A22[["radio", "pob", "hogares"]].rename(columns={"pob": "pob22", "hogares": "hog22"}), on="radio", how="left")
CR["crec_pob_%"] = 100 * (CR.pob22 / CR.pob - 1)
CR["crec_hog_%"] = 100 * (CR.hog22 / CR.hogares - 1)
CR["dif_hogares"] = CR.hog22 - CR.hogares
if os.path.exists(EDIF):
    B = pd.read_csv(EDIF)
    B = B[B.m2.between(20, 600)]
    B = gpd.GeoDataFrame(B, geometry=gpd.points_from_xy(B.lon, B.lat), crs=4326).to_crs(EPSG)
    CR = CR.merge(gpd.sjoin(B, CR[["radio", "geometry"]], predicate="within").groupby("radio").size().rename("techos_2024"),
                  left_on="radio", right_index=True, how="left")
CR["zona"] = CR.radio.map(zona_de)

# ===================================================================== E) tipologia de radios 2022
X = I.join(R[["hogares"]])
X = X[X.hogares >= 10].drop(columns="hogares")
vars_tip = ["% ocupados sin aportes", "% sin obra social, prepaga ni plan", "% hogares con NBI", "% hogares con privacion convergente (IPMH)",
            "% hogares materiales calidad III-IV", "% hogares sin internet", "% hogares clima educativo bajo", "% poblacion 65+",
            "% propietarios sin documentacion"]          # (maternidad adolescente queda afuera: muy ruidosa en radios chicos)
Xt = X[vars_tip].fillna(X[vars_tip].median())
grande = (R.loc[X.index, "hogares"] >= 30).to_numpy()   # se estima con radios de 30+ hogares y se asigna el resto
esc = StandardScaler().fit(Xt[grande])
Zs = esc.transform(Xt)
pca = PCA().fit(Zs[grande])
print("varianza explicada PCA:", pca.explained_variance_ratio_[:4].round(2))
K = min(5, max(2, int(grande.sum()) // 4))   # 5 tipos; menos si hay pocos radios
kmc = KMeans(K, n_init=50, random_state=1).fit(Zs[grande])
X["tipo_n"] = kmc.predict(Zs)
perfil = Xt.assign(tipo_n=X.tipo_n).groupby("tipo_n").mean()
perfil["radios"] = X.groupby("tipo_n").size()
perfil["hogares"] = R.loc[X.index].groupby(X.tipo_n).hogares.sum()
# nombre de cada tipo por su nivel de privacion (primer componente) y envejecimiento
pc1 = pd.Series(pca.transform(Zs)[:, 0], index=X.index).groupby(X.tipo_n).mean()
# el signo del componente se fija con todas las variables de privacion juntas (con una sola puede quedar al reves)
_carga = pd.Series(pca.components_[0], index=vars_tip)
if _carga[[v for v in vars_tip if "65+" not in v]].sum() < 0:
    pc1 = -pc1
orden_t = pc1.sort_values().index.tolist()
etq = ["A - Consolidado", "B - Intermedio", "C - Vulnerable", "D - Muy vulnerable", "E - Critico"][:K]
mapa_t = {t: etq[i] for i, t in enumerate(orden_t)}
X["tipologia"] = X.tipo_n.map(mapa_t)
perfil.index = perfil.index.map(mapa_t)
perfil = perfil.sort_index().round(1)
print(perfil.to_string())

# ===================================================================== salidas
I["tipologia"] = X.tipologia
G22o = G22.merge(I.reset_index().rename(columns={"index": "radio"}), on="radio", how="left").merge(R.reset_index().rename(columns={"index": "radio"}), on="radio", how="left")
G22o.columns = [str(c) for c in G22o.columns]
G22o.to_file(f"{OUT}/analisis_social.gpkg", layer="radios2022", driver="GPKG")
CR.to_file(f"{OUT}/analisis_social.gpkg", layer="crecimiento_radios2010", driver="GPKG")
GU.dissolve("zona").reset_index()[["zona", "geometry"]].merge(
    EVO.reset_index().rename(columns={"index": "zona"}), on="zona").to_file(f"{OUT}/analisis_social.gpkg", layer="zonas", driver="GPKG")
with pd.ExcelWriter(f"{OUT}/Analisis_social_{NOMBRE}_2010_2022.xlsx") as xw:
    COMP.to_excel(xw, "2010 vs 2022")
    FEC.to_excel(xw, "Fecundidad por educacion")
    EVO.to_excel(xw, "Evolucion por zona")
    perfil.to_excel(xw, "Tipologia - perfiles")
    I.round(2).to_excel(xw, "Radios 2022 indicadores")
    CR.drop(columns="geometry").round(1).to_excel(xw, "Crecimiento radios 2010", index=False)
print("ok")
