"""
crea_database.py  -  Crea UN DATABASE PER OGNI LINGUA DEI SEGNI (lis, lsf, lse, asl, ...).

Ogni database ha le stesse tabelle (segni, lemmi, sensi, forme, segnalazioni) e le viste
v_dizionario / v_riepilogo, prese da  db/schema_una_lingua.sql.
Il NOME del database di ogni lingua e' in  profili/lingue_segni.json  (campo "database").
Utente e password di MySQL sono in  config.py  (MYSQL).

Uso:
    python crea_database.py --elenco                 (mostra quali database esistono gia')
    python crea_database.py --lingua lis lsf lse     (crea solo questi)
    python crea_database.py --tutte                  (crea tutte le lingue del profilo)
    python crea_database.py --lingua lsf --sql       (NON tocca MySQL: scrive db/crea_lsf.sql
                                                      da importare a mano in phpMyAdmin / hosting)
Si puo' rilanciare senza rischi: se il database o le tabelle esistono gia', non cancella nulla.
"""
import argparse
import os

import profili

QUI = os.path.dirname(os.path.abspath(__file__))
SCHEMA = os.path.join(QUI, "..", "db", "schema_una_lingua.sql")

try:
    import config
    _DB = dict(config.MYSQL)
except (ImportError, AttributeError):
    _DB = {"host": "localhost", "port": 3306, "user": "root", "password": ""}


def nome_db(lingua):
    return profili.segni(lingua).get("database", lingua)


def istruzioni_schema():
    """Le istruzioni SQL dello schema, una per elemento (senza commenti)."""
    righe = []
    with open(SCHEMA, encoding="utf-8") as f:
        for r in f:
            if r.strip().startswith("--"):
                continue
            righe.append(r.split(" -- ")[0].rstrip() if " -- " in r else r.rstrip())
    testo = "\n".join(righe)
    return [s.strip() for s in testo.split(";") if s.strip()]


def _connetti(database=None):
    import pymysql
    p = {k: v for k, v in _DB.items() if k != "database"}
    if database:
        p["database"] = database
    try:
        return pymysql.connect(**p, charset="utf8mb4")
    except pymysql.err.OperationalError as e:
        if e.args and e.args[0] == 2003:
            raise SystemExit("\nERRORE: MySQL non risponde. Apri il pannello di XAMPP e premi 'Start' su MySQL, "
                             "poi riprova.") from None
        raise


def esiste(database):
    import vrma_online
    if vrma_online.attivo():   # online: il "database" e' il file dati_online/<database>.json.gz
        return os.path.exists(vrma_online.file_dizionario(database))
    con = _connetti()
    with con.cursor() as cur:
        cur.execute("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s", (database,))
        trovato = cur.fetchone() is not None
    con.close()
    return trovato


# colonne che devono distinguere gli accenti (papa / papà): anche nei database creati prima
COLONNE_BIN = [("segni", "codice", "VARCHAR(120)", "NOT NULL"), ("lemmi", "lemma", "VARCHAR(150)", "NOT NULL"),
               ("lemmi", "chiave", "VARCHAR(150)", "NOT NULL"), ("forme", "forma", "VARCHAR(150)", "NOT NULL"),
               ("sensi", "significato", "VARCHAR(120)", "NOT NULL DEFAULT ''"),
               ("segnalazioni", "parola", "VARCHAR(150)", "NOT NULL")]


def ripara_accenti(cur):
    """Porta le colonne di testo a utf8mb4_bin se non lo sono gia' (database creati prima)."""
    for tab, col, tipo, resto in COLONNE_BIN:
        cur.execute("""SELECT COLLATION_NAME FROM information_schema.COLUMNS
                       WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s""", (tab, col))
        r = cur.fetchone()
        if r and r[0] != "utf8mb4_bin":
            cur.execute(f"ALTER TABLE {tab} MODIFY {col} {tipo} CHARACTER SET utf8mb4 COLLATE utf8mb4_bin {resto}")
            print(f"    {tab}.{col}: ora distingue gli accenti (papa / papà)")


