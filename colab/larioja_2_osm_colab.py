# ===== CELDA 2 - OPENSTREETMAP DE TODA LA RIOJA (calles, rutas, rios, localidades, referencias, salud, escuelas) =====
# Pegar en UNA celda de Colab y ejecutar. Tarda 1 a 2 horas (unas 100 consultas a Overpass).
# Si se corta, volver a ejecutar: saltea lo que ya bajo. Al final baja larioja_osm.zip (alrededor de 40 MB).
import os, time, json, zipfile, requests

OUT = "larioja_osm"; os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (investigacion censo La Rioja)"}
ESPEJOS = ["https://overpass.kumi.systems/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
           "https://overpass-api.de/api/interpreter"]
# departamento: (oeste, sur, este, norte del departamento, oeste, sur, este, norte de la ciudad cabecera)
DPTOS = {
    46007: (-67.0241, -28.8518, -66.3504, -28.2668, -66.8430, -28.5868, -66.7780, -28.5225),  # Arauco
    46014: (-67.1024, -30.1858, -65.5403, -28.7315, -66.9835, -29.4896, -66.7639, -29.3589),  # Capital
    46021: (-67.143, -29.1743, -66.7355, -28.6032, -66.9643, -28.8211, -66.9081, -28.7857),  # Castro Barros
    46028: (-69.0342, -29.9772, -67.6134, -28.9708, -68.5940, -29.5513, -68.1916, -29.2890),  # General Felipe Varela
    46035: (-66.5023, -30.5259, -65.4143, -29.826, -66.3435, -30.4057, -66.2894, -30.3337),  # Chamical
    46042: (-67.8591, -29.8184, -66.9771, -29.0139, -67.5428, -29.5199, -67.4470, -29.1253),  # Chilecito
    46049: (-67.878, -29.0146, -67.1757, -28.3065, -67.5532, -28.9641, -67.5013, -28.8793),  # Famatina
    46056: (-67.3298, -30.7395, -66.3703, -29.8285, -66.5484, -30.5235, -66.5123, -30.4895),  # Ángel Vicente Peñaloza
    46063: (-66.4213, -30.7529, -65.497, -30.3704, -66.2876, -30.6539, -66.2290, -30.6035),  # General Belgrano
    46070: (-67.2121, -31.0952, -66.3267, -30.6191, -66.6296, -30.8257, -66.5828, -30.7915),  # General Juan Facundo Quiroga
    46077: (-69.6558, -29.2237, -67.8364, -28.2007, -68.2692, -29.0794, -68.1819, -28.9653),  # General Lamadrid
    46084: (-66.4908, -31.3688, -65.6504, -30.7472, -66.0211, -31.0302, -65.9660, -30.9859),  # General Ortiz de Ocampo
    46091: (-66.8496, -32.0018, -65.7697, -31.2026, -66.2584, -31.5925, -66.2131, -31.5542),  # General San Martín
    46098: (-69.4373, -29.0074, -67.8256, -27.7546, -68.2279, -28.7723, -68.1952, -28.7373),  # Vinchina
    46105: (-67.9971, -30.5594, -66.8555, -29.6554, -66.9002, -30.0619, -66.8627, -30.0259),  # Independencia
    46112: (-67.1009, -31.8264, -66.2613, -31.0835, -66.6151, -31.3710, -66.5635, -31.3136),  # Rosario Vera Peñaloza
    46119: (-67.4501, -28.9049, -66.9446, -28.2551, -67.1355, -28.4698, -67.0576, -28.3582),  # San Blas de Los Sauces
    46126: (-67.224, -29.4327, -66.8626, -28.8476, -67.0428, -29.3264, -67.0052, -29.2634),  # Sanagasta
}
PROV = (np.float64(-69.76), np.float64(-32.1), np.float64(-65.31), np.float64(-27.65))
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
        print(d, nom, bajar(q, f"{OUT}/{d}/{nom}.json"), flush=True)

W, S, E, N = PROV
print("salud", bajar(f'[out:json][timeout:600];(nwr["amenity"~"hospital|clinic|doctors|health_post"]({S},{W},{N},{E});'
                     f'nwr["healthcare"]({S},{W},{N},{E}););out center tags;', f"{OUT}/osm_salud_provincia.json"))
print("escuelas", bajar(f'[out:json][timeout:600];(nwr["amenity"~"school|kindergarten|college"]({S},{W},{N},{E}););out center tags;',
                        f"{OUT}/osm_escuelas_provincia.json"))

fallos = [os.path.join(r, f) for r, _, fs in os.walk(OUT) for f in fs if os.path.getsize(os.path.join(r, f)) < 50]
print("archivos que fallaron:", len(fallos), "(si hay, volver a ejecutar la celda)")
with zipfile.ZipFile("larioja_osm.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for r, _, fs in os.walk(OUT):
        for f in fs:
            z.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), OUT))
print("LISTO -> larioja_osm.zip", round(os.path.getsize("larioja_osm.zip") / 1e6, 1), "MB")
from google.colab import files
try:
    files.download("larioja_osm.zip")
except Exception as ex:
    print("No se pudo bajar automaticamente:", ex)
print("Si no se descarga: icono de carpeta a la izquierda -> larioja_osm.zip -> tres puntitos -> Descargar")
