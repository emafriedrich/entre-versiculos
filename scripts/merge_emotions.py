"""Incorpora la pasada de emociones (2026-12-13) al etiquetado principal.

Para cada lote NN: quita de etiquetas-NN.json los temas de la pasada
(1.6 Enojo, que antes incluía la amargura, y los nuevos 1.10, 1.11, 1.12) y
agrega los de emociones-NN.json. Se puede correr más de una vez.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / "research/etiquetado"
TEMAS = {"1.6", "1.10", "1.11", "1.12"}

added = {t: 0 for t in sorted(TEMAS)}
for extra_file in sorted(LABELS.glob("emociones-*.json")):
    main_file = LABELS / extra_file.name.replace("emociones", "etiquetas")
    main = json.loads(main_file.read_text())
    extra = {d["inicio"]: d["etiquetas"] for d in json.loads(extra_file.read_text())}
    if set(extra) != {d["inicio"] for d in main}:
        raise SystemExit(f"{extra_file.name}: los pasajes no coinciden con {main_file.name}")
    for d in main:
        d["etiquetas"] = [t for t in d["etiquetas"] if t["tema"] not in TEMAS]
        for t in extra[d["inicio"]]:
            if t["tema"] in TEMAS:
                d["etiquetas"].append(t)
                added[t["tema"]] += 1
    main_file.write_text(json.dumps(main, ensure_ascii=False, indent=2))
print("etiquetas por tema:", added)