def crea(lingua):
    db = nome_db(lingua)
    con = _connetti()
    with con.cursor() as cur:
        cur.execute(f"CREATE DATABASE IF NOT EXISTS `{db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    con.close()
    con = _connetti(db)
    with con.cursor() as cur:
        cur.execute("SET NAMES utf8mb4")
        for s in istruzioni_schema():
            cur.execute(s)
        ripara_accenti(cur)
    con.commit()
    con.close()
    print(f"  {lingua.upper():<7} -> database '{db}' pronto")


def cancella(lingua):
    """Cancella il database della lingua (con tutto il contenuto) dopo conferma scritta."""
    db = nome_db(lingua)
    if not esiste(db):
        return
    con = _connetti(db)
    with con.cursor() as cur:
        try:
            cur.execute("SELECT COUNT(*) FROM segni")
            n = cur.fetchone()[0]
        except Exception:
            n = "?"
    con.close()
    r = input(f"  Il database '{db}' contiene {n} segni e verra' CANCELLATO. "
              f"Hai fatto il backup? Scrivi SI per continuare: ")
    if r.strip().upper() != "SI":
        raise SystemExit("  Annullato: niente e' stato cancellato.")
    con = _connetti()
    with con.cursor() as cur:
        cur.execute(f"DROP DATABASE `{db}`")
    con.close()
    print(f"  {lingua.upper():<7} -> database '{db}' cancellato")


def scrivi_sql(lingua):
    db = nome_db(lingua)
    out = os.path.join(QUI, "..", "db", f"crea_{db}.sql")
    with open(out, "w", encoding="utf-8") as f:
        f.write(f"-- Database della lingua dei segni {lingua.upper()} ({profili.segni(lingua)['nome']})\n")
        f.write("-- Su un hosting che non permette CREATE DATABASE: crea il database dal pannello,\n")
        f.write("-- cancella le due righe CREATE DATABASE / USE qui sotto e importa il resto.\n")
        f.write("SET NAMES utf8mb4;\n")
        f.write(f"CREATE DATABASE IF NOT EXISTS `{db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n")
        f.write(f"USE `{db}`;\n\n")
        for s in istruzioni_schema():
            f.write(s + ";\n\n")
    print(f"  {lingua.upper():<7} -> {os.path.normpath(out)}")


def elenco():
    for codice, prof in profili.LINGUE_SEGNI.items():
        db = prof.get("database", codice)
        try:
            stato = "ESISTE" if esiste(db) else "da creare"
            if stato == "ESISTE":
                con = _connetti(db)
                with con.cursor() as cur:
                    cur.execute("SELECT segni, lemmi, da_verificare, lettere FROM v_riepilogo")
                    n = cur.fetchone()
                con.close()
                stato += f"  ({n[0]} segni, {n[1]} lemmi, {n[3]} lettere, {n[2]} da verificare)"
        except Exception as e:
            stato = f"? ({e})"
        print(f"  {codice.upper():<7} {prof['nome']:<35} database '{db}': {stato}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lingua", nargs="+", help="codici delle lingue dei segni (lis lsf ...)")
    ap.add_argument("--tutte", action="store_true", help="tutte le lingue di profili/lingue_segni.json")
    ap.add_argument("--sql", action="store_true", help="scrive i file .sql invece di creare i database")
    ap.add_argument("--elenco", action="store_true", help="mostra lo stato dei database")
    ap.add_argument("--ricrea", action="store_true",
                    help="CANCELLA il database della lingua e lo ricrea vuoto (chiede conferma)")
    a = ap.parse_args()
    if a.elenco:
        return elenco()
    lingue = list(profili.LINGUE_SEGNI) if a.tutte else (a.lingua or [])
    if not lingue:
        ap.error("usa --lingua CODICE [CODICE ...]  oppure  --tutte  oppure  --elenco")
    for l in lingue:
        if l not in profili.LINGUE_SEGNI:
            print(f"  {l}: codice sconosciuto (vedi profili/lingue_segni.json)")
            continue
        if a.ricrea and not a.sql:
            cancella(l)
        scrivi_sql(l) if a.sql else crea(l)


if __name__ == "__main__":
    main()
