"""
App LIS: frase italiana (scritta o dettata al microfono) -> LIS -> avatar che segna.

    microfono/testo -> chunker (proposizioni) -> tokenizer (segni) -> strutturatore (ordine LIS)
                    -> playlist -> avatar (three-vrm) con espressioni del viso

Avvio:  python app.py      poi apri  http://localhost:5000   (microfono: Chrome o Edge)
Configurazione: config.py
"""
import json
import os


from flask import Flask, render_template, jsonify, request, send_from_directory, abort

import config
import profili
import chunker
import traduttore
import vrma_online

app = Flask(__name__)


# nomi mostrati nel menu; un file non elencato qui prende il nome dal file (sfondo_mio_ufficio.png -> "Mio ufficio")
NOMI_SFONDI = {"finestra_piccola.png": "Sfondo predefinito", "finestra_grande.png": "Finestra Grande"}


@app.context_processor
def elenco_sfondi():
    """Tutte le immagini di static/sfondi/, per il menu "Applica il tuo Sfondo"."""
    cart = os.path.join(app.static_folder, "sfondi")
    files = [f for f in os.listdir(cart)
             if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))] if os.path.isdir(cart) else []
    files.sort(key=lambda f: (f != "finestra_piccola.png", f.lower()))

    def nome(f):
        n = os.path.splitext(f)[0]
        if n.lower().startswith("sfondo_"):
            n = n[7:]
        return NOMI_SFONDI.get(f) or n.replace("_", " ").capitalize()

    return {"sfondi": [(f, nome(f)) for f in files]}


@app.before_request
def cambio_lingua_online():
    """Online (512 MB): se si chiede una lingua dei segni non ancora caricata e la memoria e' gia'
    occupata da un'altra, il processo si riavvia pulito e il browser ripete da solo la stessa
    richiesta (codice 307) al processo nuovo. Cosi' il server non supera mai la memoria."""
    if not vrma_online.attivo() or request.method != "POST" \
            or request.path not in ("/api/traduci", "/api/chunk_traduci"):
        return None
    d = request.get_json(silent=True) or {}
    lingua = (d.get("a") if request.path == "/api/chunk_traduci" else d.get("lingua_segni")) or "lis"
    lingua = lingua_dizionario(lingua)     # lis_ch usa il dizionario della LIS: niente riavvio
    if lingua in DIZIONARI or not DIZIONARI or vrma_online.memoria_mb() < getattr(config, "MEMORIA_CAMBIO_MB", 230):
        return None
    import signal
    from flask import redirect
    print(f"[memoria] cambio lingua -> {lingua}: {vrma_online.memoria_mb()} MB occupati, riavvio del processo")
    os.kill(os.getpid(), signal.SIGTERM)          # gunicorn: finisce questa risposta e riparte pulito
    r = redirect(request.full_path.rstrip("?"), code=307)
    r.headers["Connection"] = "close"
    return r


@app.get("/static/vrma/<path:percorso>")
def vrma_remota(percorso):
    """Online: /static/vrma/<lingua>/<segno>.vrma -> il file su Hugging Face.
    Sul PC questa funzione manda il file dalla cartella static/vrma come prima."""
    parti = percorso.split("/", 1)
    if not vrma_online.attivo():
        if len(parti) == 2 and parti[1].endswith(".vrma") \
                and not os.path.exists(os.path.join(config.VRMA_DIR, parti[0], parti[1])):
            ripiego = lingua_ripiego(parti[0])      # es. lis_ch -> segno della LIS normale
            if ripiego:
                cart, _ = cartella_vrma(ripiego)
                if os.path.exists(os.path.join(cart, parti[1])):
                    return send_from_directory(cart, parti[1])
        return send_from_directory(config.VRMA_DIR, percorso)
    if len(parti) != 2 or not parti[1] or "/" in parti[1]:
        abort(404)
    lingua = parti[0]
    if parti[1].endswith(".vrma") and parti[1][:-5] not in vrma_online.elenco(lingua):
        ripiego = lingua_ripiego(lingua)            # es. lis_ch -> segno della LIS normale
        if ripiego and parti[1][:-5] in vrma_online.elenco(ripiego):
            lingua = ripiego
    url = vrma_online.indirizzo(lingua, parti[1])
    if not url:
        abort(404)
    from flask import redirect
    r = redirect(url, code=302)
    r.headers["Cache-Control"] = "public, max-age=86400"
    return r

