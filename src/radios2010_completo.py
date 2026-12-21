"""Arma la tabla por radio de Goya 2010 a partir del censo COMPLETO (REDATAM CPV2010B), con los mismos
nombres de columnas que replica_wisconsin.py, para usarla en los mapas y tablas."""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os
import sys
import pandas as pd
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from leer_redatam import leer_todo
from config import M, SAL, DATA, NAC   # municipio elegido (variable de entorno MUNICIPIO)

# carpeta con las tablas del REDATAM y archivo de salida (por defecto, las de Goya)
CARPETA = sys.argv[1] if len(sys.argv) > 1 else f"{DATA}/redatam2010"
SALIDA = sys.argv[2] if len(sys.argv) > 2 else f"{SAL}/radios2010_completo.csv"
T = leer_todo(CARPETA)
R = pd.DataFrame(index=T["sexo"].index)
# tabla que todavia no se bajo: queda vacia (NaN) y el mapa de ese indicador se omite
c = lambda n, col: T[n][col].reindex(R.index).fillna(0) if n in T else pd.Series(np.nan, index=R.index)
tot = lambda n: c(n, "Total")
R["pob"], R["varones"], R["mujeres"] = tot("sexo"), c("sexo", "Varón"), c("sexo", "Mujer")
R["p0_14"], R["p60m"] = tot("pob_0a14"), tot("pob_60mas")
e = T["edad_quinquenal"].reindex(R.index).fillna(0)
R["p65m"] = e[["65-69", "70-74", "75-79", "80-84", "85-89", "90-94", "95 y más"]].sum(axis=1)
R["p10m"], R["analf10m"] = tot("alfabetismo_10mas"), c("alfabetismo_10mas", "No")
R["p3m"], R["usacomp3m"] = tot("computadora_3mas"), c("computadora_3mas", "Sí")
m = T["mni_20a29"].reindex(R.index).fillna(0)
R["p20_29"] = m["Total"]
R["secsolo20_29"] = m["Secundario completo"]
R["sec20_29"] = m[["Secundario completo", "Superior no universitario completo", "Superior no universitario incompleto",
                   "Universtiario completo", "Universitario incompleto"]].sum(axis=1)
for a, b in [(5, 9), (10, 14)]:
    R[f"p{a}_{b}"], R[f"asis{a}_{b}"] = tot(f"asistencia_{a}a{b}"), c(f"asistencia_{a}a{b}", "Asiste")
R["p5_14"], R["asis5_14"] = R.p5_9 + R.p10_14, R.asis5_9 + R.asis10_14
for suf, n in [("", "condact"), ("v", "condact_varones"), ("m", "condact_mujeres")]:
    R[f"{suf}p14m" if suf == "" else f"{suf}14m"] = tot(n)
    R[f"{suf}ocup14m"], R[f"{suf}desoc14m"] = c(n, "Ocupado"), c(n, "Desocupado")
for a, b in [(20, 24), (25, 29), (30, 34)]:
    R[f"ocup{a}_{b}"], R[f"desoc{a}_{b}"] = c(f"condact_{a}a{b}", "Ocupado"), c(f"condact_{a}a{b}", "Desocupado")
R["p25_54"], R["inac25_54"] = tot("condact_25a54"), c("condact_25a54", "Inactivo")
if "condact_18a64" in T:      # inactividad de 18 a 64 (total, varones y mujeres)
    R["p18_64"], R["inac18_64"] = tot("condact_18a64"), c("condact_18a64", "Inactivo")
    R["v18_64"], R["vinac18_64"] = tot("condact_18a64_varones"), c("condact_18a64_varones", "Inactivo")
    R["m18_64"], R["minac18_64"] = tot("condact_18a64_mujeres"), c("condact_18a64_mujeres", "Inactivo")
# hogares
R["hogares"] = tot("algunbi")
R["h_nbi"] = c("algunbi", "Hogares con NBI")
for k, n in [("viv_nbi", "nbi1_vivienda"), ("san", "nbi2_sanitarias"), ("hac", "nbi3_hacinamiento"),
             ("esc", "nbi4_escolar"), ("sub", "nbi5_subsistencia")]:
    R["h_" + k] = c(n, "Cumple condición")
