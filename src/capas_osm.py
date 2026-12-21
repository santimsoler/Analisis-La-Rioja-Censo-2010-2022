"""Convierte las descargas de OpenStreetMap (Overpass, out geom) a capas GeoPandas en POSGAR 2007 faja 5."""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import json, os
import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString, Polygon, Point, MultiPolygon
from shapely.ops import unary_union, polygonize
from config import M, SAL, DATA   # municipio elegido (variable de entorno MUNICIPIO)

DIR = os.environ.get("OSM", f"{DATA}/osm")


def _carga(nombre):
    p = os.path.join(DIR, nombre + ".json")
    return json.load(open(p))["elements"] if os.path.exists(p) else []


def _linea(el):
    g = el.get("geometry")
    return LineString([(c["lon"], c["lat"]) for c in g]) if g and len(g) >= 2 else None


def capas():
    out = {}
    # calles de la ciudad
    filas = [(el.get("tags", {}).get("highway", ""), el.get("tags", {}).get("name", ""), _linea(el)) for el in _carga("osm_calles_ciudad")]
    out["calles"] = gpd.GeoDataFrame(filas, columns=["tipo", "nombre", "geometry"], crs=4326).dropna(subset=["geometry"])
    filas = [(el.get("tags", {}).get("highway", ""), el.get("tags", {}).get("ref", ""), _linea(el)) for el in _carga("osm_rutas_dpto")]
    out["rutas"] = gpd.GeoDataFrame(filas, columns=["tipo", "ref", "geometry"], crs=4326).dropna(subset=["geometry"])
    # agua: rios (lineas) y espejos de agua (poligonos)
    lineas, polis = [], []
    for el in _carga("osm_agua_dpto"):
        t = el.get("tags", {})
        if el["type"] == "way":
            ln = _linea(el)
            if ln is None:
                continue
            if t.get("waterway") and not t.get("natural"):
                lineas.append((t.get("waterway"), t.get("name", ""), ln))
            elif ln.is_closed and len(ln.coords) >= 4:
                polis.append((t.get("name", ""), Polygon(ln.coords)))
        elif el["type"] == "relation":
            anillos = [LineString([(c["lon"], c["lat"]) for c in m["geometry"]]) for m in el.get("members", [])
                       if m.get("role") == "outer" and m.get("geometry") and len(m["geometry"]) >= 2]
            for pg in polygonize(unary_union(anillos)) if anillos else []:
                polis.append((t.get("name", ""), pg))
    out["rios"] = gpd.GeoDataFrame(lineas, columns=["tipo", "nombre", "geometry"], crs=4326)
    out["agua"] = gpd.GeoDataFrame(polis, columns=["nombre", "geometry"], crs=4326)
    filas = [(el.get("tags", {}).get("place", ""), el.get("tags", {}).get("name", ""), Point(el["lon"], el["lat"]))
             for el in _carga("osm_lugares_dpto") if "lon" in el]
    out["lugares"] = gpd.GeoDataFrame(filas, columns=["tipo", "nombre", "geometry"], crs=4326)
    filas = []
    for el in _carga("osm_referencias_ciudad"):
        t = el.get("tags", {})
        tipo = t.get("amenity") or t.get("leisure") or t.get("landuse")
        if el["type"] == "node":
            g = Point(el["lon"], el["lat"])
        else:
            ln = _linea(el)
            if ln is None:
                continue
            g = Polygon(ln.coords) if ln.is_closed and len(ln.coords) >= 4 else ln
        filas.append((tipo, t.get("name", ""), g))
    out["referencias"] = gpd.GeoDataFrame(filas, columns=["tipo", "nombre", "geometry"], crs=4326)
    res = {k: v.to_crs(EPSG) for k, v in out.items() if len(v)}
    for k in ("agua", "rios", "rutas", "calles"):   # simplificar geometrias (10 m) para que los PDF pesen menos
        if k in res:
            res[k]["geometry"] = res[k].geometry.simplify(10)
    return res


if __name__ == "__main__":
    for k, v in capas().items():
        print(k, len(v), v.geom_type.value_counts().to_dict(), "| ej.:", [n for n in v.iloc[:, 1].tolist() if n][:5])