from estensioni_csl_jsl import installa as _installa_csl_jsl
_installa_csl_jsl(app)

# app cellulare

import mimetypes
mimetypes.add_type("application/vnd.android.package-archive", ".apk")

# un dizionario per ogni lingua dei segni, caricato la prima volta che serve (ognuno dal SUO database)
DIZIONARI = {}


def lingua_dizionario(lingua_segni):
    """Di quale lingua dei segni si usa il dizionario. Di solito la stessa; "dizionario_di" in
    profili/lingue_segni.json lo cambia: lis_ch (italiano labiale) usa quello della LIS
    (stesse glosse), ma le animazioni sono le sue (static/vrma/lis_ch)."""
    try:
        return profili.segni(lingua_segni).get("dizionario_di") or lingua_segni
    except Exception:
        return lingua_segni


def dizionario(lingua_segni="lis"):
    if lingua_segni not in DIZIONARI:
        from dizionario import Dizionario
        # online la memoria e' poca: si tengono solo gli ultimi config.MAX_IN_MEMORIA dizionari
        if len(DIZIONARI) >= getattr(config, "MAX_IN_MEMORIA", 100):
            while len(DIZIONARI) >= getattr(config, "MAX_IN_MEMORIA", 100):
                DIZIONARI.pop(next(iter(DIZIONARI)))
            vrma_online.libera_memoria()
        DIZIONARI[lingua_segni] = Dizionario(lingua_segni=lingua_segni)
    else:
        DIZIONARI[lingua_segni] = DIZIONARI.pop(lingua_segni)   # ora e' il piu' recente
    d = DIZIONARI[lingua_segni]
    # il modello spaCy della lingua puo' essere stato tolto dalla memoria: si rimettono le multiparola
    if not d.traslitterata and d.lingua not in chunker.MULTIPAROLA:
        d.carica()
    return d


DIZ = None
if config.MOTORE == "lis":
    import strutturatore
    try:
        if not vrma_online.attivo():   # online si carica alla prima traduzione (meno memoria se si usa un'altra lingua)
            DIZ = dizionario("lis")
    except Exception as e:   # la pagina /traduttore funziona anche senza database
        print("ATTENZIONE: dizionario LIS non caricato (database spento?):", e)
else:
    import lis_translate


def cartella_vrma(lingua_segni):
    """Animazioni .vrma di ogni lingua: static/vrma/<codice>/ ; per la LIS anche static/vrma/ (come prima)."""
    if vrma_online.attivo():     # online: sempre <codice>/ (i file sono su Hugging Face)
        return os.path.join(config.VRMA_DIR, lingua_segni), f"{lingua_segni}/"
    sotto = os.path.join(config.VRMA_DIR, lingua_segni)
    if os.path.isdir(sotto) or lingua_segni != "lis":
        return sotto, f"{lingua_segni}/"
    return config.VRMA_DIR, ""


def lingua_ripiego(lingua_segni):
    """"ripiego" in profili/lingue_segni.json: se un segno manca in questa lingua si usa quello
    di un'altra (lis_ch, italiano labiale -> LIS normale)."""
    try:
        return profili.segni(lingua_segni).get("ripiego")
    except Exception:
        return None


def _vrma_esiste(codice, lingua_segni="lis"):
    ripiego = lingua_ripiego(lingua_segni)
    if ripiego and ripiego != lingua_segni and _vrma_esiste(codice, ripiego):
        return True
    if vrma_online.attivo():
        return bool(codice) and codice in vrma_online.elenco(lingua_segni)
    cart, _ = cartella_vrma(lingua_segni)
    return bool(codice) and os.path.exists(os.path.join(cart, codice + ".vrma"))


