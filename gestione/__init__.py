"""
gestione  -  Pagina /gestione: database, video e animazioni di ogni lingua dei segni,
senza dover ricordare quale .bat lanciare.

Fa le stesse cose dei .bat (carica_dizionari, crea_animazioni, crea_solo_vrma, correggi_tutte,
crea_mappe_mano, esporta_database, importa_database, crea_dizionario_unlis) con gli stessi script,
ma scegliendo le lingue con le caselle e leggendo il registro nella pagina.

SICUREZZA: la pagina funziona SOLO dal PC dove gira l'app (http://localhost:5001/gestione).
Da internet (tunnel Cloudflare, server con Caddy) e dagli altri PC risponde "accesso negato".
Per permettere anche un altro PC della rete di casa, in config.py:
    GESTIONE_IP_AMMESSI = ["192.168.1.20"]

Si attiva in app.py con due righe (prima di  if __name__ == "__main__":):
    import gestione
    gestione.installa(app)

Le cartelle (video di ogni lingua, JSON, scheletro dell'avatar ...) la prima volta vengono lette
dai tuoi .bat; poi si cambiano dalla pagina e restano salvate in gestione/impostazioni.json.
"""
import datetime
import json
import os
import re
import subprocess
import sys
import threading
import time

from flask import Blueprint, abort, jsonify, render_template, request

QUI = os.path.dirname(os.path.abspath(__file__))
FLASK = os.path.dirname(QUI)                                  # cartella flask_app
RADICE = os.path.dirname(FLASK)                               # cartella sopra (lis_avatar, db, avatar_vrm ...)
LIS_AVATAR = os.path.join(RADICE, "lis_avatar")
FILE_IMPOSTAZIONI = os.path.join(QUI, "impostazioni.json")
CARTELLA_REGISTRI = os.path.join(QUI, "registri")
WINDOWS = os.name == "nt"

bp = Blueprint("gestione", __name__, template_folder="templates",
               static_folder="static", static_url_path="/gestione/static")


# ==========================================================================================
# Accesso: solo dal PC dell'app
# ==========================================================================================
_INTESTAZIONI_PROXY = ("Cf-Connecting-Ip", "Cf-Ray", "Cdn-Loop", "X-Forwarded-For",
                       "X-Real-Ip", "Forwarded", "X-Forwarded-Host")


def e_locale():
    import config
    ammessi = {"127.0.0.1", "::1"} | set(getattr(config, "GESTIONE_IP_AMMESSI", []) or [])
    if request.remote_addr not in ammessi:
        return False
    # il tunnel Cloudflare e Caddy si collegano da 127.0.0.1: si riconoscono dalle intestazioni
    return not any(h in request.headers for h in _INTESTAZIONI_PROXY)


def _controlla_richiesta(modifica=False):
    if not e_locale():
        abort(403)
    if modifica:
        # difesa da pagine di altri siti aperte nello stesso browser: serve l'intestazione X-Gestione
        if request.headers.get("X-Gestione") != "1":
            abort(403)
        origine = request.headers.get("Origin")
        if origine and origine.rstrip("/") != request.host_url.rstrip("/"):
            abort(403)


# ==========================================================================================
# Impostazioni: cartelle e parametri (la prima volta lette dai .bat)
# ==========================================================================================
def _lingue():
    import profili
    return list(profili.LINGUE_SEGNI.items())


def _leggi_bat(nome):
    """{NOME: valore} dalle righe  set "NOME=valore"  di un .bat (se c'e')."""
    valori = {}
    p = os.path.join(FLASK, nome)
    if not os.path.isfile(p):
        return valori
    for enc in ("utf-8", "cp1252"):
        try:
            testo = open(p, encoding=enc).read()
            break
        except UnicodeDecodeError:
            continue
    else:
        return valori
    for m in re.finditer(r'^\s*set\s+"([A-Za-z_]+)=(.*)"\s*$', testo, re.M | re.I):
        valori[m.group(1).upper()] = m.group(2).strip()
    return valori


def _predefinite():
    car = _leggi_bat("carica_dizionari.bat")
    ani = _leggi_bat("crea_animazioni.bat")
    vrm = _leggi_bat("crea_solo_vrma.bat")
    esp = _leggi_bat("esporta_database.bat")
    uni = _leggi_bat("crea_dizionario_unlis.bat")
    att = _leggi_bat("crea_dizionario_unlis_attori.bat")
    video = {}
    for codice, _ in _lingue():
        k = codice.upper()
        video[codice] = ani.get(k) or car.get(k) or ""
    py_venv = os.path.join(RADICE, "venv", "Scripts" if WINDOWS else "bin", "python.exe" if WINDOWS else "python")
    return {
        "video": video,
        "json": ani.get("JSONROOT") or vrm.get("JSONROOT") or os.path.join(RADICE, "JSON"),
        "originali": ani.get("ORIGINALI") or os.path.join(RADICE, "vrma_originali"),
        "rig": ani.get("RIG") or vrm.get("RIG") or r"..\avatar_vrm\rig_suzie.json",
        "processi": int(re.sub(r"\D", "", ani.get("PROCESSI", "")) or 4),
        "mysqlbin": esp.get("MYSQLBIN") or (r"C:\xampp\mysql\bin" if WINDOWS else "/usr/bin"),
        "backup": os.path.join(RADICE, "db", "backup"),
        "python": py_venv if os.path.isfile(py_venv) else sys.executable,
        "forme_unlis": int(re.sub(r"\D", "", uni.get("FORME", "")) or 1024),
        "cloudflared": _trova_cloudflared(),
        # unLIS con piu' attori (come crea_dizionario_unlis_attori.bat)
        "dizionario_lis": att.get("DIZIONARIO") or os.path.join(RADICE, "dizionario_lis"),
        # UNA cartella per tutti gli attori: ogni sottocartella = un attore, dentro i suoi .mp4 (uno per parola)
        "radice_attori": (os.path.dirname(att["LIBRERIA_LIS"].rstrip("\\/")) if att.get("LIBRERIA_LIS") else ""),
        # la libreria da cui sono nati i JSON della LIS: un NOME di sottocartella della radice (o un percorso)
        "libreria_base": (os.path.basename(att["LIBRERIA_LIS"].rstrip("\\/")) if att.get("LIBRERIA_LIS") else ""),
        "attori_video": att.get("ATTORI_VIDEO") or os.path.join(RADICE, "ESEMPI_ATTORI", "VIDEO"),
        "attori_json": att.get("ATTORI_JSON") or os.path.join(RADICE, "ESEMPI_ATTORI", "JSON"),
    }


