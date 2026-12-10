"""
unlis  -  modulo "Segni -> Frase": riconosce i segni da webcam o video e scrive le glosse.

Tutto il riconoscimento avviene nel browser (MediaPipe + static/lis_core.js).
Il server serve solo la pagina, il dizionario dei segni (dati/templates.json), i modelli
MediaPipe e salva gli esempi registrati dall'utente (dati/esempi_utente.json).

LINGUE (unlis/lingue_unlis.json): le stesse lingue dei segni di profili/lingue_segni.json, ognuna con
la sua cartella dei dati. "visible": false = la cartella c'e' ma la lingua non si vede nella pagina
(per ora si vedono solo LIS e LIS italiano labiale, che usa lo stesso dizionario della LIS).

Pagine:  /unlis/          computer        /unlis/mobile    telefono (aperta dall'app /mobile)
Online (Render) il dizionario sta in dati/dizionario_unlis.json.gz (preparato sul PC con
prepara_unlis_online.bat) e gli esempi registrati restano nel browser.

Impostazioni (facoltative, in config.py dell'app):
  UNLIS_DATI    cartella con templates.json ed esempi_utente.json   (predefinita: unlis/dati)
  UNLIS_MODELLI cartella con pose_landmarker_full.task e hand_landmarker.task
                (predefinita: ../lis_avatar/MODELS; se manca, i modelli vengono presi da Internet)
"""
import json
import os

from flask import Blueprint, abort, jsonify, render_template, request, send_from_directory

QUI = os.path.dirname(os.path.abspath(__file__))
bp = Blueprint("unlis", __name__, url_prefix="/unlis", static_folder="static",
               static_url_path="/static", template_folder="templates")

CFG = {"dati": os.path.join(QUI, "dati"),
       "modelli": os.path.normpath(os.path.join(QUI, "..", "..", "lis_avatar", "MODELS"))}
MODELLI = ("pose_landmarker_full.task", "hand_landmarker.task")
MODELLI_WEB = {
    "pose": "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task",
    "hand": "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task",
}


def _url_modello(nome, web):
    return f"/unlis/modelli/{nome}" if os.path.isfile(os.path.join(CFG["modelli"], nome)) else web


DIZIONARI = ("dizionario_unlis.json", "templates.json")   # il primo che esiste
FILE_DATI = DIZIONARI + ("esempi_utente.json", "argomenti.json")


def _online():
    try:
        import vrma_online
        return vrma_online.attivo()
    except Exception:
        return bool(os.environ.get("LIS_ONLINE") or os.environ.get("RENDER"))


def _esiste(nome, cartella=None):
    """Il file c'e' (anche solo compresso, nome.gz: online il dizionario e' compresso)."""
    p = os.path.join(cartella or CFG["dati"], nome)
    return os.path.isfile(p) or os.path.isfile(p + ".gz")


def _dizionario(cartella=None):
    for nome in DIZIONARI:
        if _esiste(nome, cartella):
            return nome
    return DIZIONARI[0]


def _invia_json(cartella, nome):
    """Manda un file JSON; se c'e' solo la versione .gz la manda compressa (il browser la apre da solo)."""
    p = os.path.join(cartella, nome)
    if os.path.isfile(p):
        r = send_from_directory(cartella, nome, mimetype="application/json")
    elif os.path.isfile(p + ".gz"):
        r = send_from_directory(cartella, nome + ".gz", mimetype="application/json")
        r.headers["Content-Encoding"] = "gzip"
        r.headers["Vary"] = "Accept-Encoding"
    else:
        abort(404)
    r.headers["Cache-Control"] = "no-cache"
    return r