def _traduci_segni(testo, lingua_segni="lis"):
    r = strutturatore.struttura(testo, dizionario(lingua_dizionario(lingua_segni)), lingua_segni=lingua_segni)
    _, url = cartella_vrma(lingua_segni)
    sequenza = []
    for n in r["playlist"]:
        tipo = {"DATTILOLOGIA": "dattilologia", "NON_TROVATO": "mancante"}.get(n["tipo"], "segno")
        file = n["codice"] if _vrma_esiste(n["codice"], lingua_segni) else None
        senza_animazione = file is None and tipo != "mancante"
        if senza_animazione:
            tipo = "mancante"   # segno nel DB ma animazione .vrma non ancora generata
        sequenza.append({"glossa": n["glossa"], "file": file, "parola": n["parola"], "tipo": tipo,
                         "senza_animazione": senza_animazione,
                         "velocita": n["velocita"], "espressione": n["espressione"], "testa": n["testa"],
                         "proposizione": n["proposizione"], "categoria": n["categoria"]})
    return {"testo": testo, "lingua_segni": lingua_segni, "cartella_vrma": url,
            "glosse": r["glosse"], "tipo_frase": r["tipo_frase"], "negativa": r["negativa"],
            "sequenza": sequenza, "mancanti": r["mancanti"],
            "senza_animazione": [v["glossa"] for v in sequenza if v["senza_animazione"]]}


def _traduci_lis(testo):
    return _traduci_segni(testo, "lis")


REMOTO = "(hugging face)"     # "cartella" finta degli avatar che stanno su Hugging Face
_AVATAR_REMOTI = None
_AVATAR_REMOTI_ERRORE = 0.0          # quando l'elenco non si e' potuto leggere: si riprova dopo 5 minuti


def avatar_remoti():
    """Online: i .vrm caricati su Hugging Face nella cartella config.AVATAR_HF_CARTELLA del dataset
    (si chiede l'elenco a Hugging Face una volta sola). Sul PC: nessuno."""
    global _AVATAR_REMOTI, _AVATAR_REMOTI_ERRORE
    import time
    if _AVATAR_REMOTI is None and time.time() - _AVATAR_REMOTI_ERRORE > 300:
        _AVATAR_REMOTI = []
        repo = getattr(config, "AVATAR_HF_REPO", "")
        if vrma_online.attivo() and repo:
            import urllib.request
            cart = getattr(config, "AVATAR_HF_CARTELLA", "avatar")
            url = f"https://huggingface.co/api/datasets/{repo}/tree/main/{cart}"
            try:
                with urllib.request.urlopen(url, timeout=15) as r:
                    voci = json.loads(r.read().decode("utf-8"))
                _AVATAR_REMOTI = sorted(os.path.basename(v["path"]) for v in voci
                                        if v.get("type") == "file" and v["path"].lower().endswith(".vrm"))
                print(f"[avatar] su Hugging Face: {', '.join(_AVATAR_REMOTI) or 'nessuno'}")
            except Exception as e:
                print(f"[avatar] elenco Hugging Face non letto ({e}): riprovo fra 5 minuti")
                _AVATAR_REMOTI, _AVATAR_REMOTI_ERRORE = None, time.time()
    return _AVATAR_REMOTI or []


def elenco_avatar():
    """Tutti i .vrm delle cartelle config.AVATAR_DIRS: {nome file: cartella} (il primo trovato vince).
    Online si aggiungono quelli su Hugging Face (cartella REMOTO)."""
    trovati = {}
    for cart in getattr(config, "AVATAR_DIRS", [os.path.join(config.BASE, "static", "avatar")]):
        if os.path.isdir(cart):
            for f in sorted(os.listdir(cart)):
                if f.lower().endswith(".vrm") and f not in trovati:
                    trovati[f] = cart
    for f in avatar_remoti():
        trovati.setdefault(f, REMOTO)
    return trovati


