"""Genera review/items.json: los pasajes etiquetados y los candidatos de OpenBible
que revisa la página compartida (review/). Correr después de cambiar el etiquetado.

    python3 scripts/review_items.py
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_data import ROOT  # noqa: E402

TEXT_ID = "spabes"  # la versión que leyeron los agentes
LABELS = ROOT / "research/etiquetado"


def build_items() -> dict:
    m = json.load(open(ROOT / "app/data/map.json"))
    names = m["names"]
    text = json.load(open(ROOT / f"app/data/bibles/{TEXT_ID}.json"))
    refs = [(b, c + 1, v + 1) for b, ch in enumerate(m["chapters"]) for c, n in enumerate(ch) for v in range(n)]
    starts = {}
    for i, (b, c, v) in enumerate(refs):
        starts.setdefault((b, c), i)
    peri = {p["start"]: p for p in json.load(open(ROOT / "research/pericopes.json"))}
    temas_md = (ROOT / "research/temas.md").read_text()
    temas = [{"id": k, "nombre": n.strip(), "grupo": k.split(".")[0]}
             for k, n in re.findall(r"^\| (\d+\.\d+) \| ([^|]+?) \|", temas_md, re.M)]

    def label(a: int, b: int) -> str:
        x, y = refs[a], refs[b]
        head = f"{names[x[0]]} {x[1]}:{x[2]}"
        if a == b:
            return head
        return head + "–" + (f"{y[2]}" if x[1] == y[1] else f"{y[1]}:{y[2]}")

    def verses(a: int, b: int) -> list:
        return [[f"{refs[i][1]}:{refs[i][2]}", text[i] or ""] for i in range(a, b + 1)]

    items = []
    for f in sorted(LABELS.glob("etiquetas-*.json")):
        for d in json.load(open(f)):
            p = peri[d["inicio"]]
            for t in d["etiquetas"]:
                items.append({
                    "id": f"{d['inicio']}:{t['tema']}", "fuente": "propia", "tema": t["tema"],
                    "ref": label(p["start"], p["end"]), "titulo": p["title"], "desde": p["start"],
                    "rol": t["rol"], "fuerza": t["fuerza"], "clave": t["clave"],
                    "motivo": t["motivo"], "nota": t["nota"], "versos": verses(p["start"], p["end"]),
                })
    cand = LABELS / "openbible-candidatos.json"
    for c in json.load(open(cand)) if cand.exists() else []:
        items.append({
            "id": f"ob:{c['desde']}-{c['hasta']}:{c['tema']}", "fuente": "openbible", "tema": c["tema"],
            "ref": label(c["desde"], c["hasta"]), "titulo": f"OpenBible: «{c['openbible']}» · {c['votos']} votos",
            "desde": c["desde"], "rol": "", "fuerza": 0, "clave": [], "motivo": "", "nota": "",
            "versos": verses(c["desde"], c["hasta"]),
        })
    order = {t["id"]: i for i, t in enumerate(temas)}
    items.sort(key=lambda x: (order.get(x["tema"], 999), x["fuente"] != "propia", -x["fuerza"], x["desde"]))
    return {"temas": temas, "items": items}



if __name__ == "__main__":
    data = build_items()
    path = ROOT / "review/items.json"
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print(f"{len(data['items'])} pasajes en {len(data['temas'])} temas → {path.relative_to(ROOT)} ({path.stat().st_size // 1024} KB)")
