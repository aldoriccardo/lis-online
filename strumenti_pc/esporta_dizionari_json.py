"""
esporta_dizionari_json.py  -  SUL TUO PC (con XAMPP / MySQL acceso).

Copia il dizionario di ogni lingua dei segni dal database MySQL in un file
    dati_online/<database>.json.gz
che la versione online (Render) legge al posto di MySQL.
Online non serve nessun database: il file e' dentro il repository GitHub e non si cancella mai.

Quando aggiungi o correggi segni nel database, rilancia questo script e ricarica su GitHub
i file della cartella dati_online (Render si aggiorna da solo).

Uso (dalla cartella principale dell'app, quella con app.py):
    venv\\Scripts\\python.exe strumenti_pc\\esporta_dizionari_json.py
"""
import gzip
import json
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, RADICE)

import pymysql      # noqa: E402

import config       # noqa: E402
import profili      # noqa: E402

DOVE = os.path.join(RADICE, "dati_online")

QUERY = """
    SELECT l.id AS lemma_id, l.lemma, l.chiave, l.pos, l.n_parole,
           s.id AS senso_id, s.significato, s.indizi, s.priorita,
           g.id AS segno_id, g.codice, g.glossa, g.classe, g.file_vrma, g.qualita
    FROM lemmi l JOIN sensi s ON s.lemma_id = l.id JOIN segni g ON g.id = s.segno_id
    ORDER BY l.id, s.id"""


def esporta(database):
    p = {k: v for k, v in dict(config.MYSQL).items() if k != "database"}
    con = pymysql.connect(**p, database=database, charset="utf8mb4",
                          cursorclass=pymysql.cursors.DictCursor)
    with con.cursor() as cur:
        cur.execute(QUERY)
        righe = cur.fetchall()
        try:
            cur.execute("SELECT espressione, sostituto FROM equivalenze")
            equivalenze = cur.fetchall()
        except pymysql.err.ProgrammingError:
            equivalenze = []
        cur.execute("SELECT COUNT(*) AS n FROM segni")
        n_segni = cur.fetchone()["n"]
    con.close()
    dati = {"database": database, "segni": n_segni, "righe": righe, "equivalenze": equivalenze}
    os.makedirs(DOVE, exist_ok=True)
    f = os.path.join(DOVE, database + ".json.gz")
    with gzip.open(f, "wt", encoding="utf-8") as out:
        json.dump(dati, out, ensure_ascii=False, separators=(",", ":"), default=str)
    print(f"  {database:<8} {len(righe):>6} righe, {len(equivalenze)} equivalenze -> {f} "
          f"({os.path.getsize(f) // 1024} KB)")


if __name__ == "__main__":
    fatti = set()
    for codice, prof in profili.LINGUE_SEGNI.items():
        db = prof.get("database", codice)
        if db in fatti:
            continue
        try:
            esporta(db)
            fatti.add(db)
        except Exception as e:
            print(f"  {db:<8} SALTATO: {type(e).__name__}: {e}")
    print("Fatto. Ora carica su GitHub i file della cartella dati_online.")
