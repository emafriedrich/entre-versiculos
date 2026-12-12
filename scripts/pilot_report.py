#!/usr/bin/env python3
"""Reporte de la prueba de etiquetado de Salmos por estado de ánimo.

Uso: python3 scripts/pilot_report.py

Lee research/salmos-piloto/etiquetas-*.json, valida que cumplan la rúbrica,
cruza cada estado con los temas de OpenBible.info y escribe
research/salmos-piloto/reporte.md para revisión humana.
"""
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_data import OSIS, ROOT, download  # noqa: E402

PILOT = ROOT / "research" / "salmos-piloto"
TOPICS_URL = "https://a.openbible.info/data/topic-scores.zip"
PSALMS = 18
STATES = {
    "ansiedad": ["anxiety", "worry", "stress", "being anxious"],
    "tristeza": ["sadness", "depression", "grief", "sorrow", "mourning"],
    "miedo": ["fear", "being afraid"],
    "soledad": ["loneliness", "being alone", "abandonment"],
    "culpa": ["guilt", "shame", "confession", "forgiveness of sins", "repentance"],
}
ROLES = {"consuela", "acompaña", "exhorta"}


def load():
    data = json.loads((ROOT / "app/data/map.json").read_text(encoding="utf-8"))
    refs = [(b, c + 1, v + 1) for b, ch in enumerate(data["chapters"]) for c, n in enumerate(ch) for v in range(n)]
    text = json.loads((ROOT / "app/data/bibles/spabes.json").read_text(encoding="utf-8"))
    pericopes = {p["start"]: p for p in json.loads((ROOT / "research/pericopes.json").read_text(encoding="utf-8"))}
    return refs, text, pericopes


def openbible(refs) -> dict:
    """estado → {índice de versículo: mejor puntaje} para los Salmos."""
    index = {f"{OSIS[b]}.{c}.{v}": i for i, (b, c, v) in enumerate(refs)}
    with zipfile.ZipFile(download(TOPICS_URL, False)) as z:
        rows = z.read("topic-scores.txt").decode().splitlines()[1:]
    topic_state = {t: s for s, topics in STATES.items() for t in topics}
    found = {s: {} for s in STATES}
    for row in rows:
        topic, osis, score = row.split("\t")[:3]
        state = topic_state.get(topic)
        if not state:
            continue
        first, _, last = osis.partition("-")
        if first not in index:
            continue
        start = index[first]
        for i in range(start, max(start, index.get(last, start)) + 1):
            if refs[i][0] == PSALMS:
                found[state][i] = max(found[state].get(i, 0), int(score))
    return found


def main() -> int:
    refs, text, pericopes = load()
    labeled, problems = {}, []
    for file in sorted(PILOT.glob("etiquetas-*.json")):
        for item in json.loads(file.read_text(encoding="utf-8")):
            p = pericopes.get(item["inicio"])
            if not p:
                problems.append(f"{file.name}: inicio {item['inicio']} no es un pasaje")
                continue
            inside = {f"{refs[i][1]}:{refs[i][2]}": i for i in range(p["start"], p["end"] + 1)}
            for tag in item["etiquetas"]:
                where = f"{file.name} {item['pasaje']} {tag.get('estado')}"
                if tag.get("estado") not in STATES or tag.get("rol") not in ROLES or tag.get("fuerza") not in (2, 3):
                    problems.append(f"{where}: estado, rol o fuerza fuera de la rúbrica")
                bad = [k for k in tag.get("clave", []) if k not in inside]
                if bad or not 1 <= len(tag.get("clave", [])) <= 3:
                    problems.append(f"{where}: versículos clave fuera del pasaje o mal contados {bad}")
                tag["clave_idx"] = [inside[k] for k in tag.get("clave", []) if k in inside]
            labeled[item["inicio"]] = item
    psalm_pericopes = [s for s, p in pericopes.items() if refs[s][0] == PSALMS]
    missing = [pericopes[s]["title"] for s in psalm_pericopes if s not in labeled]

    ob = openbible(refs)
    out = ["# Prueba: Salmos por estado de ánimo", ""]
    out.append(f"Pasajes de Salmos: {len(psalm_pericopes)}; etiquetados: {len(labeled)}. Texto: La Biblia en Español Sencillo (dominio público).")
    if missing:
        out.append(f"\n**Faltan {len(missing)} pasajes:** {', '.join(missing[:10])}")
    if problems:
        out.append(f"\n**Problemas de formato ({len(problems)}):**\n" + "\n".join(f"- {x}" for x in problems[:20]))
    out += ["", "| Estado | Pasajes (fuerza 3) | Pasajes (fuerza 2) | Versículos de OpenBible en Salmos | De esos, dentro de un pasaje etiquetado |", "| --- | --- | --- | --- | --- |"]
    sections = []
    for state in STATES:
        rows = []
        for item in labeled.values():
            for tag in item["etiquetas"]:
                if tag["estado"] != state:
                    continue
                p = pericopes[item["inicio"]]
                hits = [i for i in ob[state] if p["start"] <= i <= p["end"]]
                rows.append((tag["fuerza"], max((ob[state][i] for i in hits), default=0), p, tag, hits))
        rows.sort(key=lambda r: (-r[0], -r[1], r[2]["start"]))
        covered = {i for _, _, p, _, _ in rows for i in ob[state] if p["start"] <= i <= p["end"]}
        out.append(f"| {state} | {sum(r[0] == 3 for r in rows)} | {sum(r[0] == 2 for r in rows)} | {len(ob[state])} | {len(covered)} |")

        sec = [f"## {state.capitalize()}", ""]
        for n, (force, _, p, tag, hits) in enumerate(rows, 1):
            a, b = refs[p["start"]], refs[p["end"]]
            mark = " · ✓ OpenBible" if hits else ""
            sec.append(f"{n}. **Salmo {a[1]}:{a[2]}–{b[2] if a[1] == b[1] else f'{b[1]}:{b[2]}'}** · fuerza {force} · {tag['rol']}{mark}  ")
            sec.append(f"   {tag['motivo']}  ")
            for i in tag["clave_idx"]:
                sec.append(f"   > **{refs[i][1]}:{refs[i][2]}** {text[i]}  ")
            if tag.get("nota"):
                sec.append(f"   ⚠️ {tag['nota']}  ")
            sec.append("")
        lost = sorted(i for i in ob[state] if i not in covered)
        if lost:
            sec.append("**OpenBible los asocia a este estado y no quedaron etiquetados:**")
            for i in lost:
                sec.append(f"- {refs[i][1]}:{refs[i][2]} {text[i]}")
            sec.append("")
        sections.append("\n".join(sec))
    out += ["", *sections]
    (PILOT / "reporte.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"{len(labeled)} pasajes etiquetados, {len(problems)} problemas, {len(missing)} faltantes → {(PILOT / 'reporte.md').relative_to(ROOT)}")
    return 1 if problems or missing else 0


if __name__ == "__main__":
    sys.exit(main())