# ------------------------------------------------------------------------------------------
# Lingue: una cartella per lingua, visibile o no (lingue_unlis.json)
# ------------------------------------------------------------------------------------------
def _leggi_json(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def lingue(tutte=False):
    """Lingue nell'ordine di profili/lingue_segni.json (solo le visibili, se tutte=False).
    Ogni lingua: codice, nome, sigla, etichetta, bandiera, visible, cartella (sul disco), pronta."""
    prof = _leggi_json(os.path.join(QUI, "..", "profili", "lingue_segni.json"))
    imp = _leggi_json(os.path.join(QUI, "lingue_unlis.json"))
    codici = [k for k in prof if not k.startswith("_")] or ["lis"]
    codici += [k for k in imp if not k.startswith("_") and k not in codici]
    out = []
    for k in codici:
        p, u = prof.get(k) or {}, imp.get(k) or {}
        rel = u.get("cartella") or k
        cart = CFG["dati"] if rel in ("", ".", "dati") else os.path.join(CFG["dati"], rel)
        nome = p.get("nome") or k.upper()
        voce = {"codice": k, "nome": u.get("nome") or nome,
                "sigla": u.get("sigla") or p.get("sigla") or nome.split(" – ")[0],
                "etichetta": p.get("etichetta", ""),
                "bandiera": f"/static/bandiere/{p['paese']}.svg" if p.get("paese") else None,
                "visible": u.get("visible", False) is True,
                "cartella": cart, "pronta": any(_esiste(n, cart) for n in DIZIONARI)}
        if voce["visible"] or tutte:
            out.append(voce)
    return out


def _lingua(codice):
    for l in lingue(tutte=True):
        if l["codice"] == codice:
            return l
    abort(404)


def _config_pagina():
    tutte = request.args.get("tutte") is not None
    ll = []
    for l in lingue(tutte):
        base = f"/unlis/d/{l['codice']}/"
        v = {k: l[k] for k in ("codice", "nome", "sigla", "etichetta", "bandiera", "visible", "pronta")}
        v.update({"dizionario": base + _dizionario(l["cartella"]), "argomenti": base + "argomenti.json",
                  "esempi": base + "esempi_utente.json", "salva": f"/unlis/api/esempi?lingua={l['codice']}",
                  # stessa cartella = stessi esempi nel browser (LIS e LIS labiale)
                  "chiave": os.path.relpath(l["cartella"], CFG["dati"]).replace("\\", "/")})
        ll.append(v)
    online = _online()
    return {"lingue": ll, "online": online,
            # il dizionario con i video degli attori (dizionario_lis) e gli attori ci sono solo sul PC
            "dizionario_link": None if online else "/dizionario/",
            "attori_link": None if online else "/unlis/attori",
            "modelli": {"pose": _url_modello(MODELLI[0], MODELLI_WEB["pose"]),
                        "hand": _url_modello(MODELLI[1], MODELLI_WEB["hand"])}}


@bp.route("/")
def pagina():
    return render_template("unlis/index.html", modulo_attivo="unlis", unlis_config=_config_pagina())


@bp.route("/mobile")
def pagina_mobile():
    """Versione per telefono: si apre dal pulsante con la mano nell'app /mobile."""
    return render_template("unlis/mobile.html", unlis_config=_config_pagina())


# ------------------------------------------------------------------------------------------
# App installabile "unLIS" sul telefono, separata dall'app "LIS" (logo e nome suoi).
# La pagina /unlis/mobile ha il suo manifest: da Chrome "Installa app" crea l'icona unLIS.
# ------------------------------------------------------------------------------------------
MANIFEST = {
    "id": "/unlis/mobile",
    "name": "unLIS - dalla lingua dei segni alla frase",
    "short_name": "unLIS",
    "description": "Riprendi chi segna o carica un video: la unLIS scrive i segni riconosciuti.",
    "lang": "it",
    "start_url": "/unlis/mobile?app=unlis",
    "scope": "/unlis/",
    "display": "standalone",
    "orientation": "portrait",
    "background_color": "#FFFFFF",
    "theme_color": "#B1213A",
    "icons": [
        {"src": "/unlis/static/app/unlis-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/unlis/static/app/unlis-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "/unlis/static/app/unlis-192-maskable.png", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
        {"src": "/unlis/static/app/unlis-512-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}


@bp.get("/manifest.webmanifest")
def manifest():
    from flask import Response
    return Response(json.dumps(MANIFEST, ensure_ascii=False, indent=1), mimetype="application/manifest+json")


@bp.get("/api/lingue")
def api_lingue():
    tutte = request.args.get("tutte") is not None
    return jsonify([{k: v for k, v in l.items() if k != "cartella"} for l in lingue(tutte)])


@bp.get("/d/<codice>/<nome>")
def dati_lingua(codice, nome):
    if nome not in FILE_DATI:
        abort(404)
    return _invia_json(_lingua(codice)["cartella"], nome)


@bp.get("/dati/<nome>")
def dati(nome):
    """Dati della LIS (indirizzo di prima, lo usa anche la pagina degli attori)."""
    if nome not in FILE_DATI:
        abort(404)
    return _invia_json(CFG["dati"], nome)


@bp.get("/modelli/<nome>")
def modelli(nome):
    if nome not in MODELLI:
        abort(404)
    return send_from_directory(CFG["modelli"], nome, mimetype="application/octet-stream")


@bp.post("/api/esempi")
def salva_esempi():
    """Sostituisce salva_esempi.php: salva gli esempi registrati in <cartella della lingua>/esempi_utente.json.
    Online no: su Render i file si perdono a ogni riavvio e chiunque potrebbe sovrascriverli;
    la pagina li tiene nel browser (e si possono scaricare)."""
    if _online():
        return jsonify({"errore": "online gli esempi restano in questo browser"}), 403
    cartella = _lingua(request.args.get("lingua", "lis"))["cartella"]
    d = request.get_json(silent=True)
    if not isinstance(d, dict) or not isinstance(d.get("templates"), list):
        return jsonify({"errore": "dati non validi"}), 400
    if len(request.data) > 20_000_000:
        return jsonify({"errore": "troppo grande"}), 413
    p = os.path.join(cartella, "esempi_utente.json")
    os.makedirs(cartella, exist_ok=True)
    if os.path.isfile(p):
        try:
            os.replace(p, p + ".bak")
        except OSError:
            pass
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(p + ".tmp", p)
    return jsonify({"ok": True, "esempi": len(d["templates"])})


# ------------------------------------------------------------------------------------------
# Attori e banco di prova (/unlis/attori)
# ------------------------------------------------------------------------------------------
@bp.route("/attori")
def pagina_attori():
    cfg = {"dizionario": f"/unlis/dati/{_dizionario()}",
           "argomenti": "/unlis/dati/argomenti.json",
           "esempi": "/unlis/dati/esempi_utente.json",
           "attori": "/unlis/api/attori",
           "prove": "/unlis/api/prove",
           "vocabolario": "/unlis/api/vocabolario",
           "core": "/unlis/static/lis_core.js",
           "worker": "/unlis/static/prova_worker.js"}
    return render_template("unlis/attori.html", modulo_attivo="unlis", unlis_config=cfg)


def _cartella_video_attori():
    """Cartella dei video esportati dal dizionario_lis (contiene _indice.csv)."""
    try:
        import gestione                       # se c'e' la pagina Gestione tecnica, si usa la sua impostazione
        c = gestione.impostazioni().get("attori_video")
        if c:
            return c
    except Exception:
        pass
    try:
        import config
        return getattr(config, "UNLIS_ATTORI_VIDEO", None)
    except ImportError:
        return None


@bp.get("/api/attori")
def api_attori():
    """{nome del file senza estensione: attore} da _indice.csv di esporta_attori.py,
    e la RACCOLTA: quanti video ci sono nelle sorgenti e quanti sono gia' stati copiati per la unLIS."""
    import csv
    from collections import Counter
    cart = _cartella_video_attori()
    out = {"cartella": cart, "attori": {}, "raccolta": _raccolta()}
    copiati = Counter()
    p = os.path.join(cart, "_indice.csv") if cart else None
    if p and os.path.isfile(p):
        with open(p, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f, delimiter=";"):
                out["attori"][os.path.splitext(r.get("file", ""))[0]] = r.get("attore") or ""
                copiati[r.get("attore") or ""] += 1
    for r in out["raccolta"]:
        r["copiati"] = copiati.get(r["chiave"], 0)
    return jsonify(out)


def _conta_mp4(cartella):
    try:
        with os.scandir(cartella) as it:
            return sum(1 for e in it if e.name.lower().endswith(".mp4"))
    except OSError:
        return None


def _raccolta():
    """Dove sono i video: libreria base, ogni cartella degli attori, vecchie riprese non ancora spostate."""
    righe = []
    try:
        import gestione
        d = gestione.dove_cerco()
    except Exception:
        return righe
    if d["base"]:
        righe.append({"tipo": "libreria base (da cui nascono i JSON)", "nome": os.path.basename(d["base"]),
                      "chiave": "libreria LIS", "cartella": d["base"], "video": d["base_video"], "principale": True})
    for a in d["attori"]:
        righe.append({"tipo": "attore", "nome": a["nome"], "chiave": a["nome"], "cartella": a["cartella"],
                      "video": a["video"], "mostra": (a.get("info") or {}).get("nome")})
    try:
        import dizionario_lis as D
        if D.BASE_DIR is not None:
            n = sum(len(rr) for ws in D.registry_load().values() for rr in ws.values())
            if n:
                righe.append({"tipo": "vecchio dizionario_lis", "nome": "riprese non ancora spostate", "chiave": "_vecchie",
                              "cartella": str(D.RECORDINGS_DIR), "video": n, "vecchie": True})
    except ImportError:
        pass
    return righe


def _e_locale():
    try:
        import gestione
        return gestione.e_locale()
    except Exception:
        return request.remote_addr in ("127.0.0.1", "::1") and "Cf-Connecting-Ip" not in request.headers


@bp.post("/api/vocabolario")
def api_vocabolario():
    """Scrive (o aggiorna) un argomento in dati/argomenti.json: il vocabolario di riconoscimento."""
    if not _e_locale():
        return jsonify({"errore": "si puo' fare solo dal PC dove gira l'app"}), 403
    d = request.get_json(silent=True) or {}
    nome = str(d.get("nome") or "riconoscimento").strip()[:60]
    parole = [str(x) for x in d.get("parole") or [] if str(x).strip()]
    if not parole:
        return jsonify({"errore": "nessuna parola"}), 400
    p = os.path.join(CFG["dati"], "argomenti.json")
    arg = {}
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            arg = json.load(f)
        os.replace(p, p + ".bak")
    arg[nome] = sorted(set(parole))
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(arg, f, ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)
    return jsonify({"ok": True, "nome": nome, "parole": len(arg[nome])})


_INFO = {}


@bp.get("/api/info")
def info():
    """Riga mostrata nella pagina iniziale (il conteggio si rifa' solo se il file cambia)."""
    try:
        p = os.path.join(CFG["dati"], _dizionario())
        gz = not os.path.isfile(p)
        if gz:
            p += ".gz"
        chiave = (p, os.path.getmtime(p))
        if _INFO.get("chiave") != chiave:
            import gzip
            with (gzip.open(p, "rt", encoding="utf-8") if gz else open(p, encoding="utf-8")) as f:
                n = len({t.get("gloss") for t in json.load(f).get("templates", [])})
            _INFO.update(chiave=chiave, n=n)
        return jsonify({"riga": f"Dizionario di riconoscimento: {_INFO['n']} segni"})
    except Exception:
        return jsonify({"riga": ""})


def installa(app, comune=None, dati=None, modelli=None):
    if dati:
        CFG["dati"] = dati
    if modelli:
        CFG["modelli"] = modelli
    app.register_blueprint(bp)
    if comune:
        comune.registra_modulo(
            "unlis", "Segni → Frase", "/unlis/", "var(--c-giglio)",
            "Riprendi chi segna con la webcam o carica un video: le glosse riconosciute "
            "compaiono mentre la persona segna.",
            azione="Apri il riconoscimento", info="/unlis/api/info")
