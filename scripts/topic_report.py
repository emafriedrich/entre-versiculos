"""Une research/etiquetado/etiquetas-*.json, valida y escribe research/etiquetado/reporte.md."""
import json, re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "research/etiquetado"
m = json.load(open(ROOT / "app/data/map.json"))
N = m["names"]
refs = [(b, c + 1, v + 1) for b, ch in enumerate(m["chapters"]) for c, n in enumerate(ch) for v in range(n)]
peri = {p["start"]: p for p in json.load(open(ROOT / "research/pericopes.json"))}
temas = dict(re.findall(r"^\| (\d+\.\d+) \| ([^|]+?) \|", (ROOT / "research/temas.md").read_text(), re.M))
sens = {k for k, v in temas.items() if "⚠️" in v}

problems, by = [], defaultdict(list)
total = tagged = 0
for f in sorted(OUT.glob("etiquetas-*.json")):
    expected = [int(x) for x in re.findall(r"^## inicio=(\d+)", (OUT / f.name.replace("etiquetas", "entrada").replace(".json", ".md")).read_text(), re.M)]
    data = json.load(open(f))
    if [d["inicio"] for d in data] != expected:
        problems.append(f"{f.name}: los inicios no coinciden con la entrada")
    for d in data:
        total += 1
        p = peri[d["inicio"]]
        tagged += bool(d["etiquetas"])
        for t in d["etiquetas"]:
            if t["tema"] not in temas or t["rol"] not in {"consuela", "acompaña", "exhorta", "anuncia"} or t["fuerza"] not in (2, 3):
                problems.append(f"{f.name} inicio={d['inicio']}: etiqueta inválida {t['tema']}/{t['rol']}/{t['fuerza']}")
                continue
            by[t["tema"]].append((p, t))

def where(p):
    a, b = refs[p["start"]], refs[p["end"]]
    return f"{N[a[0]]} {a[1]}:{a[2]}–" + (f"{b[2]}" if a[1] == b[1] else f"{b[1]}:{b[2]}")

lines = ["# Etiquetado por tema — Salmos y grupo 1", "",
         f"{total} pasajes, {tagged} con al menos una etiqueta, {sum(len(v) for v in by.values())} etiquetas. Problemas de formato: {len(problems)}.", ""]
lines += [f"- {x}" for x in problems]
lines += ["", "## Cobertura", "", "| Tema | Fuerza 3 | Fuerza 2 | Con nota |", "| --- | --- | --- | --- |"]
for k in temas:
    items = by.get(k, [])
    f3 = sum(t["fuerza"] == 3 for _, t in items)
    warn = " ⚠️ pocos" if f3 < 5 else ""
    lines.append(f"| {k} {temas[k]} | {f3}{warn} | {len(items) - f3} | {sum(bool(t['nota']) for _, t in items)} |")
lines += ["", "## Los mejores 8 de cada tema", ""]
for k in temas:
    items = sorted(by.get(k, []), key=lambda x: (-x[1]["fuerza"], x[1]["rol"] == "exhorta", x[0]["start"]))[:8]
    lines += [f"### {k} {temas[k]}", ""]
    for p, t in items:
        nota = f" · ⚠️ {t['nota']}" if t["nota"] else ""
        lines.append(f"- **{where(p)}** ({', '.join(t['clave'])}) · {t['rol']} {t['fuerza']} · {t['motivo']}{nota}")
    lines.append("")
(OUT / "reporte.md").write_text("\n".join(lines), encoding="utf-8")
print(lines[2])
for l in lines:
    if l.startswith("| ") and "pocos" in l: print(l)
