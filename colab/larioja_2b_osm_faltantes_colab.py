# ===== LA RIOJA - OPENSTREETMAP: SOLO LO QUE FALTO =====
# Pegar en UNA celda de Colab y ejecutar. Baja solo las 13 consultas que fallaron (incluye las calles de Capital).
# Si alguna vuelve a decir FALLO, ejecutar de nuevo: saltea lo que ya bajo. Al final baja larioja_osm_faltantes.zip.
import os, time, json, zipfile, requests

OUT = "larioja_osm_faltantes"; os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "censo-larioja/1.0 (investigacion academica)", "Accept": "*/*"}
ESPEJOS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
           "https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
DPTOS = {
    46007: (-67.0241, -28.8518, -66.3504, -28.2668, -66.8430, -28.5868, -66.7780, -28.5225),  # Arauco
    46014: (-67.1024, -30.1858, -65.5403, -28.7315, -66.9835, -29.4896, -66.7639, -29.3589),  # Capital
    46021: (-67.143, -29.1743, -66.7355, -28.6032, -66.9643, -28.8211, -66.9081, -28.7857),  # Castro Barros
    46028: (-69.0342, -29.9772, -67.6134, -28.9708, -68.5940, -29.5513, -68.1916, -29.2890),  # General Felipe Varela
    46049: (-67.878, -29.0146, -67.1757, -28.3065, -67.5532, -28.9641, -67.5013, -28.8793),  # Famatina
    46063: (-66.4213, -30.7529, -65.497, -30.3704, -66.2876, -30.6539, -66.2290, -30.6035),  # General Belgrano
    46077: (-69.6558, -29.2237, -67.8364, -28.2007, -68.2692, -29.0794, -68.1819, -28.9653),  # General Lamadrid
    46091: (-66.8496, -32.0018, -65.7697, -31.2026, -66.2584, -31.5925, -66.2131, -31.5542),  # General San Martín
    46119: (-67.4501, -28.9049, -66.9446, -28.2551, -67.1355, -28.4698, -67.0576, -28.3582),  # San Blas de Los Sauces
}
FALTAN = {46007: ['osm_red_vial', 'osm_referencias_ciudad'], 46014: ['osm_red_vial', 'osm_lugares_dpto'], 46021: ['osm_referencias_ciudad'], 46028: ['osm_red_vial'], 46049: ['osm_lugares_dpto', 'osm_referencias_ciudad'], 46063: ['osm_red_vial'], 46077: ['osm_referencias_ciudad'], 46091: ['osm_agua_dpto'], 46119: ['osm_lugares_dpto']}
SIN_PEATONAL = 'footway|steps|cycleway|bridleway|construction|proposed|platform|corridor|elevator|path'


def consultas(W, S, E, N, w, s, e, n):
    b, c = f"({S},{W},{N},{E})", f"({s},{w},{n},{e})"
    return {
        "osm_red_vial": f'[out:json][timeout:900];way["highway"]["highway"!~"{SIN_PEATONAL}"]{b};out geom tags;',
        "osm_agua_dpto": f'[out:json][timeout:900];(way["natural"="water"]{b};relation["natural"="water"]{b};'
                         f'way["waterway"~"^(river|riverbank|canal)$"]{b};relation["waterway"~"^(river|riverbank)$"]{b};);out geom tags;',
        "osm_lugares_dpto": f'[out:json][timeout:300];node["place"~"^(city|town|village|hamlet|suburb|neighbourhood)$"]{b};out tags;',
        "osm_referencias_ciudad": f'[out:json][timeout:300];(nwr["amenity"~"^(hospital|clinic|school|college|university|townhall|police|fire_station|bus_station|place_of_worship|marketplace)$"]{c};'
                                  f'nwr["leisure"~"^(park|stadium|sports_centre)$"]{c};nwr["landuse"="cemetery"]{c};);out geom tags;',
    }


def bajar(q, archivo):
    if os.path.exists(archivo) and os.path.getsize(archivo) > 50:
        return "ya estaba"
    for i, url in enumerate(ESPEJOS * 3):
        try:
            r = requests.post(url, data={"data": q}, headers=H, timeout=1000)
            if r.status_code == 200 and r.text.lstrip().startswith("{"):
                open(archivo, "w").write(r.text)
                return f"{len(r.json()['elements'])} elementos"
            print("     ", r.status_code, url.split("/")[2])
        except Exception as ex:
            print("     ", type(ex).__name__, url.split("/")[2])
        time.sleep(20 + 10 * i)
    return "FALLO"


for d, bb in DPTOS.items():
    os.makedirs(f"{OUT}/{d}", exist_ok=True)
    for nom, q in consultas(*bb).items():
        if nom in FALTAN[d]:
            print(d, nom, bajar(q, f"{OUT}/{d}/{nom}.json"), flush=True)

fallos = [(d, n) for d, ns in FALTAN.items() for n in ns
          if not (os.path.exists(f"{OUT}/{d}/{n}.json") and os.path.getsize(f"{OUT}/{d}/{n}.json") > 50)]
print("siguen faltando:", fallos if fallos else "ninguno")
with zipfile.ZipFile("larioja_osm_faltantes.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for r, _, fs in os.walk(OUT):
        for f in fs:
            z.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), OUT))
print("LISTO -> larioja_osm_faltantes.zip", round(os.path.getsize("larioja_osm_faltantes.zip") / 1e6, 1), "MB")
try:
    from google.colab import files; files.download("larioja_osm_faltantes.zip")
except Exception as ex:
    print("No se pudo bajar automaticamente:", ex)
print("Si no se descarga: icono de carpeta a la izquierda -> larioja_osm_faltantes.zip -> tres puntitos -> Descargar")
