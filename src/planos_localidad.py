# -*- coding: utf-8 -*-
"""Planos de radios censales 2022 de cada area urbana del departamento (estilo de las plantas urbanas del IPEC de
Santa Fe): calles, radios con su numero de fraccion y radio, y una tabla anexa con los valores de cada radio.

Uso: MUNICIPIO=<departamento> python src/planos_localidad.py
Salida: atlas/<departamento>/Planos_radios_<Departamento>_2022.pdf y salidas/<departamento>/Planos_radios_2022.csv
"""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import os, sys
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.backends.backend_pdf import PdfPages
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import M
import areas
from capas_osm import fondo

k = os.environ["MUNICIPIO"]
N = M["nombre"]
CRS = CRS
S = f"salidas/provincias/{PROV}"

R = pd.read_csv("salidas/nacional/radios2022.csv")
R = R[R.dpto == M["dpto"]].merge(pd.read_csv(f"{S}/social_radios2022.csv").drop(columns=["pob", "hogares", "p65m", "h_nbi"]),
                                 on="radio", how="left")
pc = lambda a, b: 100 * R[a] / R[b].replace(0, np.nan)
T = pd.DataFrame({
    "radio": R.radio,
    "Fr-Rd": R.radio.map(lambda r: f"{(r // 100) % 100:02d}-{r % 100:02d}"),
    "Poblacion": R.pob, "Hogares": R.hogares,
    "% hogares NBI": pc("h_nbi", "hogares"),
    "% cloaca": pc("h_des_cloaca", "hogares"),
    "% agua de red": pc("h_proc_red", "hogares"),
    "% 20-29 sec. completo": pc("sec20_29", "p20_29"),
    "% desocupacion": 100 * R.desoc14m / (R.ocup14m + R.desoc14m).replace(0, np.nan),
    "% inactividad 18-64": pc("inac18_64", "p18_64"),
    "% sin obra social": pc("sin_cobertura", "pob"),
    "% asalariados informales": pc("asal_informal", "asalariados"),
})
G = gpd.read_file(f"data/provincias/{PROV}/cartografia/radios2022_prov.shp").to_crs(CRS)
G["radio"] = pd.to_numeric(G.LINK, errors="coerce")
G = G[G.radio.isin(T.radio)]
lista = areas.areas_del_departamento(M["dpto"])
os.makedirs(f"salidas/{k}", exist_ok=True)
halo = [pe.withStroke(linewidth=2.2, foreground="white")]
salida = f"atlas/{k}/Planos_radios_{N.replace(' ', '_')}_2022.pdf"
todas = []
with PdfPages(salida) as pdf:
    for _, a in lista.iterrows():
        areas.AREA = int(a.codloc)
        areas.radios_2022.cache_clear(); areas.poligono.cache_clear()
        m = areas.mascara(G, 2022)
        g = G[m]
        if g.empty:
            continue
        def a4(x0, y0, x1, y1, pad):
            x0, x1, y0, y1 = x0 - pad, x1 + pad, y0 - pad, y1 + pad
            w, h = x1 - x0, y1 - y0
            if w / h > 0.72:
                c = (y0 + y1) / 2; h = w / 0.72; y0, y1 = c - h / 2, c + h / 2
            else:
                c = (x0 + x1) / 2; w = h * 0.72; x0, x1 = c - w / 2, c + w / 2
            return x0, y0, x1, y1

        def plano(caja, titulo, sub, etiquetas=True):
            x0, y0, x1, y1 = caja
            fig = plt.figure(figsize=(8.27, 11.69))
            ax = fig.add_axes([0.04, 0.05, 0.92, 0.86])
            G.cx[x0:x1, y0:y1].plot(ax=ax, facecolor="none", edgecolor="#bbbbbb", linewidth=0.4, zorder=3)
            g.plot(ax=ax, facecolor="#fde9c9", edgecolor="none", alpha=0.55, zorder=2)
            fondo(ax, "ciudad", caja)
            g.boundary.plot(ax=ax, color="#c0392b", linewidth=1.1, zorder=10)
            for _, r in g.iterrows():
                p = r.geometry.representative_point()
                if not (x0 < p.x < x1 and y0 < p.y < y1):
                    continue
                grande = r.geometry.area > 4e5
                if not etiquetas and not grande:
                    continue
                ax.text(p.x, p.y, f"{(r.radio // 100) % 100:02d}-{r.radio % 100:02d}", fontsize=7.5 if grande else 6,
                        weight="bold", color="#7b241c", ha="center", va="center", path_effects=halo, zorder=14)
            ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect("equal"); ax.set_axis_off()
            fig.text(0.05, 0.955, titulo, fontsize=15, weight="bold")
            fig.text(0.05, 0.932, sub, fontsize=8.5, color="#444")
            fig.text(0.05, 0.025, "Fuente: cartografia censal 2022 (INDEC), calles de OpenStreetMap.", fontsize=6.5, color="#666")
            return fig, ax

        x0, y0, x1, y1 = areas.limites(G, 2022)
        pad = 0.06 * max(x1 - x0, y1 - y0) + 200
        caja = a4(x0, y0, x1, y1, pad)
        sub = (f"Municipio de {a.municipio} - Departamento {N}. Numero: fraccion-radio "
               f"(codigo completo: {M['dpto']}FFRR). Rojo: radios del area urbana.")
        chicos = g[g.geometry.area < 4e5]
        # ciudades con muchos radios: plano general (solo numeros de los radios grandes) y cuadrantes ampliados
        if len(chicos) > 90:
            bx0, by0, bx1, by1 = chicos.total_bounds
            n = int(np.ceil(np.sqrt(len(chicos) / 45)))
            nx = max(1, round(n * np.sqrt((bx1 - bx0) / (by1 - by0) / 0.72)))
            ny = max(1, int(np.ceil(len(chicos) / 45 / nx)))
            sx, sy = (bx1 - bx0) / nx, (by1 - by0) / ny
            fig, ax = plano(caja, f"{a.localidad} - plano de radios censales 2022", sub, etiquetas=False)
            cuad = []
            for j in range(ny):
                for i in range(nx):
                    c = (bx0 + i * sx, by1 - (j + 1) * sy, bx0 + (i + 1) * sx, by1 - j * sy)
                    pts = chicos.geometry.representative_point()
                    if not ((pts.x > c[0]) & (pts.x < c[2]) & (pts.y > c[1]) & (pts.y < c[3])).any():
                        continue
                    cuad.append(c)
                    ax.add_patch(plt.Rectangle((c[0], c[1]), sx, sy, fill=False, ec="#1f4e79", lw=1.2, ls="--", zorder=15))
                    ax.text(c[0] + sx / 2, c[1] + sy / 2, str(len(cuad)), fontsize=16, weight="bold", color="#1f4e79",
                            ha="center", va="center", path_effects=halo, zorder=16)
            fig.text(0.05, 0.912, "Recuadros: ver las paginas de detalle con todos los numeros de radio.", fontsize=8, color="#1f4e79")
            pdf.savefig(fig); plt.close(fig)
            for q, c in enumerate(cuad, 1):
                fig, ax = plano(a4(*c, 0.04 * max(sx, sy)), f"{a.localidad} - detalle {q} de {len(cuad)}", sub)
                pdf.savefig(fig); plt.close(fig)
        else:
            fig, ax = plano(caja, f"{a.localidad} - plano de radios censales 2022", sub)
            pdf.savefig(fig); plt.close(fig)
        # tabla anexa: hasta 45 radios por pagina
        t = T[T.radio.isin(g.radio)].sort_values("radio")
        t.insert(0, "localidad", a.localidad); todas.append(t)
        cols = [c for c in t.columns if c not in ("radio", "localidad")]
        for i in range(0, len(t), 45):
            parte = t.iloc[i:i + 45]
            fig = plt.figure(figsize=(8.27, 11.69))
            fig.text(0.05, 0.955, f"{a.localidad} - valores por radio censal 2022"
                     + (" (cont.)" if i else ""), fontsize=13, weight="bold")
            celdas = [[("{:,.0f}".format(v).replace(",", ".") if c in ("Poblacion", "Hogares") else
                        ("-" if pd.isna(v) else f"{v:.1f}".replace(".", ","))) if c != "Fr-Rd" else v
                       for c, v in zip(cols, fila)] for fila in parte[cols].itertuples(index=False)]
            tot = R[R.radio.isin(g.radio)].sum(numeric_only=True)
            if i + 45 >= len(t):
                fila = ["Total", f"{tot.pob:,.0f}".replace(",", "."), f"{tot.hogares:,.0f}".replace(",", ".")]
                for num, den in [("h_nbi", "hogares"), ("h_des_cloaca", "hogares"), ("h_proc_red", "hogares"),
                                 ("sec20_29", "p20_29"), ("desoc14m", None), ("inac18_64", "p18_64"),
                                 ("sin_cobertura", "pob"), ("asal_informal", "asalariados")]:
                    v = 100 * tot[num] / (tot[den] if den else tot.ocup14m + tot.desoc14m)
                    fila.append(f"{v:.1f}".replace(".", ","))
                celdas.append(fila)
            ax = fig.add_axes([0.04, 0.04, 0.92, 0.89]); ax.set_axis_off()
            cab = [c.replace("% ", "%\n").replace(" sec.", "\nsec.").replace(" obra", "\nobra").replace(" informales", "\ninformales")
                   .replace("inactividad ", "inactiv.\n") for c in cols]
            tb = ax.table(cellText=celdas, colLabels=cab, loc="upper center", cellLoc="center")
            tb.auto_set_font_size(False); tb.set_fontsize(6.8); tb.scale(1, 1.18)
            for (r_, c_), cel in tb.get_celld().items():
                cel.set_linewidth(0.3)
                if r_ == 0:
                    cel.set_height(cel.get_height() * 2.2); cel.set_facecolor("#e8eef5"); cel.set_text_props(weight="bold")
                elif celdas[r_ - 1][0] == "Total":
                    cel.set_text_props(weight="bold"); cel.set_facecolor("#f3f3f3")
            pdf.savefig(fig); plt.close(fig)
if todas:
    pd.concat(todas).round(2).to_csv(f"salidas/{k}/Planos_radios_2022.csv", index=False)
print(N, "->", salida, "| areas:", len(todas))
