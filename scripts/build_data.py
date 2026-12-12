#!/usr/bin/env python3
"""Genera los datos de `app/data/` a partir de las fuentes públicas.

Uso (desde la carpeta del proyecto):

    python3 scripts/build_data.py            # descarga lo que falte y regenera todo
    python3 scripts/build_data.py --refresh  # vuelve a descargar las fuentes

Las descargas se guardan en `.cache/` y se reutilizan. Solo usa la
biblioteca estándar de Python 3.9+.

Salida:
    app/data/map.json          libros, capítulos, arcos de la vista general
    app/data/links.json        referencias cruzadas [origen, desde, hasta, votos]
    app/data/bibles.json       catálogo de versiones con sus créditos
    app/data/bibles/<id>.json  texto de cada versión: lista de 31.102 versículos

Todos los archivos usan el mismo índice de versículo (0 = Génesis 1:1,
31101 = Apocalipsis 22:21), así que cualquier versión sirve con los mismos
enlaces.
"""
import argparse
import json
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
OUT = ROOT / "app" / "data"

REFS_URL = "https://a.openbible.info/data/cross-references.zip"
EBIBLE_URL = "https://ebible.org/Scriptures/{id}_vpl.zip"

# Versiones en castellano de eBible.org con licencia que permite redistribuir.
# La primera es la que se muestra por defecto.
# Para agregar otra: buscá su id en https://ebible.org/Scriptures/translations.csv
# (columna translationId) y revisá que la licencia lo permita.
BIBLES = [
    {
        "id": "spavbl",
        "short": "VBL",
        "name": "Versión Biblia Libre",
        "credit": "© 2025 Jonathan Gallagher. Traducción: Jonathan Gallagher y Shelly Barrios de Avila; colaboración: Gustavo Sanabria y Rebekah Põldaas.",
        "license": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
    },
    {
        "id": "spaRV1909",
        "short": "RV1909",
        "name": "Reina-Valera 1909",
        "credit": "Traducción clásica de Casiodoro de Reina y Cipriano de Valera, revisión de 1909.",
        "license": "Dominio público",
        "license_url": None,
    },
    {
        "id": "spabes",
        "short": "BES",
        "name": "La Biblia en Español Sencillo",
        "credit": "Traducción en lenguaje sencillo publicada por eBible.org.",
        "license": "Dominio público",
        "license_url": None,
    },
    {
        "id": "spapddpt",
        "short": "PDT",
        "name": "Palabra de Dios para ti",
        "credit": "© 2020 Asociación Bíblica Latinoamericana.",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
    },
    {
        "id": "spabll",
        "short": "BLL",
        "name": "Santa Biblia libre Latinoamericana",
        "credit": "Traducción libre de eBible.org en castellano latinoamericano.",
        "license": "Dominio público",
        "license_url": None,
    },
    {
        "id": "spaonbv",
        "short": "NBV",
        "name": "Biblica® Open Nueva Biblia Viva 2008",
        "credit": "© 2008 Biblica, Inc. El Antiguo Testamento está incompleto en esta edición.",
        "license": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
    },
]

# Códigos de libro USFM, en orden canónico protestante (66 libros).
USFM = (
    "GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO "
    "ECC SNG ISA JER LAM EZK DAN HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL "
    "MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS "
    "1PE 2PE 1JN 2JN 3JN JUD REV"
).split()
# Algunos archivos VPL usan códigos viejos.
USFM_ALIASES = {
    "1JO": "1JN", "2JO": "2JN", "3JO": "3JN", "EZE": "EZK", "JAM": "JAS", "JOH": "JHN",
    "JOE": "JOL", "MAR": "MRK", "PHI": "PHP", "SOL": "SNG", "NAH": "NAM",
}
# Códigos OSIS que usa OpenBible.info.
OSIS = (
    "Gen Exod Lev Num Deut Josh Judg Ruth 1Sam 2Sam 1Kgs 2Kgs 1Chr 2Chr Ezra Neh Esth "
    "Job Ps Prov Eccl Song Isa Jer Lam Ezek Dan Hos Joel Amos Obad Jonah Mic Nah Hab "
    "Zeph Hag Zech Mal Matt Mark Luke John Acts Rom 1Cor 2Cor Gal Eph Phil Col 1Thess "
    "2Thess 1Tim 2Tim Titus Phlm Heb Jas 1Pet 2Pet 1John 2John 3John Jude Rev"
).split()
NAMES = (
    "Génesis|Éxodo|Levítico|Números|Deuteronomio|Josué|Jueces|Rut|1 Samuel|2 Samuel|"
    "1 Reyes|2 Reyes|1 Crónicas|2 Crónicas|Esdras|Nehemías|Ester|Job|Salmos|Proverbios|"
    "Eclesiastés|Cantares|Isaías|Jeremías|Lamentaciones|Ezequiel|Daniel|Oseas|Joel|Amós|"
    "Abdías|Jonás|Miqueas|Nahúm|Habacuc|Sofonías|Hageo|Zacarías|Malaquías|Mateo|Marcos|"
    "Lucas|Juan|Hechos|Romanos|1 Corintios|2 Corintios|Gálatas|Efesios|Filipenses|"
    "Colosenses|1 Tesalonicenses|2 Tesalonicenses|1 Timoteo|2 Timoteo|Tito|Filemón|"
    "Hebreos|Santiago|1 Pedro|2 Pedro|1 Juan|2 Juan|3 Juan|Judas|Apocalipsis"
).split("|")
BOOK = {code: i for i, code in enumerate(USFM)}
BOOK.update({old: BOOK[new] for old, new in USFM_ALIASES.items()})

