# -*- coding: utf-8 -*-
"""
Replicacion de "Mapas y Estadisticas de Goya" (Municipalidad de Goya y Universidad de Wisconsin-Madison, 2015,
en base al Censo 2010) y aplicacion de las mismas definiciones al Censo 2022.

Fuente: microdatos REDATAM convertidos a CSV, github.com/pachadotdev/redatam-microdata, release 2.0.2:
  https://github.com/pachadotdev/redatam-microdata/releases/download/2.0.2/ARG2010.zip
  https://github.com/pachadotdev/redatam-microdata/releases/download/2.0.2/ARG2022.zip
2010 es el cuestionario ampliado (muestra en localidades de 50.000 habitantes o mas, todas las viviendas en las
menores) y se expande con el factor del hogar (exph). 2022 es el censo completo (sin factor).

Uso: python3 replica_wisconsin.py 2010   (o 2022)
Salida: radios{anio}.csv (numeradores y denominadores por radio censal de todo el pais)
        y un resumen Argentina / Corrientes / Goya en pantalla.
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os
import sys
import zipfile
import numpy as np
import pandas as pd
from config import M, SAL, DATA   # municipio elegido (variable de entorno MUNICIPIO)

ANIO = int(sys.argv[1])
RAW = os.environ.get("RAW", "data/censo_raw")
OUT = os.environ.get("OUT", SAL)
os.makedirs(OUT, exist_ok=True)
SEP = ";" if ANIO == 2010 else ","
Z = zipfile.ZipFile(os.path.join(RAW, f"ARG{ANIO}.zip"))
PROV_CTES, DPTO_GOYA = M["prov"], M["dpto"]


def leer(f, cols, chunk=None):
    """Lee columnas numericas por partes, como enteros de 32 bits (vacios y no numericos quedan en -1)."""
    it = pd.read_csv(Z.open(f), sep=SEP, usecols=cols, chunksize=chunk or 1_000_000,
                     dtype={c: "float64" for c in cols}, na_values=["NA", "", " "], on_bad_lines="skip")
    conv = (ch.fillna(-1).astype(np.int32) for ch in it)
    if chunk:
        return conv
    return pd.concat(list(conv), ignore_index=True)


def mapa(ref, val, fill=-1):
    m = np.full(int(ref.max()) + 1, fill, dtype=np.int64)
    m[ref.to_numpy()] = val.to_numpy()
    return m


# ---------------------------------------------------------------- geografia: radio_ref_id -> codigo de radio
dp = leer("dpto.csv", ["dpto_ref_id", "dpto"])
fr = leer("frac.csv", ["frac_ref_id", "dpto_ref_id", "idfrac"])
if ANIO == 2010:
    ra = leer("radio.csv", ["radio_ref_id", "frac_ref_id", "idradio"])
    ra = ra.merge(fr, on="frac_ref_id").merge(dp, on="dpto_ref_id")
    ra["cod"] = ra.dpto * 10000 + ra.idfrac * 100 + ra.idradio
else:
    ra = leer("radio.csv", ["radio_ref_id", "frac_ref_id", "redcoden"])   # redcoden = codigo de 9 digitos
    ra = ra.merge(fr.drop(columns="idfrac"), on="frac_ref_id").merge(dp, on="dpto_ref_id")
    ra["cod"] = ra.redcoden
radios = np.sort(ra.cod.unique())
ra["ix"] = np.searchsorted(radios, ra.cod)
m_radio_ix = mapa(ra.radio_ref_id, ra.ix)
NR = len(radios)
print(ANIO, "radios:", NR, flush=True)

# ---------------------------------------------------------------- viviendas
if ANIO == 2010:
    sg = leer("seg.csv", ["seg_ref_id", "radio_ref_id"])
    m_seg = mapa(sg.seg_ref_id, sg.radio_ref_id)
    vi = leer("vivienda.csv", ["vivienda_ref_id", "seg_ref_id", "v01", "local", "cc7", "cc8", "cc13", "cc14", "cc15"])
    vi["rix"] = m_radio_ix[m_seg[vi.seg_ref_id]]
    vi["en_goya"] = vi.local == M["localidad"]          # localidad Goya (18070000 = zona rural)
    # Entorno (caratula del segmento, diccionario CPV2010B): cc7 recoleccion de residuos, cc8 transporte publico
    # a 300 m, cc13 al menos una cuadra pavimentada, cc14 boca de tormenta, cc15 alumbrado publico (1 = si)
    ENT = {"recoleccion": "cc7", "transporte": "cc8", "pavimento": "cc13", "boca_tormenta": "cc14",
           "alumbrado": "cc15"}
    VIV_NBI = [3, 5, 6, 7, 8]       # casilla, pieza inquilinato, pieza hotel/pension, local no construido, movil
    VIV_PREC = [2, 3, 5, 6, 7, 8]   # idem + rancho
else:
    vi = leer("vivienda.csv", ["vivienda_ref_id", "radio_ref_id", "v01", "codloc"])
    vi["rix"] = m_radio_ix[vi.radio_ref_id]
    vi["en_goya"] = vi.codloc == M["localidad"]         # localidad Goya
    ENT = {}                                       # el censo 2022 no releva el entorno
    VIV_NBI = [3, 5, 6, 7]          # casilla, pieza inquilinato/hotel/pension, local no construido, movil
    VIV_PREC = [2, 3, 5, 6, 7]
# cabecera de cada departamento del pais: la localidad con mas viviendas (sin la zona rural, codigo terminado en 000).
# en_cab marca las viviendas que estan en la cabecera de su departamento (para Goya coincide con en_goya)
_loc = vi["local"] if ANIO == 2010 else vi["codloc"]
_dp = pd.Series(radios[vi.rix.to_numpy()] // (10000 if ANIO == 2010 else 10000), index=vi.index)
_t = pd.DataFrame({"dp": _dp, "loc": _loc})
_t = _t[(_t["loc"] > 0) & (_t["loc"] % 1000 != 0)]
CAB = _t.groupby(["dp", "loc"]).size().reset_index(name="n").sort_values("n").groupby("dp").tail(1).set_index("dp")["loc"]
vi["en_cab"] = _loc.to_numpy() == _dp.map(CAB).fillna(-9).to_numpy()
CAB.rename("codloc_cabecera").to_csv(os.path.join(OUT, f"cabeceras{ANIO}.csv"))
m_v_rix = mapa(vi.vivienda_ref_id, vi.rix)
m_v_cab = mapa(vi.vivienda_ref_id, vi.en_cab.astype(np.int64))
m_v_tipo = mapa(vi.vivienda_ref_id, vi.v01)
m_v_goya = mapa(vi.vivienda_ref_id, vi.en_goya.astype(np.int64))
m_v_ent = {k: mapa(vi.vivienda_ref_id, (vi[c] == 1).astype(np.int64)) for k, c in ENT.items()}
del vi

# ---------------------------------------------------------------- hogares
if ANIO == 2010:
    hc = ["hogar_ref_id", "vivienda_ref_id", "exph", "h1308", "h1409", "h1510", "h1712", "h2216",
          "h2819a", "h2819b", "h2819c"]
else:
    hc = ["hogar_ref_id", "vivienda_ref_id", "totpobh", "h13", "h14", "h16", "h18", "h20cp",
          "h24b", "h24c", "nbi_hac", "nbi_viv", "nbi_san", "nbi_esc", "nbi_sub", "nbi_tot"]
ho = leer("hogar.csv", hc)
ho = ho[ho.vivienda_ref_id < len(m_v_rix)]
ho["rix"] = m_v_rix[ho.vivienda_ref_id]
ho = ho[ho.rix >= 0].reset_index(drop=True)
H = int(ho.hogar_ref_id.max()) + 1
hid = ho.hogar_ref_id.to_numpy()
h_rix = np.full(H, -1, dtype=np.int64); h_rix[hid] = ho.rix
h_w = np.zeros(H); h_w[hid] = ho.exph if ANIO == 2010 else 1.0

# ---------------------------------------------------------------- personas (por partes)
P = {k: np.zeros(NR) for k in [
    "pob", "varones", "mujeres", "p0_14", "p60m", "p65m", "p10m", "analf10m", "p3m", "usacomp3m", "p3m_resp",
    "p20_29", "sec20_29", "secsolo20_29", "p14m", "ocup14m", "desoc14m",
    "pob_nbi", "p0_14_nbi",
    "p5_9", "asis5_9", "p10_14", "asis10_14", "p5_14", "asis5_14",
    "v14m", "vocup14m", "vdesoc14m", "m14m", "mocup14m", "mdesoc14m",
    "ocup20_24", "desoc20_24", "ocup25_29", "desoc25_29", "ocup30_34", "desoc30_34",
    "p25_54", "inac25_54", "v25_54", "vinac25_54", "m25_54", "minac25_54",
    "p18_64", "inac18_64", "v18_64", "vinac18_64", "m18_64", "minac18_64"]}
h_npers = np.zeros(H); h_nocup = np.zeros(H); h_nino = np.zeros(H); h_ninos014 = np.zeros(H)
h_jefe_baja = np.zeros(H, dtype=bool)

if ANIO == 2010:
    pc = ["hogar_ref_id", "p01", "p02", "p03", "p1707", "p1808", "p1909", "p2010", "p2111a", "p2212",
          "p2513", "p2614", "p2715", "p2816"]
else:
    pc = ["hogar_ref_id", "p01", "p02", "edad", "conasi", "p10", "p12", "mni", "condact"]

# Las personas de hogares que no son particulares (sin hogar asociado) quedan fuera, como en las tablas de hogar.
for n, ch in enumerate(leer("persona.csv", pc, chunk=3_000_000)):
    ch = ch[(ch.hogar_ref_id >= 0) & (ch.hogar_ref_id < H)]
    hh = ch.hogar_ref_id.to_numpy()
    ok = h_rix[hh] >= 0
    ch, hh = ch[ok], hh[ok]
    rix, w = h_rix[hh], h_w[hh]
    if ANIO == 2010:
        edad = ch.p03.to_numpy(); varon = ch.p02.to_numpy() == 1; mujer = ch.p02.to_numpy() == 2
        analf = ch.p1707.to_numpy() == 2
        usacomp = ch.p2212.to_numpy() == 1
        resp = np.isin(ch.p2212.to_numpy(), [1, 2])
        niv, comp = ch.p1909.to_numpy(), ch.p2010.to_numpy()
        secsolo = np.isin(niv, [4, 5]) & (comp == 1)
        sec = secsolo | np.isin(niv, [6, 7, 8])
        ocup = (ch.p2513.to_numpy() == 1) | (ch.p2614.to_numpy() == 1) | (ch.p2715.to_numpy() == 1)
        desoc = (~ocup) & (ch.p2816.to_numpy() == 1)
        noasiste = ch.p1808.to_numpy() != 1
        grado = ch.p2111a.to_numpy()
        baja = np.isin(niv, [0, 1]) | (np.isin(niv, [2, 3]) & (grado < 3))
    else:
        edad = ch.edad.to_numpy(); varon = ch.p02.to_numpy() == 2; mujer = ch.p02.to_numpy() == 1
        analf = np.zeros(len(ch), dtype=bool)  # el archivo 2022 no trae la pregunta de alfabetismo
        usacomp = np.zeros(len(ch), dtype=bool)  # el censo 2022 no pregunta el uso de computadora
        resp = np.zeros(len(ch), dtype=bool)
        mni = ch.mni.to_numpy().copy()   # maximo nivel de instruccion: 5 secundario completo, 6 a 11 superior
        # mni = 99 (ignorado) cuando se sabe el nivel pero no si se completo. Si el nivel es terciario,
        # universitario o posgrado, el secundario esta completo: se cuenta como superior incompleto.
        mni[(mni == 99) & np.isin(ch.p10.to_numpy(), [6, 7, 8])] = 6
        secsolo = mni == 5
        sec = (mni >= 5) & (mni <= 11)
        ca = ch.condact.to_numpy()
        ocup, desoc = ca == 1, ca == 2
        noasiste = ch.conasi.to_numpy() != 1
        nv, grado = ch.p10.to_numpy(), ch.p12.to_numpy()
        baja = (ch.conasi.to_numpy() == 3) | (nv == 1) | (np.isin(nv, [2, 3]) & (grado >= 0) & (grado < 3))
    jefe = ch.p01.to_numpy() == 1
    m14 = edad >= 14
    add = lambda k, m: np.add.at(P[k], rix[m], w[m])
    add("pob", np.ones(len(ch), bool)); add("varones", varon); add("mujeres", mujer)
    add("p0_14", edad <= 14); add("p60m", edad >= 60); add("p65m", edad >= 65)
    add("p10m", edad >= 10); add("analf10m", (edad >= 10) & analf)
    add("p3m", edad >= 3); add("usacomp3m", (edad >= 3) & usacomp); add("p3m_resp", (edad >= 3) & resp)
    e2029 = (edad >= 20) & (edad <= 29)
    add("p20_29", e2029); add("sec20_29", e2029 & sec); add("secsolo20_29", e2029 & secsolo)
    add("p14m", m14); add("ocup14m", m14 & ocup); add("desoc14m", m14 & desoc)
    asiste = ~noasiste
    for a, b in [(5, 9), (10, 14), (5, 14)]:
        e = (edad >= a) & (edad <= b)
        add(f"p{a}_{b}", e); add(f"asis{a}_{b}", e & asiste)
    add("v14m", m14 & varon); add("vocup14m", m14 & varon & ocup); add("vdesoc14m", m14 & varon & desoc)
    add("m14m", m14 & mujer); add("mocup14m", m14 & mujer & ocup); add("mdesoc14m", m14 & mujer & desoc)
    for a, b in [(20, 24), (25, 29), (30, 34)]:
        e = (edad >= a) & (edad <= b)
        add(f"ocup{a}_{b}", e & ocup); add(f"desoc{a}_{b}", e & desoc)
    e = (edad >= 25) & (edad <= 54); inac = ~(ocup | desoc)
    add("p25_54", e); add("inac25_54", e & inac)
    add("v25_54", e & varon); add("vinac25_54", e & varon & inac)
    add("m25_54", e & mujer); add("minac25_54", e & mujer & inac)
    e = (edad >= 18) & (edad <= 64)                       # inactividad en edad de trabajar (18 a 64)
    add("p18_64", e); add("inac18_64", e & inac)
    add("v18_64", e & varon); add("vinac18_64", e & varon & inac)
    add("m18_64", e & mujer); add("minac18_64", e & mujer & inac)
    np.add.at(h_npers, hh, 1); np.add.at(h_nocup, hh, ocup & m14)
    np.add.at(h_nino, hh, (edad >= 6) & (edad <= 12) & noasiste)
    np.add.at(h_ninos014, hh, edad <= 14)
    h_jefe_baja[hh[jefe & baja]] = True
    print("  personas, parte", n + 1, flush=True)

# ---------------------------------------------------------------- indicadores de hogar
hs = ho
i = hs.hogar_ref_id.to_numpy()
hs["w"] = h_w[i]; hs["npers"] = h_npers[i]; hs["nocup"] = h_nocup[i]
hs["tipo"] = m_v_tipo[hs.vivienda_ref_id]
hs["viv_nbi"] = np.isin(hs.tipo, VIV_NBI)
hs["viv_prec"] = np.isin(hs.tipo, VIV_PREC)
hs["esc"] = h_nino[i] > 0
ratio = np.where(hs.nocup > 0, hs.npers / np.maximum(hs.nocup, 1), np.inf)
hs["sub"] = h_jefe_baja[i] & np.isfinite(ratio) & (ratio >= 4)          # sin contar hogares sin ocupados
hs["sub_sin_ocup"] = h_jefe_baja[i] & (ratio >= 4)                        # contandolos
if ANIO == 2010:
    cuartos = hs.h2216.to_numpy()
    hs["hac"] = (cuartos > 0) & (hs.npers > 3 * cuartos)
    hs["san"] = hs.h1510 == 2
    agua_dentro, agua_red, desague = hs.h1308, hs.h1409, hs.h1712
    hs["heladera"], hs["compu"] = hs.h2819a == 1, hs.h2819b == 1
    hs["celular"] = hs.h2819c == 1
else:
    hs["hac"] = hs.h20cp == 6
    hs["san"] = hs.h16 == 0           # sin bano (h16 = cantidad de banos; 0 = no tiene)
    agua_dentro, agua_red, desague = hs.h13, hs.h14, hs.h18
    hs["heladera"] = np.zeros(len(hs), dtype=bool)   # el censo 2022 no pregunta por heladera
    hs["compu"] = hs.h24c == 1                         # h24c: computadora, tablet
    hs["celular"] = hs.h24b == 1                       # h24b: celular CON internet (no comparable con 2010)
    for k in ["nbi_hac", "nbi_viv", "nbi_san", "nbi_esc", "nbi_sub", "nbi_tot"]:
        hs["of_" + k] = hs[k] == 1
# Calidad de conexiones a servicios basicos (definicion INDEC): satisfactoria = agua de red publica y desague
# a cloaca; basica = agua de red publica y desague a camara septica y pozo ciego; insuficiente = el resto.
sat = (agua_red == 1) & (desague == 1)
bas = (agua_red == 1) & (desague == 2)
hs["incal"] = np.where(sat, 1, np.where(bas, 2, 3))
hs["nbi"] = hs[["hac", "viv_nbi", "san", "esc", "sub"]].any(axis=1)
for k in ENT:
    hs["ent_" + k] = m_v_ent[k][hs.vivienda_ref_id] == 1
hs["en_goya"] = m_v_goya[hs.vivienda_ref_id] == 1
hs["en_cab"] = m_v_cab[hs.vivienda_ref_id] == 1
hs["agua_dentro"], hs["agua_terreno"], hs["agua_fuera"] = agua_dentro == 1, agua_dentro == 2, agua_dentro == 3
for k, v in {"red": 1, "bomba_motor": 2, "bomba_manual": 3, "pozo": 4}.items():
    hs["proc_" + k] = agua_red == v
hs["proc_otra"] = agua_red >= 5
for k, v in {"cloaca": 1, "camara": 2, "pozo_ciego": 3, "hoyo": 4}.items():
    hs["des_" + k] = desague == v
hs["con_inodoro"] = desague.between(1, 4)
for k, v in {"sat": 1, "bas": 2, "insuf": 3}.items():
    hs["incal_" + k] = hs.incal == v

R = pd.DataFrame({"radio": radios})
R["dpto"] = R.radio // 10000
R["prov"] = R.radio // 10000000
for k, v in P.items():
    R[k] = v
w, rix = hs.w.to_numpy(), hs.rix.to_numpy()
R["hogares"] = np.bincount(rix, w, NR)
# viviendas habitadas por hogares particulares (peso: el del primer hogar de la vivienda)
vv = hs.groupby("vivienda_ref_id").agg(nhog=("hogar_ref_id", "size"), w=("w", "first"), rix=("rix", "first"))
R["viviendas"] = np.bincount(vv.rix, vv.w, NR)
R["viv_2mas_hog"] = np.bincount(vv.rix, vv.w * (vv.nhog >= 2), NR)
R["pers_hog"] = np.bincount(rix, w * hs.npers.to_numpy(), NR)
ind = ["en_goya", "en_cab", "celular"] + ["ent_" + k for k in ENT] + ["nbi", "viv_nbi", "viv_prec", "san", "hac", "esc", "sub", "sub_sin_ocup", "heladera", "compu",
       "agua_dentro", "agua_terreno", "agua_fuera", "proc_red", "proc_bomba_motor", "proc_bomba_manual",
       "proc_pozo", "proc_otra", "des_cloaca", "des_camara", "des_pozo_ciego", "des_hoyo", "con_inodoro",
       "incal_sat", "incal_bas", "incal_insuf"]
if ANIO == 2022:
    ind += ["of_nbi_hac", "of_nbi_viv", "of_nbi_san", "of_nbi_esc", "of_nbi_sub", "of_nbi_tot"]
for k in ind:
    R["h_" + k] = np.bincount(rix, w * hs[k].to_numpy(), NR)
nbi_col = "of_nbi_tot" if ANIO == 2022 else "nbi"
R["pob_nbi"] = np.bincount(rix, w * hs.npers.to_numpy() * hs[nbi_col].to_numpy(), NR)
R["p0_14_nbi"] = np.bincount(rix, w * h_ninos014[hs.hogar_ref_id.to_numpy()] * hs[nbi_col].to_numpy(), NR)
R.to_csv(os.path.join(OUT, f"radios{ANIO}.csv"), index=False)


# ---------------------------------------------------------------- resumen
import indicadores_wisconsin as _iw
_iw.ANIO = ANIO
tabla = _iw.tabla


if __name__ == "__main__":
    cols = [c for c in R.columns if c not in ("radio", "dpto", "prov")]
    res = pd.DataFrame({
        "Argentina": tabla(R[cols].sum()),
        NOMBRE_PROV: tabla(R.loc[R.prov == PROV_CTES, cols].sum()),
        "Goya": tabla(R.loc[R.dpto == DPTO_GOYA, cols].sum()),
    }).round(2)
    res.to_csv(os.path.join(OUT, f"resumen{ANIO}.csv"))
    pd.set_option("display.width", 200)
    print(res.to_string())

# ---------------------------------------------------------------- NBI por hogar (para el analisis de migracion)
if os.environ.get("NBI_HOGAR"):
    nb = hs["of_nbi_tot"] if ANIO == 2022 else hs["nbi"]
    pd.DataFrame({"hogar_ref_id": hs.hogar_ref_id.to_numpy(), "nbi": nb.to_numpy().astype(np.int8),
                  "radio": radios[hs.rix.to_numpy()] if "rix" in hs else -1,
                  "en_goya": hs.en_goya.to_numpy().astype(np.int8),
                  "en_cab": hs.en_cab.to_numpy().astype(np.int8)}).to_parquet(os.path.join(OUT, f"nbi_hogar{ANIO}.parquet"))
    print("NBI por hogar guardado")
