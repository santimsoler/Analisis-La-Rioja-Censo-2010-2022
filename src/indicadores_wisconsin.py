# -*- coding: utf-8 -*-
"""Indicadores del estudio de Wisconsin a partir de los conteos por radio (radios{anio}.csv) sumados sobre un area."""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import numpy as np
import pandas as pd

ANIO = 2010


def pct(a, b):
    return 100 * a / b if b else np.nan


def tabla(R):
    pct = lambda a, b: 100 * a / b
    t = {}
    t["Poblacion total"] = R.pob
    t["% poblacion 0 a 14 anos"] = pct(R.p0_14, R.pob)
    t["% poblacion 60 anos y mas"] = pct(R.p60m, R.pob)
    t["% poblacion 65 anos y mas"] = pct(R.p65m, R.pob)
    t["% varones"] = pct(R.varones, R.pob)
    t["% mujeres"] = pct(R.mujeres, R.pob)
    t["Tasa de analfabetismo (10 anos y mas)"] = pct(R.analf10m, R.p10m)
    t["% 3 anos y mas que utiliza computadora"] = pct(R.usacomp3m, R.p3m)
    t["% 3 anos y mas que utiliza computadora (sobre respuestas)"] = pct(R.usacomp3m, R.p3m_resp)
    t["% 20-29 con secundario completo o mas"] = pct(R.sec20_29, R.p20_29)
    t["% 20-29 con secundario completo (maximo nivel)"] = pct(R.secsolo20_29, R.p20_29)
    t["Hogares con NBI"] = pct(R.h_nbi, R.hogares)
    t["  vivienda inadecuada"] = pct(R.h_viv_nbi, R.hogares)
    t["  vivienda precaria (con rancho)"] = pct(R.h_viv_prec, R.hogares)
    t["  condiciones sanitarias inadecuadas"] = pct(R.h_san, R.hogares)
    t["  hacinamiento critico"] = pct(R.h_hac, R.hogares)
    t["  asistencia escolar"] = pct(R.h_esc, R.hogares)
    t["  capacidad de subsistencia"] = pct(R.h_sub, R.hogares)
    t["  capacidad de subsistencia (con hogares sin ocupados)"] = pct(R.h_sub_sin_ocup, R.hogares)
    if "h_of_nbi_tot" in R:
        t["Hogares con NBI (INDEC 2022)"] = pct(R.h_of_nbi_tot, R.hogares)
        t["  vivienda (INDEC 2022)"] = pct(R.h_of_nbi_viv, R.hogares)
        t["  sanitarias (INDEC 2022)"] = pct(R.h_of_nbi_san, R.hogares)
        t["  hacinamiento (INDEC 2022)"] = pct(R.h_of_nbi_hac, R.hogares)
        t["  asistencia escolar (INDEC 2022)"] = pct(R.h_of_nbi_esc, R.hogares)
        t["  subsistencia (INDEC 2022)"] = pct(R.h_of_nbi_sub, R.hogares)
    t["Tasa de desocupacion"] = pct(R.desoc14m, R.ocup14m + R.desoc14m)
    t["Tasa de empleo"] = pct(R.ocup14m, R.p14m)
    t["Tasa de actividad"] = pct(R.ocup14m + R.desoc14m, R.p14m)
    for a, b, et in [("inac18_64", "p18_64", "18 a 64"), ("minac18_64", "m18_64", "mujeres 18 a 64"),
                     ("vinac18_64", "v18_64", "varones 18 a 64"), ("inac25_54", "p25_54", "25 a 54 (Wisconsin)"),
                     ("minac25_54", "m25_54", "mujeres 25 a 54 (Wisconsin)"), ("vinac25_54", "v25_54", "varones 25 a 54 (Wisconsin)")]:
        if a in R:
            t[f"% inactivos {et}"] = pct(R[a], R[b])
    t["Personas por vivienda"] = R.pers_hog / R.viviendas
    t["Hogares por vivienda"] = R.hogares / R.viviendas
    t["Conexiones: satisfactoria"] = pct(R.h_incal_sat, R.hogares)
    t["Conexiones: basica"] = pct(R.h_incal_bas, R.hogares)
    t["Conexiones: insuficiente"] = pct(R.h_incal_insuf, R.hogares)
    t["Agua por caneria dentro de la vivienda"] = pct(R.h_agua_dentro, R.hogares)
    t["Agua fuera de la vivienda, dentro del terreno"] = pct(R.h_agua_terreno, R.hogares)
    t["Agua fuera del terreno"] = pct(R.h_agua_fuera, R.hogares)
    t["Agua de red publica"] = pct(R.h_proc_red, R.hogares)
    t["Perforacion con bomba a motor"] = pct(R.h_proc_bomba_motor, R.hogares)
    t["Perforacion con bomba manual"] = pct(R.h_proc_bomba_manual, R.hogares)
    t["Pozo"] = pct(R.h_proc_pozo, R.hogares)
    t["Cisterna, lluvia, rio u otra"] = pct(R.h_proc_otra, R.hogares)
    t["Desague a red publica (cloaca) [hogares con inodoro]"] = pct(R.h_des_cloaca, R.h_con_inodoro)
    t["Desague a camara septica y pozo ciego"] = pct(R.h_des_camara, R.h_con_inodoro)
    t["Desague solo a pozo ciego"] = pct(R.h_des_pozo_ciego, R.h_con_inodoro)
    t["Desague a hoyo, excavacion, etc."] = pct(R.h_des_hoyo, R.h_con_inodoro)
    t["Hogares con heladera"] = pct(R.h_heladera, R.hogares)
    t["Hogares con computadora"] = pct(R.h_compu, R.hogares)
    t["Viviendas con 2 o mas hogares"] = pct(R.viv_2mas_hog, R.viviendas)
    if ANIO == 2022:   # preguntas que el censo 2022 no hizo
        for k in ["Tasa de analfabetismo (10 anos y mas)", "% 3 anos y mas que utiliza computadora",
                  "% 3 anos y mas que utiliza computadora (sobre respuestas)", "Hogares con heladera"]:
            t[k] = np.nan
    return pd.Series(t)