IMMAGINI = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".bmp", ".jfif")
# cartelle delle immagini degli avatar: <nome avatar>.png (o .jpg/.webp ...). Si salva nella prima.
AVATAR_IMG_DIRS = getattr(config, "AVATAR_IMG_DIRS", [os.path.join(config.BASE, "static", "avatar_img")])
AVATAR_IMG_DIR = AVATAR_IMG_DIRS[0]


def _cerca_immagine(cart, base):
    """Il file immagine <base>.png/.jpg/.webp in 'cart', senza badare a maiuscole/minuscole."""
    if not os.path.isdir(cart):
        return None
    for f in sorted(os.listdir(cart)):
        b, est = os.path.splitext(f)
        if b.lower() == base.lower() and est.lower() in IMMAGINI:
            return f
    return None


def immagine_avatar(nome, cart):
    """Immagine dell'avatar: prima in static/avatar_img/, poi accanto al .vrm. Restituisce (cartella, file)."""
    base = os.path.splitext(nome)[0]
    for c in (*AVATAR_IMG_DIRS, cart):
        f = _cerca_immagine(c, base)
        if f:
            return c, f
    return None


def miniatura_vrm(percorso):
    """La miniatura salvata DENTRO il .vrm (VRM 0.x: meta.texture, VRM 1.0: meta.thumbnailImage), se c'e'."""
    import struct
    try:
        with open(percorso, "rb") as f:
            testa = f.read(20)
            if testa[:4] != b"glTF":
                return None
            lung_json = struct.unpack("<I", testa[12:16])[0]
            gltf = json.loads(f.read(lung_json))
            ext = gltf.get("extensions", {})
            img = None
            if "VRMC_vrm" in ext:
                img = ext["VRMC_vrm"].get("meta", {}).get("thumbnailImage")
            elif "VRM" in ext:
                tex = ext["VRM"].get("meta", {}).get("texture")
                if tex is not None and tex >= 0:
                    img = gltf["textures"][tex].get("source")
            if img is None:
                return None
            immagine = gltf["images"][img]
            bv = gltf["bufferViews"][immagine["bufferView"]]
            inizio_bin = 20 + lung_json + 8          # header + chunk JSON + intestazione chunk BIN
            f.seek(inizio_bin + bv.get("byteOffset", 0))
            return f.read(bv["byteLength"]), immagine.get("mimeType", "image/png")
    except Exception:
        return None


@app.get("/api/avatar")
def api_avatar():
    tutti = elenco_avatar()
    predefinito = os.path.basename(config.AVATAR_FILE)
    if predefinito not in tutti and tutti:
        predefinito = next(iter(tutti))
    elenco = []
    for f, cart in tutti.items():
        img = immagine_avatar(f, cart)
        if img:
            url = f"/avatar_img/{f}?v={int(os.path.getmtime(os.path.join(*img)))}"
        elif cart != REMOTO and miniatura_vrm(os.path.join(cart, f)):
            url = f"/avatar_img/{f}"
        else:
            url = None                     # la pagina la crea da sola la prima volta che usi l'avatar
        elenco.append({"file": f, "nome": os.path.splitext(f)[0], "immagine": url})
    # immagini in static/avatar_img/ senza il .vrm corrispondente: si mostrano, ma non si possono scegliere
    con_vrm = {os.path.splitext(f)[0].lower() for f in tutti}
    trovate = {}
    for cart_img in AVATAR_IMG_DIRS:
        if not os.path.isdir(cart_img):
            continue
        trovate[os.path.normpath(cart_img)] = sorted(os.listdir(cart_img))
        for img in sorted(os.listdir(cart_img)):
            base, est = os.path.splitext(img)
            if est.lower() in IMMAGINI and base.lower() not in con_vrm:
                con_vrm.add(base.lower())
                elenco.append({"file": None, "nome": base, "immagine": f"/immagine_sola/{img}",
                               "manca_vrm": base + ".vrm"})
    return jsonify({"avatar": elenco, "predefinito": predefinito,
                    "cartelle_vrm": [os.path.normpath(c) for c in getattr(config, "AVATAR_DIRS", [])],
                    "cartelle_immagini": [os.path.normpath(c) for c in AVATAR_IMG_DIRS],
                    "file_nelle_cartelle_immagini": trovate})