def _trova_cloudflared():
    import shutil
    trovato = shutil.which("cloudflared")
    if trovato:
        return trovato
    for p in (r"C:\Program Files (x86)\cloudflared\cloudflared.exe", r"C:\Program Files\cloudflared\cloudflared.exe",
              os.path.join(RADICE, "cloudflared.exe"), os.path.join(FLASK, "cloudflared.exe")):
        if os.path.isfile(p):
            return p
    return "cloudflared"


def impostazioni():
    base = _predefinite()
    if os.path.isfile(FILE_IMPOSTAZIONI):
        try:
            salvate = json.load(open(FILE_IMPOSTAZIONI, encoding="utf-8"))
            video = {**base["video"], **(salvate.get("video") or {})}
            base.update({k: v for k, v in salvate.items() if k in base and k != "video"})
            base["video"] = video
        except (OSError, ValueError) as e:
            print("[gestione] impostazioni.json non leggibile:", e)
    return base


def impostazioni_private():
    """Le impostazioni salvate per intero, compresa l'impronta della password (mai mandata al browser)."""
    try:
        return json.load(open(FILE_IMPOSTAZIONI, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def salva_impostazioni(nuove):
    attuali = impostazioni()
    h = impostazioni_private().get("password_dizionario_hash")
    if nuove.get("password_togli"):
        h = None
    elif str(nuove.get("password_nuova") or "").strip():
        pw = str(nuove["password_nuova"]).strip()
        if len(pw) < 8:
            raise ValueError("la password deve avere almeno 8 caratteri")
        from werkzeug.security import generate_password_hash
        h = generate_password_hash(pw)
    if h:
        attuali["password_dizionario_hash"] = h
    for k in ("json", "originali", "rig", "mysqlbin", "backup", "python", "cloudflared", "dizionario_lis",
              "radice_attori", "libreria_base", "attori_video", "attori_json"):
        if k in nuove:
            attuali[k] = str(nuove[k]).strip().strip('"')
    for k in ("processi", "forme_unlis"):
        if k in nuove:
            try:
                attuali[k] = max(1, int(nuove[k]))
            except (TypeError, ValueError):
                pass
    if isinstance(nuove.get("video"), dict):
        for codice, cart in nuove["video"].items():
            attuali["video"][codice] = str(cart or "").strip().strip('"')
    with open(FILE_IMPOSTAZIONI, "w", encoding="utf-8") as f:
        json.dump(attuali, f, ensure_ascii=False, indent=1)
    return impostazioni()


def _assoluto(p):
    """Percorsi relativi (come nei .bat) rispetto alla cartella flask_app."""
    return os.path.normpath(p if os.path.isabs(p) else os.path.join(FLASK, p))


# ==========================================================================================
# Cartelle degli attori:  <radice>\<attore>\<parola>.mp4
#   - ogni sottocartella e' un attore (il nome lo decide chi la crea)
#   - le cartelle che iniziano con "_" e la libreria base sono escluse
#   - <attore>\_attore.json (facoltativo): nome da mostrare, mano, specchiato, consenso, fonte
# ==========================================================================================
ESTENSIONI_VIDEO = (".mp4", ".webm", ".mov", ".mkv", ".avi")


FILE_CONFIG_ATTORI = os.path.join(FLASK, "configDizionario.py")
_CONF = {"mtime": None, "dati": None}


def config_attori():
    """Il contenuto di flask_app\\configDizionario.py (riletto se cambia), oppure None se non c'e'."""
    try:
        m = os.path.getmtime(FILE_CONFIG_ATTORI)
    except OSError:
        return None
    if m != _CONF["mtime"]:
        import runpy
        try:
            d = runpy.run_path(FILE_CONFIG_ATTORI)
            _CONF["dati"] = {"CARTELLA_ATTORI": d.get("CARTELLA_ATTORI", ""), "LIBRERIA_BASE": d.get("LIBRERIA_BASE", ""),
                             "ATTORI": d.get("ATTORI") or {}, "errore": None}
        except Exception as e:                   # errore di scrittura nel file: lo si mostra nella pagina
            _CONF["dati"] = {"CARTELLA_ATTORI": "", "LIBRERIA_BASE": "", "ATTORI": {}, "errore": f"{type(e).__name__}: {e}"}
            print("[gestione] configDizionario.py non leggibile:", e)
        _CONF["mtime"] = m
    return _CONF["dati"]


def radice_attori():
    c = config_attori()
    r = (c["CARTELLA_ATTORI"] if c else "") or impostazioni().get("radice_attori") or ""
    return os.path.normpath(r) if r else ""


def libreria_base():
    """Percorso della libreria da cui sono nati i JSON della LIS (nome dentro la radice, o percorso)."""
    c = config_attori()
    b = ((c["LIBRERIA_BASE"] if c else "") or impostazioni().get("libreria_base") or "").strip().strip('"')
    if not b:
        return ""
    if os.path.isabs(b):
        return os.path.normpath(b)
    r = radice_attori()
    return os.path.normpath(os.path.join(r, b)) if r else ""


def _conta_video(cartella):
    try:
        with os.scandir(cartella) as it:
            return sum(1 for e in it if e.is_file() and e.name.lower().endswith(ESTENSIONI_VIDEO))
    except OSError:
        return None


def cartelle_attori(conta=True):
    """[{nome, cartella, video, info, esiste}] per ogni attore.
    Con configDizionario.py: ESATTAMENTE gli attori scritti li'. Senza: ogni sottocartella della radice
    (escluse quelle che iniziano con '_' e la libreria base)."""
    r, base = radice_attori(), libreria_base()
    c = config_attori()
    if c is not None:
        out = []
        for nome, v in c["ATTORI"].items():
            info = dict(v) if isinstance(v, dict) else {"cartella": v}
            cart = str(info.pop("cartella", "") or nome)
            cart = os.path.normpath(cart if os.path.isabs(cart) else os.path.join(r, cart))
            try:
                with open(os.path.join(cart, "_attore.json"), encoding="utf-8") as f:
                    info = {**json.load(f), **info}
            except (OSError, ValueError):
                pass
            info["nome"] = str(nome)          # nelle pagine si vede il nome neutro (attore1 ...), non quello vero
            esiste = os.path.isdir(cart)
            out.append({"nome": str(nome), "cartella": cart, "info": info, "esiste": esiste,
                        "video": (_conta_video(cart) if esiste else None) if conta else None})
        return out
    out = []
    if not r or not os.path.isdir(r):
        return out
    for e in sorted(os.scandir(r), key=lambda x: x.name.lower()):
        if not e.is_dir() or e.name.startswith((".", "_")):
            continue
        if base and os.path.normcase(os.path.normpath(e.path)) == os.path.normcase(base):
            continue
        info = {}
        try:
            with open(os.path.join(e.path, "_attore.json"), encoding="utf-8") as f:
                info = json.load(f)
        except (OSError, ValueError):
            pass
        out.append({"nome": e.name, "cartella": e.path, "info": info, "esiste": True,
                    "video": _conta_video(e.path) if conta else None})
    return out


def aggiungi_attore_config(nome, cartella, dettagli=None):
    """Aggiunge un attore a configDizionario.py (prima della riga '# <- qui sopra il Dizionario aggiunge ...')."""
    if config_attori() is None:
        return False
    riga = "    " + json.dumps(str(nome), ensure_ascii=False) + ": " + json.dumps(
        {"cartella": cartella, **(dettagli or {})}, ensure_ascii=False) + ","
    testo = open(FILE_CONFIG_ATTORI, encoding="utf-8").read()
    m = re.search(r"^[ \t]*# <- qui sopra il Dizionario aggiunge.*$", testo, re.M)
    if not m:
        m = re.search(r"^}\s*$", testo[testo.find("ATTORI"):], re.M)
        if not m:
            return False
        pos = testo.find("ATTORI") + m.start()
    else:
        pos = m.start()
    nuovo = testo[:pos] + riga.replace(": true", ": True").replace(": false", ": False").replace(": null", ": None") + "\n" + testo[pos:]
    with open(FILE_CONFIG_ATTORI + ".tmp", "w", encoding="utf-8") as f:
        f.write(nuovo)
    os.replace(FILE_CONFIG_ATTORI + ".tmp", FILE_CONFIG_ATTORI)
    return True


def dove_cerco():
    """Riassunto per la pagina: dove il sistema cerca i video."""
    r, base = radice_attori(), libreria_base()
    escluse = []
    if r and os.path.isdir(r):
        escluse = sorted(e.name for e in os.scandir(r) if e.is_dir() and e.name.startswith("_"))
    c = config_attori()
    return {"fonte": "configDizionario.py" if c is not None else "impostazioni",
            "file_config": FILE_CONFIG_ATTORI, "errore_config": (c or {}).get("errore"),
            "radice": r, "radice_esiste": bool(r and os.path.isdir(r)),
            "base": base, "base_esiste": bool(base and os.path.isdir(base)),
            "base_video": _conta_video(base) if base and os.path.isdir(base) else None,
            "attori": cartelle_attori(), "escluse": escluse,
            "attori_video": _assoluto(impostazioni()["attori_video"]),
            "attori_json": _assoluto(impostazioni()["attori_json"])}


# ==========================================================================================
# Stato: database, tabelle, file
# ==========================================================================================
def _conta(cartella, estensione):
    try:
        with os.scandir(cartella) as it:
            return sum(1 for e in it if e.name.lower().endswith(estensione))
    except OSError:
        return None


def _cartella_vrma(codice):
    import config
    sotto = os.path.join(config.VRMA_DIR, codice)
    if os.path.isdir(sotto) or codice != "lis":
        return sotto
    return config.VRMA_DIR


def _connetti(database=None):
    import pymysql
    import config
    p = {k: v for k, v in dict(config.MYSQL).items() if k in ("host", "port", "user", "password")}
    if database:
        p["database"] = database
    return pymysql.connect(**p, charset="utf8mb4", connect_timeout=5, read_timeout=60)


def stato_lingue():
    imp = impostazioni()
    db_esistenti, errore_db = set(), None
    try:
        con = _connetti()
        with con.cursor() as cur:
            cur.execute("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA")
            db_esistenti = {r[0] for r in cur.fetchall()}
        con.close()
    except Exception as e:
        errore_db = f"{type(e).__name__}: {e}"

    righe = []
    for codice, prof in _lingue():
        db = prof.get("database", codice)
        r = {"codice": codice, "nome": prof["nome"], "database": db,
             "db_esiste": (db in db_esistenti) if not errore_db else None,
             "segni": None, "lemmi": None,
             "cartella_video": imp["video"].get(codice, ""),
             "cartella_json": os.path.join(_assoluto(imp["json"]), codice),
             "cartella_vrma": _cartella_vrma(codice),
             "backup": os.path.join(_assoluto(imp["backup"]), f"{db}.sql")}
        if r["db_esiste"]:
            try:
                con = _connetti(db)
                with con.cursor() as cur:
                    cur.execute("SELECT segni, lemmi FROM v_riepilogo")
                    r["segni"], r["lemmi"] = cur.fetchone()
                con.close()
            except Exception as e:
                r["errore"] = f"{type(e).__name__}: {e}"
        r["video"] = _conta(r["cartella_video"], ".mp4") if r["cartella_video"] else None
        r["json"] = _conta(r["cartella_json"], ".json")
        r["vrma"] = _conta(r["cartella_vrma"], ".vrma")
        r["backup_esiste"] = os.path.isfile(r["backup"])
        if r["backup_esiste"]:
            t = os.path.getmtime(r["backup"])
            r["backup_data"] = datetime.datetime.fromtimestamp(t).strftime("%d/%m/%Y %H:%M")
        righe.append(r)
    return {"lingue": righe, "errore_db": errore_db,
            "unlis": os.path.isdir(os.path.join(FLASK, "unlis", "strumenti"))}


def tabelle(codice):
    import profili
    db = profili.segni(codice).get("database", codice)
    con = _connetti(db)
    out = []
    with con.cursor() as cur:
        cur.execute("SELECT TABLE_NAME, TABLE_TYPE FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA = %s ORDER BY TABLE_TYPE, TABLE_NAME", (db,))
        for nome, tipo in cur.fetchall():
            voce = {"nome": nome, "tipo": "vista" if tipo == "VIEW" else "tabella", "righe": None}
            if tipo != "VIEW":
                try:
                    cur.execute(f"SELECT COUNT(*) FROM `{nome}`")
                    voce["righe"] = cur.fetchone()[0]
                except Exception as e:
                    voce["errore"] = str(e)
            out.append(voce)
    con.close()
    return {"database": db, "tabelle": out}


# ==========================================================================================
# Operazioni: ognuna diventa una lista di passi (comandi) per ogni lingua scelta
# ==========================================================================================
OPERAZIONI = {
    "crea_db": {"titolo": "Crea il database", "gruppo": "database", "bat": "crea_database.py",
                "descrizione": "Crea il database e le sue tabelle se mancano. Non cancella niente."},
    "carica_dizionario": {"titolo": "Carica il dizionario dai video", "gruppo": "database",
                          "bat": "carica_dizionari.bat",
                          "descrizione": "Legge i nomi dei video .mp4 della lingua e riempie il database "
                                         "(segni, lemmi, sensi), poi carica le equivalenze. Scrive il "
                                         "rapporto in rapporti\\rapporto_<lingua>.csv."},
    "equivalenze": {"titolo": "Carica solo le equivalenze", "gruppo": "database",
                    "bat": "importa_equivalenze.py",
                    "descrizione": "Ricarica le equivalenze (sinonimi) senza rileggere i video."},
    "esporta": {"titolo": "Fai il backup (.sql)", "gruppo": "database", "bat": "esporta_database.bat",
                "descrizione": "Salva il database in db\\backup\\<lingua>.sql (per copia di sicurezza "
                               "o per il server Oracle)."},
    "importa_backup": {"titolo": "Ripristina dal backup", "gruppo": "database", "pericolo": True,
                       "bat": "importa_database.bat",
                       "descrizione": "SOSTITUISCE il database con il file db\\backup\\<lingua>.sql."},
    "ricrea": {"titolo": "Ricrea da zero", "gruppo": "database", "pericolo": True,
               "bat": "crea_database.py --ricrea",
               "descrizione": "Fa prima il backup, poi CANCELLA il database, lo ricrea vuoto e, se è "
                              "indicata la cartella dei video, ricarica dizionario ed equivalenze."},
    "animazioni": {"titolo": "Crea le animazioni dai video", "gruppo": "animazioni",
                   "bat": "crea_animazioni.bat",
                   "descrizione": "Video → JSON (MediaPipe) → .vrma → correzione braccia/busto → mano "
                                  "dominante. Lungo (ore). Si può fermare e riprendere: i file già pronti "
                                  "non vengono rifatti."},
    "solo_vrma": {"titolo": "Rifai i .vrma dai JSON", "gruppo": "animazioni", "bat": "crea_solo_vrma.bat",
                  "descrizione": "Non rilegge i video. Con «rigenera» i .vrma esistenti vengono spostati "
                                 "in <lingua>_vecchi e rifatti tutti; senza, si completano solo quelli mancanti."},
    "correggi": {"titolo": "Correggi braccia e busto", "gruppo": "animazioni", "bat": "correggi_tutte.bat",
                 "descrizione": "Corregge le compenetrazioni nei .vrma esistenti. I file già corretti "
                                "non vengono toccati."},
    "mappe_mano": {"titolo": "Mappa della mano dominante", "gruppo": "animazioni", "bat": "crea_mappe_mano.bat",
                   "descrizione": "Riscrive _mano.json (con quale mano è fatto ogni segno) dai JSON."},
    "unlis_attori": {"titolo": "Aggiungi i nuovi attori", "gruppo": "unlis",
                     "bat": "crea_dizionario_unlis_attori.bat",
                     "descrizione": "1) prende i video nuovi dalle cartelle degli attori (e toglie quelli degli attori "
                                    "o dei video cancellati), 2) li passa da MediaPipe (solo i nuovi), 3) rifà il "
                                    "dizionario della unLIS. Non dipende dalle lingue scelte."},
    "sposta_registrazioni": {"titolo": "Porta il dizionario_lis nelle cartelle degli attori", "gruppo": "unlis",
                             "bat": "(nuovo, da fare una volta)",
                             "descrizione": "Copia le riprese del vecchio dizionario_lis (Erika, Alex, Babbel, webcam) "
                                            "in <cartella degli attori>\\<attore>\\<parola>.mp4. Gli originali restano; "
                                            "il vecchio registro viene messo da parte per non vederle due volte."},
    "unlis": {"titolo": "Rifai il dizionario della unLIS", "gruppo": "unlis", "bat": "crea_dizionario_unlis.bat",
              "descrizione": "Solo il passo 3: rifà unlis\\dati\\dizionario_unlis.json dai JSON già pronti (libreria "
                             "LIS + attori, se ci sono). Utile dopo aver cambiato il numero di forme della mano."},
}


class ErroreOperazione(Exception):
    pass


def _passo(titolo, cmd=None, fn=None, stdin=None, stdin_file=None, env=None):
    return {"titolo": titolo, "cmd": cmd, "fn": fn, "stdin": stdin, "stdin_file": stdin_file, "env": env or {}}


def _richiedi_script(*nomi):
    mancano = [n for n in nomi if not os.path.isfile(os.path.join(LIS_AVATAR, n))]
    if mancano:
        raise ErroreOperazione(f"mancano in {LIS_AVATAR}: " + ", ".join(mancano))


def _mysql_eseguibile(imp, nome):
    p = os.path.join(_assoluto(imp["mysqlbin"]), nome + (".exe" if WINDOWS else ""))
    if not os.path.isfile(p):
        raise ErroreOperazione(f"non trovo {p}: correggi «Cartella mysql\\bin» nelle impostazioni")
    return p


def _mysql_parametri():
    import config
    m = dict(config.MYSQL)
    return (["-h", str(m.get("host", "localhost")), "-P", str(m.get("port", 3306)), "-u", str(m.get("user", "root"))],
            {"MYSQL_PWD": str(m.get("password") or "")})


def _passi_esporta(imp, codice, db):
    dump = _mysql_eseguibile(imp, "mysqldump")
    param, env = _mysql_parametri()
    uscita = _assoluto(imp["backup"])
    os.makedirs(uscita, exist_ok=True)
    return [_passo(f"{codice.upper()}: backup → {os.path.join(uscita, db + '.sql')}",
                   [dump, *param, "--default-character-set=utf8mb4", "--routines", "--databases", db,
                    f"--result-file={os.path.join(uscita, db + '.sql')}"], env=env)]


def _salta(codice, motivo):
    p = _passo(f"{codice.upper()}: saltata", fn=lambda: motivo)
    p["salta"] = True
    return p


def _cartella_video(imp, codice):
    """La cartella dei video, oppure None con il motivo per saltare la lingua."""
    cart = imp["video"].get(codice, "")
    if not cart:
        return None, "manca la cartella dei video (vedi Impostazioni)"
    if not os.path.isdir(cart):
        return None, f"la cartella dei video «{cart}» non esiste"
    return cart, None


def _passi_dizionario(imp, py, codice):
    cart, motivo = _cartella_video(imp, codice)
    if not cart:
        return [_salta(codice, motivo)]
    return [
        _passo(f"{codice.upper()}: crea il database (se manca)", [py, "crea_database.py", "--lingua", codice]),
        _passo(f"{codice.upper()}: carica i segni dai video",
               [py, "importa_segni.py", "--lingua", codice, "--cartella", cart,
                "--rapporto", os.path.join("rapporti", "rapporto.csv")]),
        _passo(f"{codice.upper()}: carica le equivalenze", [py, "importa_equivalenze.py", "--lingua", codice]),
    ]


def costruisci(operazione, lingue, opzioni):
    """Lista dei passi, oppure ErroreOperazione con il motivo (prima di iniziare)."""
    import profili
    if operazione not in OPERAZIONI:
        raise ErroreOperazione("operazione sconosciuta")
    imp = impostazioni()
    py = imp["python"] or sys.executable
    if not os.path.isfile(py) and not WINDOWS:
        py = sys.executable
    lingue = [l for l in lingue if l in profili.LINGUE_SEGNI]
    if not operazione.startswith(("unlis", "sposta")) and not lingue:
        raise ErroreOperazione("scegli almeno una lingua con le caselle")
    json_root = _assoluto(imp["json"])
    rig = _assoluto(imp["rig"])
    proc = str(imp["processi"])
    originali = _assoluto(imp["originali"])
    passi = []

    if operazione in ("animazioni", "solo_vrma") and not os.path.isfile(rig):
        raise ErroreOperazione(f"non trovo lo scheletro dell'avatar «{rig}» (impostazioni: Scheletro)")

    for codice in lingue:
        db = profili.segni(codice).get("database", codice)
        vrma = os.path.join("static", "vrma", codice)
        jdir = os.path.join(json_root, codice)
        if operazione == "crea_db":
            passi.append(_passo(f"{codice.upper()}: crea il database", [py, "crea_database.py", "--lingua", codice]))
        elif operazione == "carica_dizionario":
            passi += _passi_dizionario(imp, py, codice)
        elif operazione == "equivalenze":
            passi.append(_passo(f"{codice.upper()}: carica le equivalenze",
                                [py, "importa_equivalenze.py", "--lingua", codice]))
        elif operazione == "esporta":
            passi += _passi_esporta(imp, codice, db)
        elif operazione == "importa_backup":
            f = os.path.join(_assoluto(imp["backup"]), f"{db}.sql")
            if not os.path.isfile(f):
                raise ErroreOperazione(f"{codice.upper()}: non c'è il file di backup {f}")
            param, env = _mysql_parametri()
            passi.append(_passo(f"{codice.upper()}: ripristino da {f}",
                                [_mysql_eseguibile(imp, "mysql"), *param, "--default-character-set=utf8mb4"],
                                stdin_file=f, env=env))
        elif operazione == "ricrea":
            if _db_esiste(db):
                passi += _passi_esporta(imp, codice, db)
            passi.append(_passo(f"{codice.upper()}: cancella e ricrea il database vuoto",
                                [py, "crea_database.py", "--lingua", codice, "--ricrea"], stdin="SI\n"))
            if _cartella_video(imp, codice)[0]:
                passi += _passi_dizionario(imp, py, codice)[1:]
        elif operazione == "animazioni":
            _richiedi_script("crea_json_da_video.py", "batch_vrma.py", "correggi_vrma.py",
                             "crea_mappa_mano.py", "analizza_mano.py")
            for m in ("pose_landmarker_full.task", "hand_landmarker.task", "face_landmarker.task"):
                if not os.path.isfile(os.path.join(LIS_AVATAR, "MODELS", m)):
                    raise ErroreOperazione(f"manca il modello MediaPipe {os.path.join(LIS_AVATAR, 'MODELS', m)}")
            cart, motivo = _cartella_video(imp, codice)
            if not cart:
                passi.append(_salta(codice, motivo))
                continue
            la = os.path.join("..", "lis_avatar")
            passi += [
                _passo(f"{codice.upper()}: video → JSON",
                       [py, os.path.join(la, "crea_json_da_video.py"), "--video", cart, "--json", jdir,
                        "--silenzioso", "--processi", proc]),
                _passo(f"{codice.upper()}: JSON → VRMA",
                       [py, os.path.join(la, "batch_vrma.py"), "--rig", rig, "--in", jdir, "--out", vrma]),
                _passo(f"{codice.upper()}: correzione braccia/busto",
                       [py, os.path.join(la, "correggi_vrma.py"), "--in", vrma, "--sul-posto",
                        "--originali", os.path.join(originali, codice)]),
                _passo(f"{codice.upper()}: mano dominante (_mano.json)",
                       [py, os.path.join(la, "crea_mappa_mano.py"), "--json", jdir,
                        "--out", os.path.join(vrma, "_mano.json"), "--processi", proc]),
            ]
        elif operazione == "solo_vrma":
            _richiedi_script("batch_vrma.py", "correggi_vrma.py", "core.py", "vrma_export.py")
            if not os.path.isdir(jdir):
                passi.append(_salta(codice, f"non trovo i JSON in «{jdir}»"))
                continue
            la = os.path.join("..", "lis_avatar")
            if opzioni.get("rigenera"):
                passi.append(_passo(f"{codice.upper()}: sposta i .vrma esistenti in {codice}_vecchi",
                                    fn=lambda c=codice: _sposta_vecchi(c)))
            passi += [
                _passo(f"{codice.upper()}: JSON → VRMA",
                       [py, os.path.join(la, "batch_vrma.py"), "--rig", rig, "--in", jdir, "--out", vrma]),
                _passo(f"{codice.upper()}: correzione braccia/busto",
                       [py, os.path.join(la, "correggi_vrma.py"), "--in", vrma, "--sul-posto",
                        "--originali", os.path.join(originali, codice)]),
            ]
        elif operazione == "correggi":
            _richiedi_script("correggi_vrma.py")
            if not os.path.isdir(os.path.join(FLASK, vrma)):
                passi.append(_salta(codice, f"non ci sono .vrma in «{vrma}»"))
            else:
                passi.append(_passo(f"{codice.upper()}: correzione braccia/busto",
                                    [py, os.path.join("..", "lis_avatar", "correggi_vrma.py"), "--in", vrma,
                                     "--sul-posto", "--originali", os.path.join(originali, codice)]))
        elif operazione == "mappe_mano":
            _richiedi_script("crea_mappa_mano.py", "analizza_mano.py")
            if not (os.path.isdir(jdir) and os.path.isdir(os.path.join(FLASK, vrma))):
                passi.append(_salta(codice, f"servono i JSON in «{jdir}» e i .vrma in «{vrma}»"))
            else:
                passi.append(_passo(f"{codice.upper()}: mano dominante (_mano.json)",
                                    [py, os.path.join("..", "lis_avatar", "crea_mappa_mano.py"), "--json", jdir,
                                     "--out", os.path.join(vrma, "_mano.json"), "--processi", proc]))

    if operazione in ("unlis", "unlis_attori"):
        passi += _passi_unlis(imp, py, json_root, proc, operazione == "unlis_attori")
    if operazione == "sposta_registrazioni":
        diz, r = _assoluto(imp["dizionario_lis"]), radice_attori()
        if not os.path.isfile(os.path.join(diz, "registrazioni.json")):
            raise ErroreOperazione(f"non c'è niente da spostare: manca {os.path.join(diz, 'registrazioni.json')}")
        if not r or not os.path.isdir(r):
            raise ErroreOperazione(f"non trovo la cartella degli attori «{r}» (Impostazioni → «Cartella degli attori»)")
        cmd = [py, os.path.join("dizionario_lis", "strumenti", "sposta_registrazioni.py"), "--dizionario", diz, "--radice", r]
        for a in cartelle_attori(conta=False):
            if (a.get("info") or {}).get("id_vecchio"):
                cmd += ["--mappa", f"{a['info']['id_vecchio']}={a['cartella']}"]
        passi.append(_passo("Riprese del dizionario_lis → cartelle degli attori", cmd))
    if all(p.get("salta") for p in passi):
        motivi = "\n".join(f"• {p['titolo'].split(':')[0]}: {p['fn']()}" for p in passi)
        raise ErroreOperazione("niente da fare per le lingue scelte:\n" + motivi)
    return passi


def _lista(v):
    return [x.strip().strip('"') for x in str(v or "").split(";") if x.strip()]


def _passi_unlis(imp, py, json_root, proc, nuovi_attori):
    strum = os.path.join("unlis", "strumenti")
    if not os.path.isfile(os.path.join(FLASK, strum, "crea_dizionario_unlis.py")):
        raise ErroreOperazione("la unLIS non è installata (manca unlis\\strumenti\\crea_dizionario_unlis.py)")
    jlis = os.path.join(json_root, "lis")
    if not os.path.isdir(jlis):
        raise ErroreOperazione(f"non trovo i JSON della LIS in «{jlis}» (impostazioni: Cartella dei JSON)")
    av, aj = _assoluto(imp["attori_video"]), _assoluto(imp["attori_json"])
    passi = []
    if nuovi_attori:
        r = radice_attori()
        if not r or not os.path.isdir(r):
            raise ErroreOperazione(f"non trovo la cartella degli attori «{r}» (Impostazioni → «Cartella degli attori»)")
        _richiedi_script("crea_json_da_video.py")
        cmd = [py, os.path.join(strum, "raccogli_attori.py"), "--radice", r, "--out", av, "--json", aj]
        if config_attori() is not None:
            mancanti = [a["nome"] for a in cartelle_attori(conta=False) if not a["esiste"]]
            if mancanti:
                raise ErroreOperazione("in configDizionario.py ci sono attori con la cartella che non esiste: "
                                       + ", ".join(mancanti))
            for a in cartelle_attori(conta=False):
                cmd += ["--attore", f"{a['nome']}={a['cartella']}"]
        if libreria_base():
            cmd += ["--base", libreria_base()]
        passi += [
            _passo("unLIS 1/3: video nuovi dalle cartelle degli attori (e pulizia di quelli tolti)", cmd),
            _passo("unLIS 2/3: video degli attori → JSON (MediaPipe, solo i nuovi)",
                   [py, os.path.join("..", "lis_avatar", "crea_json_da_video.py"), "--video", av, "--json", aj,
                    "--silenzioso", "--processi", proc]),
        ]
    ingressi = [jlis] + ([aj] if nuovi_attori or os.path.isdir(aj) else [])
    passi.append(_passo(("unLIS 3/3: " if nuovi_attori else "unLIS: ") +
                        "dizionario dei segni (libreria LIS" + (" + attori)" if len(ingressi) > 1 else ")"),
                        [py, os.path.join(strum, "crea_dizionario_unlis.py"), "--in", *ingressi, "--taglia-riposo",
                         "--out", os.path.join("unlis", "dati", "dizionario_unlis.json"),
                         "--forme", str(imp["forme_unlis"]), "--processi", proc]))
    return passi


def _db_esiste(db):
    try:
        con = _connetti()
        with con.cursor() as cur:
            cur.execute("SELECT 1 FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s", (db,))
            ok = cur.fetchone() is not None
        con.close()
        return ok
    except Exception:
        return False


def _sposta_vecchi(codice):
    cart = os.path.join(FLASK, "static", "vrma", codice)
    vecchi = cart + "_vecchi"
    if not os.path.isdir(cart):
        return "niente da spostare"
    if os.path.isdir(vecchi):
        return f"{codice}_vecchi esiste già: la cartella resta com'è, si completano solo i .vrma mancanti"
    os.rename(cart, vecchi)
    return f"spostata in {vecchi}"


# ==========================================================================================
# Esecuzione: un lavoro alla volta, in un thread, con il registro leggibile dalla pagina
# ==========================================================================================
class Lavoro:
    MAX_RIGHE = 4000

    def __init__(self, operazione, lingue, passi, app):
        self.id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self.operazione, self.lingue, self.passi, self.app = operazione, lingue, passi, app
        self.righe, self.inizio_righe = [], 0          # inizio_righe: quante righe vecchie sono state tolte
        self.stato = "in corso"                        # in corso | finito | errori | fermato
        self.passo_corrente, self.errori = 0, 0
        self.inizio, self.fine = time.time(), None
        self.processo, self.da_fermare = None, False
        self.lock = threading.Lock()
        os.makedirs(CARTELLA_REGISTRI, exist_ok=True)
        self.file_registro = os.path.join(CARTELLA_REGISTRI, f"{self.id}_{operazione}.log")

    def scrivi(self, testo):
        with self.lock:
            for r in str(testo).splitlines() or [""]:
                self.righe.append(r)
            if len(self.righe) > self.MAX_RIGHE:
                tolte = len(self.righe) - self.MAX_RIGHE
                del self.righe[:tolte]
                self.inizio_righe += tolte
        try:
            with open(self.file_registro, "a", encoding="utf-8") as f:
                f.write(str(testo) + "\n")
        except OSError:
            pass

    def esegui(self):
        titolo = OPERAZIONI[self.operazione]["titolo"]
        self.scrivi(f"### {titolo}  —  {', '.join(l.upper() for l in self.lingue) or 'unLIS'}")
        self.scrivi(f"### {len(self.passi)} passi. Registro completo: {self.file_registro}")
        for i, p in enumerate(self.passi, 1):
            if self.da_fermare:
                break
            self.passo_corrente = i
            self.scrivi("")
            self.scrivi(f"===== [{i}/{len(self.passi)}] {p['titolo']} =====")
            try:
                if p["fn"]:
                    self.scrivi(p["fn"]())
                    continue
                codice = self._esegui_comando(p)
                if self.da_fermare:
                    break
                if codice != 0:
                    self.errori += 1
                    self.scrivi(f"!!! il passo è finito con errore (codice {codice})")
            except Exception as e:
                self.errori += 1
                self.scrivi(f"!!! {type(e).__name__}: {e}")
        self.fine = time.time()
        self.stato = "fermato" if self.da_fermare else ("errori" if self.errori else "finito")
        durata = int(self.fine - self.inizio)
        self.scrivi("")
        self.scrivi(f"### {self.stato.upper()} in {durata // 3600}h {durata % 3600 // 60}m {durata % 60}s"
                    + (f" — {self.errori} passi con errori" if self.errori else ""))
        if OPERAZIONI[self.operazione]["gruppo"] == "database":
            self._ricarica_dizionari()

    def _esegui_comando(self, p):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", **p["env"])
        self.scrivi("> " + " ".join(f'"{c}"' if " " in c else c for c in p["cmd"]))
        stdin = subprocess.PIPE if p["stdin"] is not None else (
            open(p["stdin_file"], "rb") if p["stdin_file"] else subprocess.DEVNULL)
        extra = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
        try:
            self.processo = subprocess.Popen(p["cmd"], cwd=FLASK, env=env, stdin=stdin,
                                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **extra)
        except FileNotFoundError as e:
            self.scrivi(f"!!! programma non trovato: {e}")
            return -1
        if p["stdin"] is not None:
            try:
                self.processo.stdin.write(p["stdin"].encode())
                self.processo.stdin.close()
            except OSError:
                pass
        buf = b""
        while True:
            pezzo = self.processo.stdout.read1(4096) if hasattr(self.processo.stdout, "read1") \
                else self.processo.stdout.read(4096)
            if not pezzo:
                break
            buf += pezzo
            # le barre di avanzamento usano \r: si tiene solo l'ultimo aggiornamento della riga
            *complete, buf = re.split(rb"\r\n|\n", buf)
            for r in complete:
                self.scrivi(r.split(b"\r")[-1].decode("utf-8", "replace"))
        if buf:
            self.scrivi(buf.split(b"\r")[-1].decode("utf-8", "replace"))
        codice = self.processo.wait()
        if p["stdin_file"]:
            stdin.close()
        self.processo = None
        return codice

    def ferma(self):
        self.da_fermare = True
        pr = self.processo
        if pr and pr.poll() is None:
            self.scrivi("!!! fermato dall'utente")
            if WINDOWS:   # chiude anche i processi figli (MediaPipe usa piu' processi)
                subprocess.run(["taskkill", "/PID", str(pr.pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                import signal
                try:
                    os.killpg(pr.pid, signal.SIGTERM)
                except OSError:
                    pr.kill()

    def _ricarica_dizionari(self):
        f = self.app.view_functions.get("api_ricarica")
        if not f:
            return
        try:
            with self.app.app_context():
                f()
            self.scrivi("### dizionari dell'app ricaricati: le traduzioni usano già i dati nuovi")
        except Exception as e:
            self.scrivi(f"(dizionari non ricaricati: {e} — riavvia l'app per usare i dati nuovi)")

    def riassunto(self, da=0):
        with self.lock:
            da = max(da, self.inizio_righe)
            righe = self.righe[da - self.inizio_righe:]
            prossima = self.inizio_righe + len(self.righe)
        return {"id": self.id, "operazione": self.operazione,
                "titolo": OPERAZIONI[self.operazione]["titolo"], "lingue": self.lingue,
                "stato": self.stato, "passo": self.passo_corrente, "passi": len(self.passi),
                "titolo_passo": self.passi[self.passo_corrente - 1]["titolo"] if self.passo_corrente else "",
                "errori": self.errori, "secondi": int((self.fine or time.time()) - self.inizio),
                "righe": righe, "da": da, "prossima": prossima, "registro": self.file_registro}


LAVORO = {"corrente": None}


# ==========================================================================================
# Indirizzi
# ==========================================================================================
@bp.before_request
def _password_richiesta():
    """Gestione tecnica e Metti online: solo da questo PC E con la password del Dizionario (config.py)."""
    if request.endpoint == "gestione.static":
        return None
    if not e_locale():
        return None                                  # le singole pagine rispondono gia' "accesso negato"
    try:
        import dizionario_lis as D
    except ImportError:
        return None                                  # senza il Dizionario: basta essere su questo PC
    if D.autorizzato():
        return None
    from flask import redirect, url_for
    if "/api/" in request.path or request.method != "GET":
        return jsonify({"errore": "Accesso scaduto: ricarica la pagina e scrivi la password."}), 401
    return redirect(url_for("dizionario.accesso", dopo=request.full_path))


@bp.get("/gestione")
def pagina():
    if not e_locale():
        return render_template("gestione/negato.html"), 403
    return render_template("gestione/pagina.html", modulo_attivo="aiuto",
                           operazioni=OPERAZIONI)


@bp.get("/gestione/api/stato")
def api_stato():
    _controlla_richiesta()
    s = stato_lingue()
    s["impostazioni"] = impostazioni()
    s["impostazioni"]["password_impostata"] = bool(impostazioni_private().get("password_dizionario_hash"))
    s["dove_cerco"] = dove_cerco()
    lav = LAVORO["corrente"]
    s["lavoro"] = lav.riassunto(10 ** 9) if lav else None
    return jsonify(s)


@bp.get("/gestione/api/tabelle/<codice>")
def api_tabelle(codice):
    _controlla_richiesta()
    try:
        return jsonify(tabelle(codice))
    except Exception as e:
        return jsonify({"errore": f"{type(e).__name__}: {e}"}), 500


@bp.post("/gestione/api/impostazioni")
def api_impostazioni():
    _controlla_richiesta(modifica=True)
    try:
        r = salva_impostazioni(request.get_json(silent=True) or {})
    except ValueError as e:
        return jsonify({"errore": str(e)}), 400
    r["password_impostata"] = bool(impostazioni_private().get("password_dizionario_hash"))
    return jsonify(r)


@bp.post("/gestione/api/avvia")
def api_avvia():
    _controlla_richiesta(modifica=True)
    from flask import current_app
    d = request.get_json(silent=True) or {}
    lav = LAVORO["corrente"]
    if lav and lav.stato == "in corso":
        return jsonify({"errore": f"c'è già un lavoro in corso: «{lav.riassunto()['titolo']}». "
                                  "Aspetta che finisca o fermalo."}), 409
    op = d.get("operazione")
    if OPERAZIONI.get(op, {}).get("pericolo") and str(d.get("conferma", "")).strip().upper() != "SI":
        return jsonify({"errore": "operazione non confermata"}), 400
    try:
        passi = costruisci(op, d.get("lingue") or [], d.get("opzioni") or {})
    except ErroreOperazione as e:
        return jsonify({"errore": str(e)}), 400
    lav = Lavoro(op, d.get("lingue") or [], passi, current_app._get_current_object())
    LAVORO["corrente"] = lav
    threading.Thread(target=lav.esegui, daemon=True, name=f"gestione-{op}").start()
    return jsonify(lav.riassunto())


@bp.get("/gestione/api/lavoro")
def api_lavoro():
    _controlla_richiesta()
    lav = LAVORO["corrente"]
    if not lav:
        return jsonify(None)
    return jsonify(lav.riassunto(int(request.args.get("da", 0))))


@bp.post("/gestione/api/ferma")
def api_ferma():
    _controlla_richiesta(modifica=True)
    lav = LAVORO["corrente"]
    if lav and lav.stato == "in corso":
        lav.ferma()
    return jsonify({"ok": True})


# ==========================================================================================
# Metti online: tunnel Cloudflare rapido (indirizzo https://....trycloudflare.com)
# ==========================================================================================
class Tunnel:
    RE_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")

    def __init__(self):
        self.processo, self.url, self.porta = None, None, None
        self.stato, self.errore, self.righe, self.inizio = "spento", None, [], None

    def _leggi(self, pr):
        for riga in iter(pr.stdout.readline, b""):
            r = riga.decode("utf-8", "replace").rstrip()
            self.righe = (self.righe + [r])[-60:]
            m = self.RE_URL.search(r)
            if m and not self.url and "api.trycloudflare.com" not in m.group(0):
                self.url, self.stato = m.group(0), "online"
        codice = pr.wait()
        if self.processo is pr:
            self.processo = None
            if self.stato != "spento":
                self.stato = "spento"
                self.errore = (f"il tunnel si è chiuso (codice {codice}): " + " | ".join(self.righe[-3:])
                               if codice else None)

    def avvia(self, porta, eseguibile):
        self.ferma()
        chiudi_tunnel_esterni()
        self.url, self.errore, self.righe, self.porta = None, None, [], porta
        extra = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | 0x08000000} if WINDOWS else {"start_new_session": True}
        try:
            pr = subprocess.Popen([eseguibile, "tunnel", "--no-autoupdate", "--url", f"http://localhost:{porta}"],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **extra)
        except (FileNotFoundError, OSError) as e:
            self.stato, self.errore = "spento", (f"non trovo cloudflared ({eseguibile}): installalo o indica il "
                                                  f"percorso in Gestione tecnica → Impostazioni. [{e}]")
            return
        self.processo, self.stato, self.inizio = pr, "avvio", time.time()
        threading.Thread(target=self._leggi, args=(pr,), daemon=True, name="tunnel").start()

    def ferma(self):
        pr, self.processo = self.processo, None
        self.stato, self.url = "spento", None
        if pr and pr.poll() is None:
            if WINDOWS:
                subprocess.run(["taskkill", "/PID", str(pr.pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                pr.terminate()

    def riassunto(self):
        d = {"stato": self.stato, "url": self.url, "errore": self.errore, "porta": self.porta,
             "secondi": int(time.time() - self.inizio) if self.inizio and self.stato != "spento" else 0,
             "righe": self.righe[-8:], "esterno": None}
        if self.stato == "avvio" and self.inizio and time.time() - self.inizio > 60:
            d["errore"] = "dopo un minuto non è ancora arrivato l'indirizzo: controlla la connessione a internet"
        if self.stato == "spento":
            d["esterno"] = tunnel_esterno()
        return d


def tunnel_esterno():
    """Indirizzo di un tunnel rapido avviato FUORI dall'app (es. con avvia_lis_online.bat), se c'e'.
    cloudflared pubblica l'indirizzo in http://localhost:20241..20245/quicktunnel."""
    import urllib.request
    for porta in range(20241, 20246):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{porta}/quicktunnel", timeout=0.25) as r:
                host = json.loads(r.read().decode()).get("hostname")
                if host:
                    return "https://" + host
        except Exception:
            continue
    return None


def chiudi_tunnel_esterni():
    if WINDOWS:
        subprocess.run(["taskkill", "/IM", "cloudflared.exe", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


TUNNEL = Tunnel()


@bp.get("/condividi")
def pagina_condividi():
    if not e_locale():
        return render_template("gestione/negato.html"), 403
    return render_template("gestione/condividi.html", modulo_attivo="aiuto")


def _info_attori(d):
    try:
        import dizionario_lis as dizionario
        d["dizionario"] = "dizionario" in __import__("flask").current_app.blueprints
        d["password_attori"] = dizionario.password_impostata()
    except Exception:
        d["dizionario"], d["password_attori"] = False, False
    return d


@bp.get("/condividi/api/stato")
def api_tunnel_stato():
    _controlla_richiesta()
    return jsonify(_info_attori(TUNNEL.riassunto()))


@bp.post("/condividi/api/avvia")
def api_tunnel_avvia():
    _controlla_richiesta(modifica=True)
    porta = request.host.rsplit(":", 1)[1] if ":" in request.host else "80"
    TUNNEL.avvia(porta, impostazioni().get("cloudflared") or "cloudflared")
    return jsonify(_info_attori(TUNNEL.riassunto()))


@bp.post("/condividi/api/ferma")
def api_tunnel_ferma():
    _controlla_richiesta(modifica=True)
    TUNNEL.ferma()
    if (request.get_json(silent=True) or {}).get("anche_esterni"):
        chiudi_tunnel_esterni()
    return jsonify(TUNNEL.riassunto())


# ==========================================================================================
def installa(app):
    app.register_blueprint(bp)

    # sezione "Gestione tecnica" nella pagina Aiuto: visibile solo dal PC dell'app
    vecchio_aiuto = app.view_functions.get("aiuto")
    if vecchio_aiuto:
        import comune

        def aiuto():
            sezioni = comune._sezioni_aiuto(app)
            if e_locale():
                sezioni.append({"chiave": "condividi", "titolo": "Metti online", "url": "/condividi",
                                "colore": "#C47A12", "azione": "Metti online il sito",
                                "descrizione": "Un indirizzo da mandare a chi vuoi invitare",
                                "template": "gestione/condividi_aiuto.html"})
                sezioni.append({"chiave": "gestione", "titolo": "Gestione tecnica", "url": "/gestione",
                                "colore": "var(--c-inchiostro)", "azione": "Apri la gestione",
                                "descrizione": "Database, video e animazioni",
                                "template": "gestione/aiuto.html"})
            return render_template("comune/aiuto.html", sezioni=sezioni, modulo_attivo="aiuto")

        app.view_functions["aiuto"] = aiuto
        if "help" in app.view_functions:
            app.view_functions["help"] = aiuto
    import atexit
    atexit.register(TUNNEL.ferma)        # chiudendo l'app si chiude anche il tunnel avviato da qui
    print("[gestione] pagina attiva: http://localhost:<porta>/gestione (solo da questo PC)")
