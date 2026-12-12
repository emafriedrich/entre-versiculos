# Entre Versículos

Mapa interactivo de referencias cruzadas de la Biblia en castellano, con varias versiones para leer. Es un sitio estático: no necesita npm, cuenta, API ni internet para usarse en local.

## Abrir

Requiere Python 3. Desde la carpeta del proyecto:

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory app
```

Abrí http://127.0.0.1:8000. Para detener el servidor, apretá Ctrl+C. No abras `index.html` con doble clic: el navegador necesita el servidor para cargar los JSON.

Para publicarlo, subí la carpeta `app/` tal cual a cualquier hosting estático (GitHub Pages, Netlify, Vercel, etc.).

## Estructura

```
app/                      el sitio (lo único que se publica)
  index.html, style.css, app.js
  data/
    map.json              libros, capítulos y arcos de la vista general
    links.json            344.798 referencias cruzadas
    bibles.json           catálogo de versiones y créditos
    bibles/<id>.json      texto de cada versión (31.102 versículos)
scripts/build_data.py     regenera app/data/ desde las fuentes
```

Todos los archivos usan el mismo índice de versículo (0 = Génesis 1:1), así que las referencias funcionan con cualquier versión. La página baja primero solo `map.json` (~330 KB); las referencias y el texto se bajan al buscar un pasaje.

## Regenerar los datos

Los datos ya vienen generados. Solo hace falta si querés agregar una versión o actualizar las fuentes:

```sh
python3 scripts/build_data.py            # descarga lo que falte en .cache/ y regenera
python3 scripts/build_data.py --refresh  # vuelve a descargar todo
```

Para sumar una versión, agregala a la lista `BIBLES` del script. Los ids están en https://ebible.org/Scriptures/translations.csv (columna `translationId`). Revisá antes que la licencia permita redistribuir.

## Créditos y licencias

- Referencias: [OpenBible.info](https://www.openbible.info/labs/cross-references/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Se convirtieron los identificadores a índices y se armó una selección agrupada para la vista general.
- Textos: [eBible.org](https://ebible.org/), sin notas editoriales:
  - [Versión Biblia Libre](https://ebible.org/Scriptures/details.php?id=spavbl), © 2025 Jonathan Gallagher. Traducción: Jonathan Gallagher y Shelly Barrios de Avila; colaboración: Gustavo Sanabria y Rebekah Põldaas. CC BY-SA 4.0.
  - [Reina-Valera 1909](https://ebible.org/Scriptures/details.php?id=spaRV1909). Dominio público.
  - [La Biblia en Español Sencillo](https://ebible.org/Scriptures/details.php?id=spabes). Dominio público.
  - [Palabra de Dios para ti](https://ebible.org/Scriptures/details.php?id=spapddpt), © 2020 Asociación Bíblica Latinoamericana. CC BY 4.0.
  - [Santa Biblia libre Latinoamericana](https://ebible.org/Scriptures/details.php?id=spabll). Dominio público.
  - [Biblica® Open Nueva Biblia Viva 2008](https://ebible.org/Scriptures/details.php?id=spaonbv), © 2008 Biblica, Inc. CC BY-SA 4.0. Antiguo Testamento incompleto.
- Visualización inspirada en Chris Harrison y Christoph Römhild.