@app.get("/immagine_sola/<nome>")
def immagine_sola(nome):
    for c in AVATAR_IMG_DIRS:
        if os.path.isfile(os.path.join(c, nome)):
            return send_from_directory(c, nome)
    abort(404)


@app.get("/avatar/<nome>")
def file_avatar(nome):
    cart = elenco_avatar().get(nome)
    if not cart:
        abort(404)
    if cart == REMOTO:                  # il file e' su Hugging Face: il browser lo scarica da li'
        from urllib.parse import quote
        from flask import redirect
        return redirect(f"https://huggingface.co/datasets/{config.AVATAR_HF_REPO}/resolve/main/"
                        f"{getattr(config, 'AVATAR_HF_CARTELLA', 'avatar')}/{quote(nome)}", 302)
    return send_from_directory(cart, nome, mimetype="model/gltf-binary")


@app.get("/avatar_img/<nome>")
def immagine_di_avatar(nome):
    cart = elenco_avatar().get(nome)
    if not cart:
        abort(404)
    img = immagine_avatar(nome, cart)
    if img:
        return send_from_directory(*img)
    m = miniatura_vrm(os.path.join(cart, nome)) if cart != REMOTO else None
    if not m:
        abort(404)
    from flask import Response
    return Response(m[0], mimetype=m[1])


@app.post("/api/avatar/miniatura")
def salva_miniatura():
    """La pagina manda una foto del viso dell'avatar (PNG): la salva in static/avatar_img/<nome>.png"""
    import base64
    d = request.get_json(silent=True) or {}
    nome, dati = d.get("file", ""), d.get("png", "")
    cart = elenco_avatar().get(nome)
    if not cart or not dati.startswith("data:image/png;base64,"):
        return jsonify({"errore": "dati non validi"}), 400
    png = base64.b64decode(dati.split(",", 1)[1])
    if not png.startswith(b"\x89PNG") or len(png) > 2_000_000:
        return jsonify({"errore": "immagine non valida"}), 400
    if immagine_avatar(nome, cart):
        return jsonify({"ok": True, "gia_presente": True})
    os.makedirs(AVATAR_IMG_DIR, exist_ok=True)
    with open(os.path.join(AVATAR_IMG_DIR, os.path.splitext(nome)[0] + ".png"), "wb") as f:
        f.write(png)
    return jsonify({"ok": True})


def index():
    return render_template("index.html", avatar=config.AVATAR_FILE, modulo_attivo="lis",
                           lingua_interfaccia=getattr(config, "LINGUA_INTERFACCIA", "auto"))


@app.get("/v2")
def index_v2():
    """Secondo aspetto del traduttore: titolo al centro, "TRADUCI IN :" sotto la frase."""
    return render_template("index_v2.html", avatar=config.AVATAR_FILE, modulo_attivo="lis",
                           lingua_interfaccia=getattr(config, "LINGUA_INTERFACCIA", "auto"))


@app.get("/api/info_portale")
def info_portale():
    """Riga mostrata nella pagina iniziale sotto "Frase -> Segni"."""
    try:
        segni = [k for k, v in profili.LINGUE_SEGNI.items() if _disponibilita(k, v)["disponibile"]]
        altre = len([k for k in segni if k != "lis" and not profili.LINGUE_SEGNI[k].get("dizionario_di")])
        riga = "Lingua dei segni italiana" + (f" e altre {altre} lingue dei segni" if altre else "")
        return jsonify({"riga": riga + "."})
    except Exception:
        return jsonify({"riga": ""})


