"""
controllo_database  -  Ferma la procedura e avvisa con un cartello di STOP se il database non risponde.

Cosa fa:
  1. prima di ogni richiesta che ha bisogno del database (/api/traduci, /api/chunk_traduci, ...)
     controlla che MySQL/MariaDB risponda; se non risponde la richiesta NON va avanti e
     l'app risponde 503 con un messaggio chiaro
  2. in tutte le pagine HTML aggiunge da solo lo script avviso_database.js, che mostra
     il cartello di STOP a tutto schermo e riprova da solo finche' il database torna
  3. /api/db_stato  ->  {"ok": true/false, "messaggio": ..., "consiglio": ...}

Si attiva in app.py con due righe (prima di  if __name__ == "__main__":):

    import controllo_database
    controllo_database.installa(app)

Facoltativo in config.py:
    ROTTE_CON_DATABASE = ["/api/traduci", "/api/chunk_traduci", "/api/ricarica"]   # le richieste da bloccare
"""
import os
import time

from flask import jsonify, request, send_from_directory

QUI = os.path.dirname(os.path.abspath(__file__))

# richieste che senza database non possono funzionare (si confronta l'inizio dell'indirizzo)
ROTTE_PREDEFINITE = ["/api/traduci", "/api/chunk_traduci", "/api/ricarica"]

CACHE_SECONDI = 5          # il controllo si ripete al massimo ogni 5 secondi (piu' richieste insieme: un solo controllo)
TIMEOUT_SECONDI = 3        # se MySQL non risponde entro 3 secondi, e' considerato spento

_ultimo = {"quando": 0.0, "esito": None}


def _parametri():
    import config
    p = dict(getattr(config, "MYSQL", {}) or {})
    for k in ("database", "db", "charset", "cursorclass", "connect_timeout", "read_timeout", "write_timeout"):
        p.pop(k, None)          # niente doppioni con i parametri passati qui sotto     # basta che risponda il server: il database di ogni lingua lo controlla /stato
    p.setdefault("host", "localhost")
    p.setdefault("port", 3306)
    p.setdefault("user", "root")
    p.setdefault("password", "")
    return p


def controlla(forza=False):
    """{"ok": bool, "messaggio": str, "consiglio": str, "codice": int|None}"""
    adesso = time.monotonic()
    if not forza and _ultimo["esito"] is not None and adesso - _ultimo["quando"] < CACHE_SECONDI:
        return _ultimo["esito"]
    try:
        import pymysql
    except ImportError:
        esito = {"ok": False, "codice": None, "dettaglio": "ImportError: pymysql",
                 "messaggio": "Manca la libreria pymysql: l'app non puo' collegarsi al database.",
                 "consiglio": "Installala con:  pip install pymysql"}
    else:
        try:
            con = pymysql.connect(**_parametri(), connect_timeout=TIMEOUT_SECONDI,
                                  read_timeout=TIMEOUT_SECONDI, charset="utf8mb4")
            con.ping(reconnect=False)
            con.close()
            esito = {"ok": True, "codice": None, "messaggio": "Database disponibile.", "consiglio": ""}
        except BaseException as e:     # anche SystemExit ecc.: il controllo non deve mai far cadere l'app
            esito = _spiega(e)
    _ultimo.update(quando=adesso, esito=esito)
    if not esito["ok"]:
        print(f"[controllo_database] DATABASE NON DISPONIBILE: {esito['messaggio']} ({esito.get('dettaglio', '')})")
    return esito


def _spiega(e):
    codice = e.args[0] if getattr(e, "args", None) and isinstance(e.args[0], int) else None
    dettaglio = f"{type(e).__name__}: {e}"
    if codice in (2003, 2002, 2006, 2013):
        msg = "Il database (MySQL / MariaDB) non risponde: e' spento o irraggiungibile."
        cons = ("Sul PC: apri il pannello di XAMPP e premi «Start» su MySQL.\n"
                "Sul server: sudo systemctl start mariadb")
    elif codice == 1045:
        msg = "Il database ha rifiutato l'accesso: nome utente o password sbagliati."
        cons = "Controlla MYSQL (user / password) in config.py, oppure MYSQL_PASSWORD in /etc/lis.env sul server."
    elif codice == 1040:
        msg = "Il database e' sovraccarico (troppe connessioni)."
        cons = "Aspetta qualche secondo e riprova; se si ripete riavvia MySQL / MariaDB."
    else:
        msg = "Non riesco a collegarmi al database."
        cons = "Controlla che MySQL / MariaDB sia acceso e che i dati in config.py (MYSQL) siano giusti."
    return {"ok": False, "codice": codice, "messaggio": msg, "consiglio": cons, "dettaglio": dettaglio}


def risposta_errore(esito=None):
    """Risposta 503 che lo script della pagina riconosce (e che le pagine vecchie mostrano come "errore")."""
    esito = esito or controlla()
    r = jsonify({"errore": "DATABASE NON DISPONIBILE – " + esito["messaggio"],
                 "errore_db": True, "messaggio": esito["messaggio"], "consiglio": esito["consiglio"],
                 "dettaglio": esito.get("dettaglio", "")})
    r.status_code = 503
    r.headers["X-Errore-Database"] = "1"
    r.headers["Retry-After"] = "15"
    return r


def installa(app):
    import config
    rotte = list(getattr(config, "ROTTE_CON_DATABASE", ROTTE_PREDEFINITE))

    @app.get("/api/db_stato")
    def api_db_stato():
        esito = controlla(forza=request.args.get("forza") == "1")
        r = jsonify(esito)
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.get("/controllo_database/<path:nome>")
    def file_controllo_database(nome):
        return send_from_directory(QUI, nome, max_age=0)

    @app.before_request
    def _blocca_senza_database():
        if request.method == "OPTIONS" or not any(request.path.startswith(p) for p in rotte):
            return None
        esito = controlla()
        if not esito["ok"]:
            return risposta_errore(esito)     # la procedura si ferma qui
        return None

    @app.after_request
    def _aggiungi_avviso(resp):
        """Aggiunge lo script del cartello di STOP a ogni pagina HTML (senza toccare i template)."""
        try:
            if (resp.status_code != 200 or resp.mimetype != "text/html" or resp.direct_passthrough
                    or resp.is_streamed or request.path.startswith("/static/")):
                return resp
            html = resp.get_data(as_text=True)
            basso = html.lower()
            if "avviso_database.js" in html or ("</head>" not in basso and "</body>" not in basso):
                return resp
            # nella <head>: cosi' controlla anche le prime richieste fatte dalla pagina
            tag = '<script src="/controllo_database/avviso_database.js"></script>\n'
            i = basso.find("</head>")
            if i < 0:
                i = basso.rfind("</body>")
            resp.set_data(html[:i] + tag + html[i:])
        except Exception as e:      # l'avviso non deve mai rompere le pagine
            print("[controllo_database] script non aggiunto:", e)
        return resp

    print("[controllo_database] attivo: controllo del database su", ", ".join(rotte))
    esito = controlla(forza=True)
    print("[controllo_database]", "database OK" if esito["ok"] else "ATTENZIONE: " + esito["messaggio"])