# La numeración de referencia (tipo KJV) sale de esta versión: tiene 31.102 versículos.
CANON_ID = "spaRV1909"
CANON_SIZE = 31102

OVERVIEW_ARCS = 24000  # arcos que se dibujan en la vista general
OVERVIEW_BUCKET = 16  # versículos agrupados por punta de arco
OVERVIEW_MIN_VOTES = 3


def download(url: str, refresh: bool) -> Path:
    CACHE.mkdir(exist_ok=True)
    path = CACHE / url.rsplit("/", 1)[1]
    if refresh or not path.exists():
        print(f"  descargando {url}")
        tmp = path.with_suffix(".part")
        req = urllib.request.Request(url, headers={"User-Agent": "entre-versiculos-build"})
        with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
            f.write(r.read())
        tmp.replace(path)
    return path


def read_vpl(bible_id: str, refresh: bool) -> dict:
    """Devuelve {(libro, capítulo, versículo): texto} con los 66 libros."""
    with zipfile.ZipFile(download(EBIBLE_URL.format(id=bible_id), refresh)) as z:
        lines = z.read(f"{bible_id}_vpl.txt").decode("utf-8-sig").splitlines()
    verses = {}
    for line in lines:
        m = re.fullmatch(r"(\w+) (\d+):(\d+) (.*)", line)
        if m and m[1] in BOOK:
            verses[(BOOK[m[1]], int(m[2]), int(m[3]))] = m[4].strip()
    return verses


def build_canon(refresh: bool) -> list:
    canon = sorted(read_vpl(CANON_ID, refresh))
    assert len(canon) == CANON_SIZE, f"{CANON_ID}: {len(canon)} versículos"
    return canon


def chapter_sizes(canon: list) -> list:
    """[[versículos del cap. 1, cap. 2, …] por libro]."""
    books = [[] for _ in range(66)]
    for b, c, v in canon:
        if len(books[b]) < c:
            books[b].append(0)
        books[b][c - 1] = max(books[b][c - 1], v)
    return books


def build_links(canon: list, refresh: bool) -> list:
    index = {f"{OSIS[b]}.{c}.{v}": i for i, (b, c, v) in enumerate(canon)}
    with zipfile.ZipFile(download(REFS_URL, refresh)) as z:
        lines = z.read("cross_references.txt").decode().splitlines()[1:]
    links = []
    for line in lines:
        origin, target, votes = line.split("\t")[:3]
        first, _, last = target.partition("-")
        if origin not in index or first not in index:
            continue
        start = index[first]
        stop = max(start, index.get(last, start))
        links.append([index[origin], start, stop, int(votes)])
    assert len(links) > 340000, len(links)
    john, rom = index["John.3.16"], index["Rom.5.8"]
    assert any(l[0] == john and l[1] == rom for l in links), "falta Juan 3:16 → Romanos 5:8"
    return links


def build_overview(links: list) -> list:
    best = {}
    for a, b, _, votes in links:
        if a == b or votes < OVERVIEW_MIN_VOTES:
            continue
        pair = tuple(sorted((round(a / OVERVIEW_BUCKET), round(b / OVERVIEW_BUCKET))))
        if pair[0] != pair[1]:
            best[pair] = max(best.get(pair, 0), votes)
    top = sorted(best.items(), key=lambda x: x[1], reverse=True)[:OVERVIEW_ARCS]
    return [[OVERVIEW_BUCKET * a, OVERVIEW_BUCKET * b] for (a, b), _ in top]


def build_bible(meta: dict, canon: list, refresh: bool) -> list:
    verses = read_vpl(meta["id"], refresh)
    text = [verses.get(key, "") for key in canon]
    missing = text.count("")
    extra = len(set(verses) - set(canon))
    note = f" ({missing} faltantes, {extra} fuera de la numeración)" if missing or extra else ""
    print(f"  {meta['short']:7} {CANON_SIZE - missing} versículos{note}")
    return text


def dump(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--refresh", action="store_true", help="volver a descargar las fuentes")
    args = parser.parse_args()

    print("Numeración de referencia")
    canon = build_canon(args.refresh)

    print("Referencias cruzadas")
    links = build_links(canon, args.refresh)
    overview = build_overview(links)
    print(f"  {len(links)} referencias, {len(overview)} arcos en la vista general")

    print("Versiones")
    catalog = []
    for meta in BIBLES:
        dump(OUT / "bibles" / f"{meta['id']}.json", build_bible(meta, canon, args.refresh))
        catalog.append({**meta, "source": f"https://ebible.org/Scriptures/details.php?id={meta['id']}"})

    dump(OUT / "map.json", {
        "names": NAMES,
        "chapters": chapter_sizes(canon),
        "overview": overview,
        "total": len(links),
    })
    dump(OUT / "links.json", links)
    dump(OUT / "bibles.json", catalog)
    print(f"Listo: {OUT.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
