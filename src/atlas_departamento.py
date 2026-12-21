# -*- coding: utf-8 -*-
"""Arma los atlas de un departamento de la provincia: primero las paginas del departamento entero y despues las de cada
area urbana de sus municipios que vale la pena mapear (areas.py, data/provincias/<prov>/areas_urbanas.csv).
Cada script de mapas se corre una vez con ESCALAS=departamento y una vez por area con ESCALAS=ciudad AREA=<localidad>;
despues se juntan los PDF y se comprimen las imagenes de las paginas rurales.
Uso: MUNICIPIO=<departamento> python src/atlas_departamento.py [atlas ...]
     atlas: mejorado2010 nuevo2022 comparable2022 comparados social escolar (por defecto, todos)
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, sys, subprocess, tempfile
import pikepdf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import M
import areas

P = f"data/provincias/{PROV}/cartografia"
R10 = f"salidas/provincias/{PROV}/radios2010_completo.csv"
N = M["nombre"].replace(" ", "_")
k = os.environ["MUNICIPIO"]
DEST = os.path.join("atlas", k); os.makedirs(DEST, exist_ok=True)
TMP = tempfile.mkdtemp()
ATLAS = {
    "mejorado2010": (["src/mapas_goya.py", "2010", f"{P}/radios2010_prov.shp", "{pdf}"], {"RADIOS": R10}, f"Atlas_{N}_2010_metodo_mejorado.pdf"),
    "nuevo2022": (["src/mapas_goya.py", "2022", f"{P}/radios2022_prov.shp", "{pdf}", "LINK"], {}, f"Atlas_{N}_2022_metodo_nuevo.pdf"),
    "comparable2022": (["src/mapas_wisconsin.py", "2022", "salidas/nacional/radios2022.csv", f"{P}/radios2010_prov.shp", "{pdf}",
                        f"{P}/radios2022_prov.shp"], {}, f"Atlas_{N}_2022_comparable_2010.pdf"),
    "comparados": (["src/mapas_comparados.py", f"{P}/radios2010_prov.shp", f"{P}/radios2022_prov.shp", "{pdf}"],
                   {"RADIOS2010": R10}, f"Mapas_{N}_comparados_2010_2022.pdf"),
    "social": (["src/mapas_social.py"], {}, f"Atlas_social_{N}.pdf"),
    "escolar": (["src/mapas_escolares.py"], {}, f"Atlas_escolar_{N}_2022.pdf"),
}
SALIDA_FIJA = {"social": f"salidas/{k}/Atlas_social_{N}.pdf", "escolar": f"salidas/{k}/Atlas_escolar_{N}_2022.pdf"}
if __name__ == "__main__":
    pedidos = sys.argv[1:] or list(ATLAS)
    lista = areas.areas_del_departamento(M["dpto"])
    print(M["nombre"], "- areas urbanas:", ", ".join(lista.localidad), flush=True)
    base = dict(os.environ, RASTER_DPTO="1", SIMPLIFICAR="10")
    for a in pedidos:
        args, extra, nombre = ATLAS[a]
        partes = []
        corridas = [("departamento", None)] + [("ciudad", int(c)) for c in lista.codloc]
        for esc, cod in corridas:
            pdf = os.path.join(TMP, f"{a}_{esc}_{cod}.pdf")
            env = dict(base, **extra, ESCALAS=esc)
            env.pop("AREA", None)
            if cod:
                env["AREA"] = str(cod)
            r = subprocess.run([sys.executable] + [x.replace("{pdf}", pdf) for x in args], env=env, capture_output=True, text=True)
            hecho = SALIDA_FIJA.get(a, pdf)
            if r.returncode != 0 or not os.path.exists(hecho):
                print(f"  {a} {esc} {cod}: ERROR\n", r.stderr[-800:]); continue
            if a in SALIDA_FIJA:
                os.replace(hecho, pdf)
            partes.append(pdf)
        if not partes:
            continue
        junto = pikepdf.new()
        for p_ in partes:
            junto.pages.extend(pikepdf.open(p_).pages)
        crudo = os.path.join(TMP, f"{a}_junto.pdf"); junto.save(crudo)
        subprocess.run([sys.executable, "src/comprimir_pdf.py", crudo, os.path.join(DEST, nombre), "65"], capture_output=True)
        print(f"  {nombre}: {len(junto.pages)} paginas, {os.path.getsize(os.path.join(DEST, nombre)) / 1e6:.1f} MB", flush=True)
