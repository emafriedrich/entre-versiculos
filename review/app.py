"""Revisión compartida del etiquetado por tema (se despliega en Railway).

Sirve la página (index.html) y los pasajes (items.json), y guarda en Postgres
las decisiones Sí / No / Revisar de cada revisor y qué tema está tomando cada
uno, para que dos personas no revisen lo mismo.

    DATABASE_URL=postgres://… PORT=8080 python app.py

Sin login: cualquiera con el link puede revisar. Por eso se validan todas las
entradas, nada se borra (cada cambio queda en el historial) y un tema tomado se
libera solo tras CLAIM_HOURS sin actividad.
"""
import json
import os
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

HERE = Path(__file__).resolve().parent
CLAIM_HOURS = 48
DECISIONS = {"si", "no", "revisar", ""}
ITEMS = json.loads((HERE / "items.json").read_text())
ITEM_IDS = {item["id"] for item in ITEMS["items"]}
TEMA_IDS = {tema["id"] for tema in ITEMS["temas"]}
NAME = re.compile(r"^[\w áéíóúüñÁÉÍÓÚÜÑ.'-]{2,40}$")

SCHEMA = """
create table if not exists decisiones (
  item_id    text primary key,
  decision   text not null,
  comentario text not null default '',
  revisor    text not null,
  fecha      timestamptz not null default now()
);
create table if not exists historial (
  id         bigserial primary key,
  item_id    text not null,
  decision   text not null,
  comentario text not null,
  revisor    text not null,
  fecha      timestamptz not null default now()
);
create table if not exists temas_tomados (
  tema        text primary key,
  revisor     text not null,
  desde       timestamptz not null default now(),
  actividad   timestamptz not null default now()
);
"""

pool = ConnectionPool(os.environ["DATABASE_URL"], min_size=1, max_size=5, kwargs={"row_factory": dict_row}, open=True)
with pool.connection() as conn:
    conn.execute(SCHEMA)


def state() -> dict:
    with pool.connection() as conn:
        conn.execute(f"delete from temas_tomados where actividad < now() - interval '{CLAIM_HOURS} hours'")
        decisions = {r["item_id"]: {"decision": r["decision"], "comentario": r["comentario"], "revisor": r["revisor"]}
                     for r in conn.execute("select item_id, decision, comentario, revisor from decisiones")}
        claims = {r["tema"]: r["revisor"] for r in conn.execute("select tema, revisor from temas_tomados")}
    return {"decisiones": decisions, "tomados": claims}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(HERE), **kwargs)

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Robots-Tag", "noindex")
        super().end_headers()

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/estado":
            return self.send_json(state())
        if self.path in ("/", "/index.html", "/items.json"):
            return super().do_GET()
        self.send_error(404)

    def read_body(self) -> dict:
        size = int(self.headers.get("Content-Length", 0))
        if size > 8000:
            raise ValueError
        data = json.loads(self.rfile.read(size))
        name = str(data.get("revisor", "")).strip()
        if not NAME.match(name):
            raise ValueError
        data["revisor"] = name
        return data

    def do_POST(self):
        try:
            data = self.read_body()
        except (ValueError, json.JSONDecodeError):
            return self.send_json({"error": "datos inválidos"}, 400)
        if self.path == "/api/decision":
            return self.decide(data)
        if self.path == "/api/tomar":
            return self.claim(data)
        if self.path == "/api/soltar":
            return self.release(data)
        return self.send_json({"error": "ruta desconocida"}, 404)

    def decide(self, data):
        item, decision = str(data.get("id", "")), str(data.get("decision", ""))
        note = str(data.get("comentario", "")).strip()[:2000]
        if item not in ITEM_IDS or decision not in DECISIONS:
            return self.send_json({"error": "datos inválidos"}, 400)
        tema = item.rsplit(":", 1)[1]
        with pool.connection() as conn:
            conn.execute("insert into historial (item_id, decision, comentario, revisor) values (%s, %s, %s, %s)",
                         (item, decision, note, data["revisor"]))
            if decision or note:
                conn.execute("""insert into decisiones (item_id, decision, comentario, revisor) values (%s, %s, %s, %s)
                                on conflict (item_id) do update set decision = excluded.decision,
                                comentario = excluded.comentario, revisor = excluded.revisor, fecha = now()""",
                             (item, decision, note, data["revisor"]))
            else:
                conn.execute("delete from decisiones where item_id = %s", (item,))
            conn.execute("update temas_tomados set actividad = now() where tema = %s and revisor = %s", (tema, data["revisor"]))
        return self.send_json({"ok": True})

    def claim(self, data):
        tema = str(data.get("tema", ""))
        if tema not in TEMA_IDS:
            return self.send_json({"error": "tema desconocido"}, 400)
        force = bool(data.get("forzar"))
        with pool.connection() as conn:
            row = conn.execute("select revisor from temas_tomados where tema = %s", (tema,)).fetchone()
            if row and row["revisor"] != data["revisor"] and not force:
                return self.send_json({"ok": False, "revisor": row["revisor"]})
            conn.execute("""insert into temas_tomados (tema, revisor) values (%s, %s)
                            on conflict (tema) do update set revisor = excluded.revisor, desde = now(), actividad = now()""",
                         (tema, data["revisor"]))
        return self.send_json({"ok": True})

    def release(self, data):
        with pool.connection() as conn:
            conn.execute("delete from temas_tomados where tema = %s and revisor = %s", (str(data.get("tema", "")), data["revisor"]))
        return self.send_json({"ok": True})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"Revisión en el puerto {port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
