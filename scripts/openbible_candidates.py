"""Propone versículos de OpenBible (CC BY) para los temas con pocos pasajes propios.

No son etiquetas: son candidatos sin revisar, que pasan por la página de revisión.
Escribe research/etiquetado/openbible-candidatos.json.
"""
import csv, json, re, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_data import OSIS, ROOT  # noqa: E402

MIN_FUERTES = 5    # un tema con menos pasajes de fuerza 3 recibe candidatos
MIN_SCORE = 2      # votos mínimos en OpenBible
MAX_POR_TEMA = 12
# Temas de OpenBible que no sirven para quien busca ayuda (hablan al que causa el daño).
EXCLUIR = {"4.8": {"abuse"}}

OUT = ROOT / "research/etiquetado"
m = json.load(open(ROOT / "app/data/map.json"))
starts, acc = [], 0
for ch in m["chapters"]:
    starts.append([])
    for n in ch:
        starts[-1].append(acc)
        acc += n

def index(ref: str) -> int:
    book, c, v = ref.split(".")
    return starts[OSIS.index(book)][int(c) - 1] + int(v) - 1

temas_md = (ROOT / "research/temas.md").read_text()
mapping = {}
for num, cell in re.findall(r"^\| (\d+\.\d+) \|[^|]+\|[^|]+\| ([^|]+) \|", temas_md, re.M):
    mapping[num] = {t.strip() for t in re.findall(r"([a-z' ]+?) \(\d+\)", cell)} - EXCLUIR.get(num, set())

fuertes, cubiertos = defaultdict(int), defaultdict(set)
peri = {p["start"]: p for p in json.load(open(ROOT / "research/pericopes.json"))}
for f in OUT.glob("etiquetas-*.json"):
    for d in json.load(open(f)):
        p = peri[d["inicio"]]
        for t in d["etiquetas"]:
            fuertes[t["tema"]] += t["fuerza"] == 3
            cubiertos[t["tema"]].update(range(p["start"], p["end"] + 1))

rows = list(csv.reader(open(ROOT / ".cache/topic-scores.txt"), delimiter="\t"))[1:]
out = []
for num, topics in mapping.items():
    if fuertes[num] >= MIN_FUERTES:
        continue
    best = {}
    for topic, ref, score in rows:
        if topic not in topics or int(score) < MIN_SCORE:
            continue
        a, _, b = ref.partition("-")
        start, end = index(a), index(b or a)
        if end - start > 15 or set(range(start, end + 1)) <= cubiertos[num]:
            continue  # pasajes enteros muy largos, o ya etiquetados por nosotros
        if (start, end) not in best or best[(start, end)]["votos"] < int(score):
            best[(start, end)] = {"tema": num, "desde": start, "hasta": end, "osis": ref, "openbible": topic, "votos": int(score)}
    out += sorted(best.values(), key=lambda x: -x["votos"])[:MAX_POR_TEMA]

(OUT / "openbible-candidatos.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
per = defaultdict(int)
for x in out: per[x["tema"]] += 1
print(f"{len(out)} candidatos en {len(per)} temas:", dict(per))
