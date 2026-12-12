"""Página local para revisar el etiquetado por tema: Sí / No / Revisar + aclaración.

    python3 scripts/review_server.py      → http://127.0.0.1:8766/

Lee las etiquetas (research/etiquetado/etiquetas-*.json) y los candidatos de
OpenBible (openbible-candidatos.json), y guarda cada decisión en
research/revision/decisiones.json, que es el insumo para corregir el etiquetado.
Solo escucha en 127.0.0.1.
"""
import json
import re
import sys
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_data import ROOT  # noqa: E402

PORT = 8766
TEXT_ID = "spabes"  # la versión que leyeron los agentes
LABELS = ROOT / "research/etiquetado"
REVIEW = ROOT / "research/revision"
DECISIONS = REVIEW / "decisiones.json"
VALID = {"si", "no", "revisar", ""}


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


def load_decisions() -> dict:
    return json.loads(DECISIONS.read_text()) if DECISIONS.exists() else {}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(REVIEW), **kwargs)

    def log_message(self, *args):
        pass

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/items":
            return self.send_json(build_items())
        if self.path == "/api/decisiones":
            return self.send_json(load_decisions())
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/decision":
            return self.send_json({"error": "ruta desconocida"}, 404)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            item, decision, note = str(body["id"]), str(body.get("decision", "")), str(body.get("comentario", ""))
            if decision not in VALID or len(item) > 80 or len(note) > 4000:
                raise ValueError
        except (ValueError, KeyError, json.JSONDecodeError):
            return self.send_json({"error": "datos inválidos"}, 400)
        data = load_decisions()
        if not decision and not note.strip():
            data.pop(item, None)
        else:
            data[item] = {"decision": decision, "comentario": note.strip(),
                          "fecha": datetime.now().isoformat(timespec="seconds")}
        tmp = DECISIONS.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True))
        tmp.replace(DECISIONS)
        return self.send_json({"ok": True, "total": len(data)})


if __name__ == "__main__":
    REVIEW.mkdir(exist_ok=True)
    print(f"Revisión en http://127.0.0.1:{PORT}/ (Ctrl+C para cortar)")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
