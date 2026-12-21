# -*- coding: utf-8 -*-
"""Indicadores sociales del censo 2022 para todos los radios de una provincia, con totales por departamento,
cabecera y provincia: informalidad, rama de actividad, jubilaciones y pensiones, cobertura de salud, maternidad
adolescente, NBI, privacion (IPMH), vivienda, internet. Mismas definiciones que analisis_social.py (Goya).

Insumos: salidas/<municipio>/nbi_hogar2022.parquet (replica_wisconsin.py con NBI_HOGAR=1; trae radio, NBI y si el hogar
esta en la cabecera de su departamento) y los microdatos 2022.
Uso: PROV=18 python src/social_provincia.py
Salidas: salidas/provincias/<prov>/social_radios2022.csv (conteos por radio) y Social_departamentos_2022.csv
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, zipfile
import numpy as np, pandas as pd
from config import SAL, NAC

# PROV viene de provincia.py
RAW = os.environ.get("RAW", "data/censo_raw")
OUT = os.path.join("salidas", "provincias", str(PROV)); os.makedirs(OUT, exist_ok=True)
pct = lambda a, b: 100 * a / b.replace(0, np.nan)

H = pd.read_parquet(f"{NAC}/nbi_hogar2022.parquet")
H = H[H.radio // 10_000_000 == PROV]
ids = set(H.hogar_ref_id)
Z = zipfile.ZipFile(f"{RAW}/ARG2022.zip")
hc = ["hogar_ref_id", "inmat", "h10", "h23", "h24a", "h24c", "eduhog", "ipmh"]
ho = pd.concat(c[c.hogar_ref_id.isin(ids)] for c in pd.read_csv(Z.open("hogar.csv"), usecols=hc, chunksize=3_000_000))
ho = ho.merge(H[["hogar_ref_id", "radio", "nbi", "en_cab"]], on="hogar_ref_id")
pc = ["hogar_ref_id", "edad", "p02", "p19", "p20", "p21", "descapor", "p30", "p33", "letra", "condact", "p35"]
pe = pd.concat(c[c.hogar_ref_id.isin(ids)] for c in pd.read_csv(Z.open("persona.csv"), usecols=pc, chunksize=3_000_000))
pe = pe.merge(H[["hogar_ref_id", "radio", "en_cab"]], on="hogar_ref_id")
print("provincia", PROV, "hogares", len(ho), "personas", len(pe), flush=True)

LETRA = {1: "A", 2: "B", 3: "C", 4: "D", 5: "E", 6: "F", 7: "G", 8: "H", 9: "I", 10: "J", 11: "K", 12: "L", 13: "M", 14: "N",
         15: "O", 16: "P", 17: "Q", 18: "R", 19: "S", 20: "T", 21: "U"}
GRUPO = {"A": "Agro", "C": "Industria", "F": "Construccion", "G": "Comercio", "O": "Administracion publica", "P": "Ensenanza",
         "Q": "Salud", "T": "Servicio domestico", "H": "Transporte", "I": "Hoteles y restaurantes"}
oc = pe[pe.condact == 1].copy()
oc["rama"] = oc.letra.map(LETRA).map(lambda l: GRUPO.get(l, "Otros servicios" if isinstance(l, str) else "Sin dato"))
oc["informal"] = oc.descapor == 3
oc["asal"] = oc.p30.isin([1, 2])
fem, m65 = pe.p02 == 1, pe.edad >= 65
hijos = pe.p35.where(pe.p35 < 100)


def conteos(pe, ho, oc, por):
    g = lambda d: d.groupby(por)
    R = pd.DataFrame({
        "pob": g(pe).size(), "hogares": g(ho).size(), "ocupados": g(oc).size(), "ocup_informal": g(oc[oc.informal]).size(),
        "asalariados": g(oc[oc.asal]).size(), "asal_informal": g(oc[oc.asal & oc.informal]).size(),
        "p18_59": g(pe[pe.edad.between(18, 59)]).size(),
        "p18_59_solo_otra_pension": g(pe[pe.edad.between(18, 59) & (pe.p21 == 4)]).size(),
        "p65m": g(pe[m65]).size(), "p65m_jub": g(pe[m65 & (pe.p20 == 1)]).size(),
        "sin_cobertura": g(pe[pe.p19 == 3]).size(),
        "m15_19": g(pe[fem & pe.edad.between(15, 19)]).size(), "m15_19_madre": g(pe[fem & pe.edad.between(15, 19) & (hijos >= 1)]).size(),
        "h_nbi": g(ho[ho.nbi == 1]).size(), "h_ipmh_conv": g(ho[ho.ipmh == 4]).size(),
        "h_mat_III_IV": g(ho[ho.inmat.isin([3, 4])]).size(), "h_piso_tierra": g(ho[ho.h10 == 3]).size(),
        "h_sin_papeles": g(ho[ho.h23 == 4]).size(), "h_tenencia_resp": g(ho[ho.h23.isin([1, 2, 3, 4])]).size(),
        "h_sin_internet": g(ho[ho.h24a == 2]).size(), "h_sin_compu": g(ho[ho.h24c == 2]).size(),
        "h_clima_bajo": g(ho[ho.eduhog.isin([1, 2])]).size(),
    })
    for r in sorted(oc.rama.unique()):
        R["rama_" + r] = g(oc[oc.rama == r]).size()
    return R.fillna(0)


def indicadores(R):
    I = pd.DataFrame(index=R.index)
    I["Poblacion"] = R.pob
    I["% ocupados sin aportes"] = pct(R.ocup_informal, R.ocupados)
    I["% asalariados sin descuento"] = pct(R.asal_informal, R.asalariados)
    I["% 65+ que cobra jubilacion o pension"] = pct(R.p65m_jub, R.p65m)
    I["% 18-59 con solo pension de otro tipo (censo, subdeclara PNC)"] = pct(R.p18_59_solo_otra_pension, R.p18_59)
    I["% sin obra social, prepaga ni plan"] = pct(R.sin_cobertura, R.pob)
    I["% mujeres 15-19 que son madres"] = pct(R.m15_19_madre, R.m15_19)
    I["% hogares con NBI"] = pct(R.h_nbi, R.hogares)
    I["% hogares con privacion convergente (IPMH)"] = pct(R.h_ipmh_conv, R.hogares)
    I["% hogares materiales calidad III-IV"] = pct(R.h_mat_III_IV, R.hogares)
    I["% hogares con piso de tierra"] = pct(R.h_piso_tierra, R.hogares)
    I["% propietarios sin documentacion"] = pct(R.h_sin_papeles, R.h_tenencia_resp)
    I["% hogares sin internet"] = pct(R.h_sin_internet, R.hogares)
    I["% hogares clima educativo bajo"] = pct(R.h_clima_bajo, R.hogares)
    declar = R.ocupados - R.get("rama_Sin dato", 0)
    for r in ["Agro", "Comercio", "Construccion", "Servicio domestico", "Administracion publica", "Ensenanza", "Industria", "Salud"]:
        if "rama_" + r in R:
            I[f"% ocupados en {r} (de los que declararon rama)"] = pct(R["rama_" + r], declar)
    return I


R = conteos(pe, ho, oc, "radio")
R.to_csv(os.path.join(OUT, "social_radios2022.csv"))
# departamento, cabecera y resto del departamento
for d_ in (pe, ho, oc):
    d_["dpto"] = d_.radio // 10000
    d_["zona"] = np.where(d_.en_cab == 1, "cabecera", "resto")
D = conteos(pe, ho, oc, "dpto")
DZ = conteos(pe, ho, oc, ["dpto", "zona"])
P = conteos(pe.assign(t=PROV), ho.assign(t=PROV), oc.assign(t=PROV), "t")
nombres = pd.read_csv(f"data/provincias/{PROV}/departamentos.csv").set_index("dpto")
T = indicadores(pd.concat([D, P.rename(index={PROV: "Provincia"})]))
T.index = [nombres.departamento.get(i, i) for i in T.index]
T.round(1).to_csv(os.path.join(OUT, "Social_departamentos_2022.csv"))
TZ = indicadores(DZ).reset_index()
TZ["departamento"] = TZ.dpto.map(nombres.departamento)
TZ.round(1).to_csv(os.path.join(OUT, "Social_departamentos_cabecera_resto_2022.csv"), index=False)
pd.set_option("display.width", 250)
print(T.round(1).iloc[:, :9].to_string())
