"""Lee las tablas AREALIST exportadas del REDATAM del INDEC (CPV2010B) a DataFrames por radio."""
import sys as _s, os as _o; _s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from provincia import PROV, EPSG, CRS, NOMBRE_PROV
import glob, os, re
import pandas as pd
from config import M, SAL, DATA   # municipio elegido (variable de entorno MUNICIPIO)

def leer(path):
    raw = pd.read_csv(path, header=None, dtype=str, skiprows=1)
    fila = raw.index[raw[1].astype(str).str.strip() == "Código"]
    if not len(fila):
        return None
    cab = raw.loc[fila[0]].tolist()
    d = raw.loc[fila[0] + 1:]
    d = d[d[1].astype(str).str.fullmatch(r"\d{9}")]
    cols = {j: str(c).strip() for j, c in enumerate(cab) if j >= 1 and isinstance(c, str) and c.strip()}
    d = d[list(cols)].rename(columns=cols)
    for c in d.columns[1:]:
        d[c] = pd.to_numeric(d[c].astype(str).str.replace("[\\s.\u00a0]", "", regex=True), errors="coerce")
    d["radio"] = d.pop("Código").astype(int)
    return d.set_index("radio")

def leer_todo(carpeta):
    out = {}
    for f in sorted(glob.glob(os.path.join(carpeta, "*.csv"))):
        n = os.path.basename(f)[:-4].split("__")[0]      # nombre__18070.csv: consulta bajada por departamento
        t = leer(f)
        if t is not None:
            out[n] = pd.concat([out[n], t]) if n in out else t
    return {n: t[~t.index.duplicated()] for n, t in out.items()}

if __name__ == "__main__":
    T = leer_todo(f"{DATA}/redatam2010")
    for n, t in T.items():
        print(f"{n:24s} {t.shape}  {list(t.columns)}")
