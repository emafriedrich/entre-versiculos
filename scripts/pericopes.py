#!/usr/bin/env python3
"""Divide la Biblia en pasajes usando los títulos de sección de una versión.

Uso (desde la carpeta del proyecto):

    python3 scripts/pericopes.py

Toma los títulos (\\s) del formato USFM de "Palabra de Dios para ti" (CC BY),
la única de nuestras versiones que los trae. Cada título abre un pasaje que
sigue hasta el próximo título. Reglas extra:

- Salmos: cada salmo es un pasaje (sus títulos son sobrescritos, no cortes), y
  el Salmo 119 se parte en sus 22 estrofas de 8 versículos.
- Un libro empieza siempre un pasaje nuevo.

Salida: research/pericopes.json, una lista de
    {"start": índice, "end": índice, "title": "…"}
con los índices de versículo de app/data (0 = Génesis 1:1).
"""
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_data import BOOK, ROOT, download  # noqa: E402

SOURCE_ID = "spapddpt"
SOURCE_URL = f"https://ebible.org/Scriptures/{SOURCE_ID}_usfm.zip"
OUT = ROOT / "research" / "pericopes.json"
PSALMS = 18


def verse_index() -> dict:
    """(libro, capítulo, versículo) → índice, según app/data/map.json."""
    chapters = json.loads((ROOT / "app/data/map.json").read_text(encoding="utf-8"))["chapters"]
    index, n = {}, 0
    for book, sizes in enumerate(chapters):
        for chapter, verses in enumerate(sizes, start=1):
            for verse in range(1, verses + 1):
                index[(book, chapter, verse)] = n
                n += 1
    return index


def clean_title(text: str) -> str:
    text = re.sub(r"\\f .*?\\f\*", "", text)          # notas al pie
    text = re.sub(r"\\\+?w ([^|\\]*)\|[^\\]*\\\+?w\*", r"\1", text)  # palabras con Strong
    text = re.sub(r"\\\+?[a-z]+\d?\*?", "", text)      # marcadores restantes
    return re.sub(r"\s+", " ", text).strip()


def read_headings(refresh: bool = False) -> list:
    """[(libro, capítulo, versículo, título)] en orden: dónde empieza cada sección."""
    starts = []
    with zipfile.ZipFile(download(SOURCE_URL, refresh)) as z:
        for name in sorted(z.namelist()):
            if not name.endswith(".usfm"):
                continue
            text = z.read(name).decode("utf-8-sig")
            code = re.search(r"^\\id (\w+)", text, re.M)
            if not code or code[1] not in BOOK:
                continue
            book = BOOK[code[1]]
            chapter, pending = 0, None
            for line in text.splitlines():
                if m := re.match(r"\\c (\d+)", line):
                    chapter = int(m[1])
                elif m := re.match(r"\\s\d? (.*)", line):
                    pending = clean_title(m[1])
                elif m := re.match(r"\\v (\d+)", line):
                    if pending is not None:
                        starts.append((book, chapter, int(m[1]), pending))
                        pending = None
    return starts


def build(index: dict, headings: list) -> list:
    titles = {(b, c, v): t for b, c, v, t in headings}
    refs = sorted(index, key=index.get)
    pericopes = []

    def open_at(ref, title):
        if pericopes:
            pericopes[-1]["end"] = index[ref] - 1
        pericopes.append({"start": index[ref], "end": None, "title": title})

    for ref in refs:
        book, chapter, verse = ref
        if book == PSALMS:
            if ref == (PSALMS, 119, 1) or (chapter == 119 and verse % 8 == 1):
                open_at(ref, f"Salmo 119:{verse}-{verse + 7}")
            elif verse == 1:
                open_at(ref, f"Salmo {chapter}")
            continue
        if not pericopes or ref in titles or refs[index[ref] - 1][0] != book:
            open_at(ref, titles.get(ref, ""))
    pericopes[-1]["end"] = len(refs) - 1
    return pericopes


def main() -> int:
    index = verse_index()
    pericopes = build(index, read_headings())
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(pericopes, ensure_ascii=False, indent=0), encoding="utf-8")
    psalms = [p for p in pericopes if index[(PSALMS, 1, 1)] <= p["start"] <= index[(PSALMS, 150, 6)]]
    print(f"{len(pericopes)} pasajes ({len(psalms)} en Salmos) → {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