@app.post("/api/traduci")
def api_traduci():
    d = request.get_json(silent=True) or {}
    testo, lingua_segni = d.get("testo", "").strip(), d.get("lingua_segni") or "lis"
    da = d.get("da")              # lingua in cui l'utente ha scritto/parlato (se diversa: si traduce prima)
    if not testo:
        return jsonify({"errore": "testo vuoto"}), 400
    if config.MOTORE == "lis":
        try:
            scritta = profili.segni(lingua_segni)["lingua_scritta"]
            if da and da != scritta:
                trad = traduttore.traduci(testo, [testo], da, scritta)
                if trad["errore"] or not trad["frase"]:
                    return jsonify({"errore_traduzione": trad["errore"] or "traduzione vuota",
                                    "motore": trad["motore"]})
                r = _traduci_segni(trad["frase"], lingua_segni)
                r["testo_tradotto"], r["testo_originale"] = trad["frase"], testo
                return jsonify(r)
            return jsonify(_traduci_segni(testo, lingua_segni))
        except Exception as e:
            return jsonify({"errore": f"{type(e).__name__}: {e}"}), 500
    return jsonify(lis_translate.traduci(testo))


# ------------------------------------------------------------------------------------------
# Pagina multilingue: lingua di partenza (SX) -> lingua dei segni di arrivo (DX)
# Passo 1: chunker nella lingua di partenza + traduzione nella lingua scritta di arrivo
# ------------------------------------------------------------------------------------------
@app.route("/traduttore")
def pagina_traduttore():
    return render_template("traduttore.html")


def _db_esiste(nome):
    """True se il database della lingua esiste (None se MySQL non risponde)."""
    try:
        import crea_database
        return crea_database.esiste(nome)
    except BaseException:
        return None


def _ha_animazioni(codice):
    if vrma_online.attivo():
        return bool(vrma_online.elenco(codice))
    cart, _ = cartella_vrma(codice)
    if not os.path.isdir(cart):
        return False
    with os.scandir(cart) as it:
        return any(e.name.endswith(".vrma") for e in it)


def _disponibilita(codice, prof):
    """Una lingua e' disponibile se ha il database E almeno un'animazione .vrma."""
    db = _db_esiste(prof.get("database", codice))
    anim = _ha_animazioni(codice)
    motivo = codice_motivo = None
    if db is False:
        motivo, codice_motivo = "il database non e' ancora stato creato", "database"
    elif not anim:
        motivo, codice_motivo = "le animazioni (.vrma) non sono ancora state create", "animazioni"
    return {"disponibile": motivo is None, "motivo": motivo, "codice_motivo": codice_motivo,
            "database": db, "animazioni": anim}


@app.get("/api/lingue")
def api_lingue():
    return jsonify({
        "parlate": [{"codice": k, "nome": v["nome"], "voce": v["voce"], "rtl": bool(v.get("rtl")),
                     "analisi": bool(v.get("spacy")),
                     "bandiera": f"/static/bandiere/{v['bandiera']}.svg" if v.get("bandiera") else None}
                    for k, v in profili.LINGUE_PARLATE.items()],
        "segni": [{"codice": k, "nome": v["nome"], "lingua_scritta": v["lingua_scritta"],
                   "nome_lingua_scritta": profili.nome_lingua_scritta(v),
                   "da_verificare": v["grammatica"].get("da_verificare", True),
                   "sigla": v.get("sigla") or v["nome"].split(" – ")[0], "paese": v.get("paese", ""),
                   "etichetta": v.get("etichetta", ""),
                   "bandiera": f"/static/bandiere/{v['paese']}.svg" if v.get("paese") else None,
                   **_disponibilita(k, v)}
                  for k, v in profili.LINGUE_SEGNI.items()],
        "motore_traduzione": getattr(config, "TRADUTTORE", "gemini"),
    })


def _riassunto(r):
    return [{"id": p["id"], "testo": p["testo"], "ruolo": p["ruolo"], "dipende_da": p["dipende_da"],
             "connettivo": p["connettivo"], "nucleo": p["nucleo"], "tempo": p["tempo"],
             "soggetto": p["soggetto"], "negativa": p["negativa"]} for p in r["proposizioni"]]