# ---------------------------------------------------------------- dibujo del fondo (como en el estudio de Wisconsin)
_CACHE = {}


def _capas_recortadas(caja):
    from shapely.geometry import box
    clave = tuple(round(x) for x in caja)
    if clave not in _CACHE:
        b = box(*caja).buffer(2000)
        C = capas()
        _CACHE[clave] = {k: gpd.clip(v, b) for k, v in C.items()}
    return _CACHE[clave]


def escala_y_norte(ax, km):
    """Barra de escala y flecha de norte (coordenadas en metros)."""
    x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
    L = km * 1000
    bx, by = x0 + 0.05 * (x1 - x0), y0 + 0.04 * (y1 - y0)
    ax.plot([bx, bx + L], [by, by], color="black", lw=2.5, zorder=20, solid_capstyle="butt")
    ax.plot([bx, bx + L / 2], [by, by], color="white", lw=1.2, zorder=21, solid_capstyle="butt")
    ax.text(bx + L / 2, by + 0.012 * (y1 - y0), f"{km:g} km".replace(".", ","), ha="center", fontsize=8, zorder=21)
    nx, ny = x1 - 0.06 * (x1 - x0), y1 - 0.10 * (y1 - y0)
    ax.annotate("N", xy=(nx, ny + 0.05 * (y1 - y0)), xytext=(nx, ny), ha="center", fontsize=11, fontweight="bold",
                arrowprops=dict(arrowstyle="-|>", color="black", lw=1.5), zorder=21)


