#!/usr/bin/env python3
"""Ronda 2: arma pasajes a partir de etiquetas por versículo y los compara con la ronda 1.

Uso: python3 scripts/segment_verses.py

Regla de corte (propuesta del autor del proyecto, ajustada en la prueba):
cada versículo tiene un movimiento: "lamento" si lo que domina es acompañar
(rol acompaña), "esperanza" si consuela o exhorta, o ninguno si no tiene
estado. Se corta cuando el movimiento cambia y el cambio se sostiene: un
hueco sin estado de menos de VENTANA versículos dentro del mismo movimiento
no corta, y un desvío de menos de VENTANA versículos entre dos tramos del
mismo movimiento se absorbe. Cada tramo lleva los estados que aparecen en
él. (La primera versión cortaba por estado y partía los lamentos en tramos
de 3 versículos, porque pasan de tristeza a miedo a soledad sin cambiar de
sentido.)

Lee research/salmos-ronda2/versiculos-*.json y escribe
research/salmos-ronda2/comparacion.md.
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROUND1 = ROOT / "research" / "salmos-piloto"
ROUND2 = ROOT / "research" / "salmos-ronda2"
VENTANA = 3
PSALMS = 18


def load_text():
    data = json.loads((ROOT / "app/data/map.json").read_text(encoding="utf-8"))
    refs = [(b, c + 1, v + 1) for b, ch in enumerate(data["chapters"]) for c, n in enumerate(ch) for v in range(n)]
    text = json.loads((ROOT / "app/data/bibles/spabes.json").read_text(encoding="utf-8"))
    return {f"{c}:{v}": text[i] for i, (b, c, v) in enumerate(refs) if b == PSALMS}, refs


def movement(tags: dict):
    if not tags:
        return None
    role, _ = max(tags.values(), key=lambda t: (t[1], t[0] == "acompaña"))
    return "lamento" if role == "acompaña" else "esperanza"


def runs(values: list) -> list:
    """[(desde, hasta_exclusivo, valor)] de valores iguales consecutivos."""
    out, i = [], 0
    while i < len(values):
        j = i
        while j < len(values) and values[j] == values[i]:
            j += 1
        out.append((i, j, values[i]))
        i = j
    return out


def segments(verses: list) -> list:
    """verses: [(número, {estado: (rol, fuerza)}, nota)] de un salmo, en orden."""
    moves = [movement(tags) for _, tags, _ in verses]
    # Huecos cortos sin estado dentro de un mismo movimiento no cortan.
    for k, (i, j, value) in enumerate(r := runs(moves)):
        if value is None and 0 < k < len(r) - 1 and j - i < VENTANA and r[k - 1][2] == r[k + 1][2]:
            moves[i:j] = [r[k - 1][2]] * (j - i)
    # Un desvío corto entre dos tramos del mismo movimiento se absorbe.
    for k, (i, j, value) in enumerate(r := runs(moves)):
        if value and 0 < k < len(r) - 1 and j - i < VENTANA and r[k - 1][2] == r[k + 1][2] and r[k - 1][2]:
            moves[i:j] = [r[k - 1][2]] * (j - i)
    found = []
    for i, j, value in runs(moves):
        if not value:
            continue
        part = range(i, j)
        states = Counter(s for k in part for s in verses[k][1])
        strongest = sorted((k for k in part if verses[k][1]), key=lambda k: -max(f for _, f in verses[k][1].values()))[:3]
        found.append({
            "movimiento": value,
            "desde": verses[i][0],
            "hasta": verses[j - 1][0],
            "estados": [f"{s} ({n})" for s, n in states.most_common()],
            "fuerza": max((f for k in part for _, f in verses[k][1].values()), default=0),
            "clave": sorted(verses[k][0] for k in strongest),
            "notas": [verses[k][2] for k in part if verses[k][2]],
        })
    return found


def main() -> int:
    text, refs = load_text()
    by_psalm = {}
    for file in sorted(ROUND2.glob("versiculos-*.json")):
        for item in json.loads(file.read_text(encoding="utf-8")):
            chapter, verse = map(int, item["ref"].split(":"))
            tags = {t["estado"]: (t["rol"], t["fuerza"]) for t in item["tags"]}
            by_psalm.setdefault(chapter, []).append((verse, tags, item.get("nota", "")))

    round1 = {}
    for file in sorted(ROUND1.glob("etiquetas-*.json")):
        for item in json.loads(file.read_text(encoding="utf-8")):
            chapter = refs[item["inicio"]][1]
            round1.setdefault(chapter, []).extend(item["etiquetas"])

    out = [
        "# Ronda 2: cortes versículo por versículo",
        "",
        f"Regla: se corta cuando el movimiento (lamento / esperanza / sin estado) cambia y el cambio dura {VENTANA} versículos o más.",
        "Texto: La Biblia en Español Sencillo (dominio público).",
        "",
    ]
    summary = Counter()
    for chapter in sorted(by_psalm):
        verses = sorted(by_psalm[chapter])
        segs = segments(verses)
        total = len(verses)
        out += [f"## Salmo {chapter} ({total} versículos)", "", "**Ronda 1 (salmo entero):**"]
        for tag in round1.get(chapter, []) or [{}]:
            out.append(f"- {tag['estado']} · {tag['rol']} · fuerza {tag['fuerza']} · clave {', '.join(tag['clave'])}" if tag else "- sin etiquetas")
        out += ["", "**Ronda 2 (tramos):**"]
        for s in segs:
            span = s["hasta"] - s["desde"] + 1
            summary["tramos"] += 1
            summary["versículos en tramos"] += span
            short = " · tramo corto" if span < VENTANA else ""
            out.append(f"- **{chapter}:{s['desde']}–{s['hasta']}** · {s['movimiento']} · {', '.join(s['estados'])}{short}")
            for v in s["clave"]:
                out.append(f"  > **{chapter}:{v}** {text[f'{chapter}:{v}']}")
            for note in s["notas"]:
                out.append(f"  ⚠️ {note}")
        if not segs:
            out.append("- sin tramos")
        out.append("")
        summary["versículos"] += total
    out.insert(4, f"Resumen: {summary['tramos']} tramos en {len(by_psalm)} salmos; los tramos cubren en promedio {summary['versículos en tramos'] / max(summary['tramos'], 1):.1f} versículos.\n")
    (ROUND2 / "comparacion.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"{len(by_psalm)} salmos, {summary['tramos']} tramos → {(ROUND2 / 'comparacion.md').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
