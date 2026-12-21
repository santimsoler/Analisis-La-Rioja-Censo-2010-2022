# ===== CELDA 5 - BARRIOS DE TODA LA RIOJA: OpenStreetMap (por departamento) + RENABAP (barrios populares) =====
# Pegar en UNA celda de Colab y ejecutar. Tarda 20 a 40 minutos. Si se corta, volver a ejecutar: saltea lo que ya bajo.
# Al final baja larioja_barrios.zip. (Las ordenanzas del HCD de Goya y las PNC del BESS siguen en la celda de barrios de Goya.)
import os, time, json, requests

OUT = "larioja_barrios"; os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (investigacion censo La Rioja)"}
ESPEJOS = ["https://overpass.kumi.systems/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
           "https://overpass-api.de/api/interpreter"]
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


def bajar(q, archivo):
    if os.path.exists(archivo) and os.path.getsize(archivo) > 50:
        return "ya estaba"
    for i, url in enumerate(ESPEJOS * 3):
        try:
            r = requests.post(url, data={"data": q}, headers=H, timeout=600)
            if r.status_code == 200 and r.text.lstrip().startswith("{"):
                open(archivo, "w").write(r.text)
                return f"{len(r.json()['elements'])} elementos"
            print("     ", r.status_code, url.split("/")[2])
        except Exception as ex:
            print("     ", type(ex).__name__, url.split("/")[2])
        time.sleep(20 + 10 * i)
    return "FALLO"


# 1) barrios de OpenStreetMap: lugares con nombre (puntos y poligonos), zonas residenciales con nombre y limites de barrio
for d, bb in DPTOS.items():
    W, S, E, N = bb[:4]
    b = f"({S},{W},{N},{E})"
    q = (f'[out:json][timeout:600];(nwr["place"~"^(neighbourhood|suburb|quarter|hamlet|isolated_dwelling|locality)$"]{b};'
         f'way["landuse"="residential"]["name"]{b};relation["landuse"="residential"]["name"]{b};'
         f'relation["boundary"="administrative"]["admin_level"~"^(8|9|10)$"]{b};); out geom tags;')
    print(d, "barrios OSM", bajar(q, f"{OUT}/osm_barrios_{d}.json"), flush=True)

# 2) RENABAP: barrios populares de la provincia (poligonos oficiales)
if not os.path.exists(f"{OUT}/renabap_larioja.geojson"):
    try:
        r = requests.get("https://datos.gob.ar/api/3/action/package_search", params={"q": "barrios populares RENABAP", "rows": 20},
                         headers=H, timeout=120)
        for p in r.json()["result"]["results"]:
            for res in p["resources"]:
                u = res.get("url") or ""
                if not (res.get("format", "").lower() in ("geojson", "json") or u.lower().endswith((".geojson", ".json"))):
                    continue
                g = requests.get(u, headers=H, timeout=600)
                if g.status_code == 200 and g.text.lstrip().startswith("{"):
                    feats = [f for f in g.json().get("features", [])
                             if "la rioja" in json.dumps(f.get("properties", {}), ensure_ascii=False).lower()]
                    if feats:
                        json.dump({"type": "FeatureCollection", "features": feats},
                                  open(f"{OUT}/renabap_larioja.geojson", "w"), ensure_ascii=False)
                        print("RENABAP La Rioja:", len(feats), "barrios populares de", u)
                        break
            if os.path.exists(f"{OUT}/renabap_larioja.geojson"):
                break
    except Exception as e:
        print("RENABAP fallo:", type(e).__name__, e)

import zipfile
fallos = [f for f in os.listdir(OUT) if os.path.getsize(os.path.join(OUT, f)) < 50]
print("archivos que fallaron:", len(fallos), "(si hay, volver a ejecutar la celda)")
with zipfile.ZipFile("larioja_barrios.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in os.listdir(OUT):
        z.write(os.path.join(OUT, f), f)
print("LISTO -> larioja_barrios.zip", round(os.path.getsize("larioja_barrios.zip") / 1e6, 1), "MB")
from google.colab import files
try:
    files.download("larioja_barrios.zip")
except Exception as ex:
    print("No se pudo bajar automaticamente:", ex)
print("Si no se descarga: icono de carpeta a la izquierda -> larioja_barrios.zip -> tres puntitos -> Descargar")