@app.post("/api/chunk_traduci")
def api_chunk_traduci():
    d = request.get_json(silent=True) or {}
    testo, da, a = (d.get("testo") or "").strip(), d.get("da", "it"), d.get("a", "lis")
    if not testo:
        return jsonify({"errore": "testo vuoto"}), 400
    try:
        scritta = profili.segni(a)["lingua_scritta"]
        # online (poca memoria) la frase di partenza non si analizza con un SECONDO modello spaCy:
        # resta una proposizione sola; la traduzione e i segni non cambiano
        orig = _dividi(testo, da, intera=vrma_online.attivo() and da != scritta)
        trad = traduttore.traduci(testo, [p["testo"] for p in orig["proposizioni"]], da, scritta,
                                  d.get("motore") or None)
        dest = None
        # analisi grammaticale della frase tradotta: solo per le lingue con un modello spaCy
        # (coreano, giapponese, cinese, arabo, urdu non ce l'hanno: niente messaggio d'errore)
        if trad["frase"] and not trad["errore"] and profili.parlata(scritta).get("spacy"):
            try:
                dest = chunker.dividi(trad["frase"], scritta)
            except Exception as e:      # modello spaCy della lingua di arrivo non installato
                dest = {"errore": str(e)}
        return jsonify({
            "da": da, "a": a, "lingua_scritta": scritta,
            "originale": {"testo": testo, "interrogativa": orig["interrogativa"], "proposizioni": _riassunto(orig)},
            "traduzione": trad,
            "analisi_arrivo": None if not dest else (dest if "errore" in dest else
                                                     {"testo": dest["testo"], "proposizioni": _riassunto(dest)}),
            "segni": _segni_o_errore(trad["frase"], a) if trad["frase"] and not trad["errore"] else None,
        })
    except Exception as e:
        return jsonify({"errore": f"{type(e).__name__}: {e}"}), 500


def _dividi(testo, lingua, intera=False):
    """Proposizioni della frase. Per le lingue senza modello spaCy (arabo, urdu) la frase resta intera."""
    if profili.parlata(lingua).get("spacy") and not intera:
        return chunker.dividi(testo, lingua)
    return {"interrogativa": testo.rstrip().endswith(("?", "؟")),
            "proposizioni": [{"id": 1, "testo": testo, "ruolo": "principale", "dipende_da": None, "connettivo": None,
                              "nucleo": None, "tempo": None, "soggetto": None, "negativa": False}]}


def _segni_o_errore(frase, lingua_segni):
    """Glosse nella lingua dei segni di arrivo (dal SUO database)."""
    try:
        return _traduci_segni(frase, lingua_segni)
    except Exception as e:
        return {"errore": f"dizionario {lingua_segni.upper()} non disponibile: {type(e).__name__}: {e}"}


@app.get("/api/stato")
def api_stato():
    """Per verificare l'installazione: database e animazioni di ogni lingua dei segni."""
    import crea_database
    out = []
    for codice, prof in profili.LINGUE_SEGNI.items():
        db = prof.get("database", codice)
        voce = {"codice": codice, "nome": prof["nome"], "database": db}
        try:
            voce["database_esiste"] = crea_database.esiste(db)
            if voce["database_esiste"] and vrma_online.attivo():
                righe = vrma_online.leggi_dizionario(db)
                voce["segni"] = righe.get("segni")
                voce["lemmi"] = len({r["lemma_id"] for r in righe["righe"]})
                voce["lettere"] = len({r["segno_id"] for r in righe["righe"] if r["classe"] == "lettera"})
            elif voce["database_esiste"]:
                import pymysql
                con = crea_database._connetti(db)
                with con.cursor() as cur:
                    cur.execute("SELECT segni, lemmi, lettere FROM v_riepilogo")
                    voce["segni"], voce["lemmi"], voce["lettere"] = cur.fetchone()
                con.close()
        except SystemExit as e:
            voce["errore"] = str(e)
        except Exception as e:
            voce["errore"] = f"{type(e).__name__}: {e}"
        cart, _ = cartella_vrma(codice)
        voce["cartella_vrma"] = cart
        if vrma_online.attivo():
            voce["cartella_vrma"] = vrma_online.indirizzo_base(codice) + f"/{codice}/"
            voce["vrma"] = len(vrma_online.elenco(codice))
        else:
            voce["vrma"] = len([f for f in os.listdir(cart) if f.endswith(".vrma")]) if os.path.isdir(cart) else 0
        out.append(voce)
    return jsonify(out)