R["h_incal_sat"], R["h_incal_bas"], R["h_incal_insuf"] = c("conexiones", "Satisfactoria"), c("conexiones", "Básica"), c("conexiones", "Insuficiente")
R["h_agua_dentro"] = c("agua_tenencia", "Por cañeria dentro de la vivienda")
R["h_agua_terreno"] = c("agua_tenencia", "Fuera de la vivienda pero dentro del terreno")
R["h_agua_fuera"] = c("agua_tenencia", "Fuera del terreno")
R["h_proc_red"] = c("agua_procedencia", "Red pública")
R["h_proc_bomba_motor"] = c("agua_procedencia", "Perforación con bomba a motor")
R["h_proc_bomba_manual"] = c("agua_procedencia", "Perforación con bomba manual")
R["h_proc_pozo"] = c("agua_procedencia", "Pozo")
R["h_proc_otra"] = c("agua_procedencia", "Transporte por cisterna") + c("agua_procedencia", "Agua de lluvia, río, canal, arroyo o acequia")
R["h_des_cloaca"] = c("desague", "A red pública (cloaca)")
R["h_des_camara"] = c("desague", "A cámara séptica y pozo ciego")
R["h_des_pozo_ciego"] = c("desague", "Sólo a pozo ciego")
R["h_des_hoyo"] = c("desague", "A hoyo, excavación en la tierra, etc.")
R["h_con_inodoro"] = tot("desague")
R["h_heladera"], R["h_compu"], R["h_celular"] = c("heladera", "Sí"), c("computadora", "Sí"), c("celular", "Sí")
tv = T["tipo_vivienda"].reindex(R.index).fillna(0)
R["h_viv_prec"] = tv[["Rancho", "Casilla", "Pieza en inquilinato", "Pieza en hotel familiar o pensión",
                      "Local no construido para habitación", "Vivienda móvil"]].sum(axis=1)
ph = T["personas_hogar"].reindex(R.index).fillna(0)
R["pers_hog"] = tot("pob_en_hogares") if "pob_en_hogares" in T else sum(ph[str(i)] * i for i in range(1, 8)) + ph["8 o más"] * 8.5
if "pob_nbi" in T:
    R["pob_nbi"], R["p0_14_nbi"] = tot("pob_nbi"), tot("pob_0a14_nbi")
    R["v25_54"], R["vinac25_54"] = tot("condact_25a54_varones"), c("condact_25a54_varones", "Inactivo")
    R["m25_54"], R["minac25_54"] = tot("condact_25a54_mujeres"), c("condact_25a54_mujeres", "Inactivo")
# viviendas (el entorno se releva por vivienda)
R["viviendas"] = tot("hogares_por_vivienda")
R["viv_2mas_hog"] = c("hogares_por_vivienda", "Viviendas con dos o más hogares")
for k, n, si in [("recoleccion", "recoleccion", "Sí"), ("transporte", "transporte", "Si"), ("pavimento", "pavimento", "Sí"),
                 ("boca_tormenta", "boca_tormenta", "Sí"), ("alumbrado", "alumbrado", "Sí")]:
    # proporcion de viviendas con el servicio aplicada a los hogares del radio
    R["h_ent_" + k] = c(n, si) / tot(n).replace(0, float("nan")) * R.hogares
R = R.reset_index()
R["dpto"], R["prov"] = R.radio // 10000, R.radio // 10000000
# zona urbana: la de la muestra 2010 (vivienda en la localidad cabecera del departamento)
Mu = pd.read_csv(f"{NAC}/radios2010.csv")
Mu = Mu[["radio", "h_en_goya", "hogares"] + (["h_en_cab"] if "h_en_cab" in Mu else [])]
R = R.merge(Mu.rename(columns={"hogares": "_hm"}), on="radio", how="left")
for k in ("h_en_goya", "h_en_cab"):
    if k in R:
        R[k] = (R[k] / R._hm) * R.hogares   # NaN: radio sin hogares en la muestra
R = R.drop(columns="_hm")
R.to_csv(SALIDA, index=False)
print(R.shape, "| poblacion:", int(R.pob.sum()), "| hogares:", int(R.hogares.sum()))