def fondo(ax, escala, caja, limite=None):
    """Agrega agua, calles o rutas y nombres sobre un mapa ya coloreado. escala: 'ciudad' o 'departamento'."""
    import matplotlib.patheffects as pe
    C = _capas_recortadas(caja)
    halo = [pe.withStroke(linewidth=2, foreground="white")]
    x0, y0, x1, y1 = caja
    dentro = lambda g: x0 < g.x < x1 and y0 < g.y < y1 and (limite is None or limite.contains(g))
    if "agua" in C:
        agua = C["agua"] if escala == "ciudad" else C["agua"][C["agua"].area > 3e6]   # en el departamento, solo espejos grandes
        agua.plot(ax=ax, color="#7fb2d9", edgecolor="#3f7fb5", linewidth=0.3, zorder=5)
    if "rios" in C:
        rios = C["rios"]
        rios[rios.tipo == "river"].plot(ax=ax, color="#2f6fa8", linewidth=1.4 if escala == "ciudad" else 0.9, zorder=6)
        if escala == "ciudad":
            rios[rios.tipo != "river"].plot(ax=ax, color="#3f7fb5", linewidth=0.4, zorder=6)
    if escala == "ciudad":
        ancho = max(x1 - x0, y1 - y0)
        # cuantas etiquetas entran segun el tamano de lo que se ve: en una ciudad grande, solo las principales
        grande = ancho > 10000
        max_calles = 25 if ancho < 4000 else (14 if ancho < 10000 else 6)
        max_ref = 8 if ancho < 4000 else (5 if ancho < 10000 else 2)
        sep = 0.09 * ancho                      # distancia minima entre etiquetas
        puestas = []
        libre = lambda p: all((p.x - a) ** 2 + (p.y - b) ** 2 > sep ** 2 for a, b in puestas)
        if "calles" in C:
            k = C["calles"]
            princ = k.tipo.isin(["primary", "secondary", "tertiary", "trunk", "primary_link", "secondary_link"])
            fuertes = k.tipo.isin(["primary", "trunk"] + ([] if grande else ["secondary", "tertiary", "primary_link", "secondary_link"]))
            menor = k.tipo.isin(["residential", "unclassified", "living_street", "service", "track"])
            k[menor].plot(ax=ax, color="#1a1a1a", linewidth=0.12 if grande else 0.22, alpha=0.5 if grande else 0.75, zorder=7)
            k[princ & ~fuertes].plot(ax=ax, color="#1a1a1a", linewidth=0.35, alpha=0.8, zorder=8)
            k[fuertes].plot(ax=ax, color="#1a1a1a", linewidth=0.8 if grande else 0.9, zorder=8)
        if "referencias" in C:
            r = C["referencias"]
            nom = r.nombre.fillna("")
            muni = r[(r.tipo == "townhall") & nom.str.contains("Municipalidad", case=False)]
            hosp = r[(r.tipo == "hospital") & nom.str.contains("Hospital", case=False)].assign(a=lambda d: d.area).sort_values("a", ascending=False)
            otros = r[((r.tipo == "industrial") & (r.area > 50000)) |
                      ((r.tipo.isin(["park", "stadium"])) & (r.area > (150000 if grande else 40000)) & (nom != ""))].assign(a=lambda d: d.area).sort_values("a", ascending=False)
            claves = pd.concat([muni, hosp, otros]).drop_duplicates("nombre")
            n_ref = 0
            for _, f in claves.iterrows():
                if n_ref >= max_ref:
                    break
                p = f.geometry.representative_point() if f.geometry.geom_type != "Point" else f.geometry
                if not dentro(p) or not libre(p):
                    continue
                txt = f.nombre or {"industrial": "Parque Industrial", "hospital": "Hospital", "townhall": "Municipalidad",
                                   "park": "Parque", "stadium": "Estadio"}.get(f.tipo, "")
                ax.plot(p.x, p.y, marker="s", ms=3, color="#b2182b", zorder=13)
                ax.text(p.x, p.y + 60, txt, fontsize=5.5, ha="center", color="#67000d", path_effects=halo, zorder=13)
                puestas.append((p.x, p.y)); n_ref += 1
        if "calles" in C:
            # nombres: solo de las vias mas largas (el tramo mas largo de cada una), sin amontonarlas
            nom = k[(fuertes if grande else princ) & (k.nombre != "")].copy()
            nom["largo"] = nom.length
            largo_total = nom.groupby("nombre").largo.sum().sort_values(ascending=False)
            for n in largo_total.index:
                if len(puestas) >= max_calles:
                    break
                g = nom[nom.nombre == n].sort_values("largo", ascending=False)
                ln = g.iloc[0].geometry
                if ln.length < (600 if grande else 250):
                    continue
                p = ln.interpolate(0.5, normalized=True)
                if not dentro(p) or not libre(p):
                    continue
                a, b = ln.interpolate(0.45, normalized=True), ln.interpolate(0.55, normalized=True)
                ang = __import__("math").degrees(__import__("math").atan2(b.y - a.y, b.x - a.x))
                ang = ang - 180 if ang > 90 else (ang + 180 if ang < -90 else ang)
                ax.text(p.x, p.y, n.replace("Avenida ", "Av. "), fontsize=5.5, rotation=ang, ha="center", va="center",
                        rotation_mode="anchor", path_effects=halo, zorder=12)
                puestas.append((p.x, p.y))
        escala_y_norte(ax, 1)
    else:
        if "rutas" in C:
            r = C["rutas"]
            r[r.tipo.isin(["trunk", "primary"])].plot(ax=ax, color="#4d4d4d", linewidth=1.3, zorder=8)
            r[r.tipo.isin(["secondary", "tertiary"])].plot(ax=ax, color="#6e6e6e", linewidth=0.5, zorder=7)
            vistas = set()
            for _, f in r[r.ref != ""].assign(largo=r.length).sort_values("largo", ascending=False).iterrows():
                ref = f.ref.split(";")[0]
                if ref in vistas or f.largo < 3000:
                    continue
                p = f.geometry.interpolate(0.5, normalized=True)
                if not dentro(p):
                    continue
                vistas.add(ref)
                ax.text(p.x, p.y, ref.replace("RN", "RN ").replace("RP", "RP "), fontsize=6, ha="center", va="center",
                        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="#4d4d4d", lw=0.5), zorder=12)
        if "lugares" in C:
            L = C["lugares"]
            for _, f in L[L.tipo.isin(["city", "town", "village"])].iterrows():
                if not dentro(f.geometry) or not f.nombre:
                    continue
                grande = f.tipo in ("city", "town")
                ax.plot(f.geometry.x, f.geometry.y, marker="*" if grande else "o", ms=7 if grande else 2.5,
                        color="black", zorder=13)
                ax.text(f.geometry.x + 900, f.geometry.y + 600, f.nombre, fontsize=8 if grande else 6,
                        fontweight="bold" if grande else "normal", path_effects=halo, zorder=13)
        escala_y_norte(ax, 10)