@app.route("/stato")
def pagina_stato():
    return render_template("stato.html")


@app.post("/api/ricarica")
def api_ricarica():
    """Da chiamare dopo aver modificato il database o aggiunto nuove .vrma."""
    if vrma_online.attivo():   # online i dati cambiano solo ricaricandoli su GitHub (Render riparte da solo)
        return jsonify({"errore": "non disponibile online"}), 403
    vrma_online.ricarica_elenchi()
    if config.MOTORE == "lis":
        for d in DIZIONARI.values():
            d.carica()
        return jsonify({k: len(d.voci) for k, d in DIZIONARI.items()})
    lis_translate.DIZ.carica()
    return jsonify({"voci": len(lis_translate.DIZ.voci)})


# ------------------------------------------------------------------------------------------
# MODULI: parti comuni, Segni -> Frase (unLIS) e pagina iniziale.
# Ogni modulo e' una cartella a se': se non c'e', l'app funziona come prima.
#   - senza "portale": l'indirizzo "/" apre direttamente il traduttore LIS
#   - senza "unlis":   la barra in alto mostra solo il traduttore LIS
# ------------------------------------------------------------------------------------------
import comune
comune.installa(app, nome=getattr(config, "SUITE_NOME", None))
comune.registra_modulo(
    "lis", "Frase → Segni", "/lis", "var(--c-arno)",
    "Scrivi o detta una frase: l'avatar la traduce e la segna in LIS "
    "e nelle altre lingue dei segni.",
    azione="Apri il traduttore", info="/api/info_portale")
app.add_url_rule("/lis", "index", index)

try:
    import unlis
    unlis.installa(app, comune, dati=getattr(config, "UNLIS_DATI", None),
                   modelli=getattr(config, "UNLIS_MODELLI", None))
except ImportError:
    unlis = None

try:
    import portale
    if len(comune.MODULI) > 1:
        portale.installa(app)
    else:
        portale = None
except ImportError:
    portale = None
if portale is None:
    app.add_url_rule("/", "index_radice", index)


import mobile
mobile.installa(app)

# il sito si puo' installare come app sul telefono (manifest + service worker)
import pwa
pwa.installa(app)

if not vrma_online.attivo():
    # solo sul PC: il cartello "database spento" e la gestione tecnica (avvia i .bat, MySQL, tunnel)
    import controllo_database
    controllo_database.installa(app)

    import gestione
    gestione.installa(app)

try:
    import dizionario_lis               # la cartella dizionario_lis c'e' solo sul PC
    if not vrma_online.attivo():
        dizionario_lis.installa(app, comune)
except ImportError:
    dizionario_lis = None

import guida_lingue
guida_lingue.installa(app)

import app_android
app_android.installa(app)

@app.get("/api/salute")
def api_salute():
    """Per l'app Android: risponde se app.py e' attivo e se MySQL risponde."""
    mysql, errore = False, None
    if vrma_online.attivo():            # online non c'e' MySQL: il dizionario e' nei file dati_online
        return jsonify(app=True, mysql=True, online=True, errore=None)
    try:
        import crea_database
        con = crea_database._connetti()
        con.ping()
        con.close()
        mysql = True
    except BaseException as e:
        errore = str(e).strip() or type(e).__name__
    return jsonify(app=True, mysql=mysql, errore=errore)


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5010)),
        debug=True,
        use_reloader=False
    )
