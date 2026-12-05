"""
guida_lingue  -  Guida per l'utente ai profili delle lingue (profili/lingue_segni.json e
lingue_parlate.json): cosa vuol dire SOV/SVO, dove vanno negazione, domande, modali ...
La pagina /guida-lingue legge i file ogni volta: se li modifichi, la guida si aggiorna da sola.
Nella pagina Aiuto compare la sezione «Le lingue e le loro regole».

In app.py (dopo comune.installa(...)):
    import guida_lingue
    guida_lingue.installa(app)
"""
import json
import os

from flask import Blueprint, render_template

QUI = os.path.dirname(os.path.abspath(__file__))
bp = Blueprint("guida_lingue", __name__, template_folder="templates",
               static_folder="static", static_url_path="/guida-lingue/static")

# valori dei parametri in parole semplici
SIGNIFICATI = {
    "ordine": {"SOV": "Soggetto – Oggetto – Verbo", "SVO": "Soggetto – Verbo – Oggetto"},
    "negazione": {"fine": "in fondo alla frase", "prima_verbo": "prima del verbo", "dopo_verbo": "subito dopo il verbo"},
    "domanda": {"fine": "in fondo alla frase", "inizio": "all'inizio della frase"},
    "possessivo": {"dopo_nome": "dopo il nome (CASA MIO)", "prima_nome": "prima del nome (MIO CASA)"},
    "genitivo": {"possessore_prima": "prima chi possiede (MARCO LIBRO)", "possessore_dopo": "dopo chi possiede (LIBRO MARCO)"},
    "modali": {"dopo_verbo": "dopo il verbo (VENIRE POTERE)", "prima_verbo": "prima del verbo (POTERE VENIRE)"},
    "aggettivi": {"dopo_nome": "dopo il nome (CASA GRANDE)", "prima_nome": "prima del nome (GRANDE CASA)"},
    "alfabeto_manuale": {"una_mano": "con una mano", "due_mani": "con due mani"},
}
PREDEFINITI = {"ordine": "SOV", "negazione": "fine", "domanda": "fine", "possessivo": "dopo_nome",
               "genitivo": "possessore_prima", "modali": "dopo_verbo", "aggettivi": "dopo_nome"}


def _carica(nome):
    import profili
    with open(os.path.join(os.path.dirname(profili.__file__), nome), encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


def esempio(g):
    """«Domani io non posso mangiare la mela di Marco» secondo le regole della lingua (stesse regole
    dello strutturatore, con parole italiane per farsi capire)."""
    g = {**PREDEFINITI, **{k: v for k, v in (g or {}).items() if isinstance(v, str)}}
    oggetto = ["MARCO", "MELA"] if g["genitivo"] == "possessore_prima" else ["MELA", "MARCO"]
    prima, dopo, fine = [], [], []
    for parola, chiave in (("POTERE", "modali"), ("NON", "negazione")):
        pos = g[chiave]
        (prima if pos == "prima_verbo" else dopo if pos == "dopo_verbo" else fine).append(parola)
    predicato = prima + ["MANGIARE"] + dopo
    centro = ["IO"] + (oggetto + predicato if g["ordine"] == "SOV" else predicato + oggetto)
    frase = ["DOMANI"] + centro + fine
    domanda = (["DOVE", "TU", "ANDARE"] if g["domanda"] == "inizio" else ["TU", "ANDARE", "DOVE"])
    return {"frase": frase, "domanda": domanda}


MODULI_SPECIALI = {"arabo": "arabo.py", "giapponese": "giapponese.py", "unidecode": "traslitterazione.py",
                   "caratteri": "caratteri_cinesi.py", "hangul": "coreano.py"}


def modulo_speciale(p):
    """Come in strutturatore.struttura(): queste lingue usano un modulo proprio che lascia i segni
    nell'ordine della frase scritta (le regole di «grammatica» non vengono applicate)."""
    t = p.get("traslitterazione") or {}
    for chiave in (t.get("ricerca"), t.get("sistema")):
        if chiave in MODULI_SPECIALI:
            return MODULI_SPECIALI[chiave]
    return None


@bp.get("/guida-lingue")
def pagina():
    segni, parlate = _carica("lingue_segni.json"), _carica("lingue_parlate.json")
    righe = []
    for codice, p in segni.items():
        g = p.get("grammatica") or {}
        val = {k: g.get(k) for k in PREDEFINITI}
        righe.append({"codice": codice, "nome": p.get("nome", codice), "paese": p.get("paese"),
                      "abilitata": p.get("abilitata", True), "motivo": p.get("motivo_non_disponibile", ""),
                      "lingua_scritta": p.get("lingua_scritta"),
                      "nome_scritta": p.get("nome_lingua_scritta") or parlate.get(p.get("lingua_scritta"), {}).get("nome", ""),
                      "g": val, "alfabeto": g.get("alfabeto_manuale"),
                      "da_verificare": g.get("da_verificare", True), "fonte": g.get("fonte", ""),
                      "traslitterazione": p.get("traslitterazione"), "esempio": esempio(g),
                      "fonte_video": p.get("fonte_video", ""), "speciale": modulo_speciale(p),
                      "ha_regole": any(g.get(k) for k in PREDEFINITI)})
    parl = []
    for codice, p in parlate.items():
        parl.append({"codice": codice, "nome": p.get("nome", codice), "bandiera": p.get("bandiera"),
                     "spacy": p.get("spacy"), "voce": p.get("voce"), "rtl": p.get("rtl"),
                     "modali": p.get("modali") or [], "causativi": p.get("causativi") or [],
                     "ausiliari": p.get("ausiliari") or [], "negazioni": p.get("negazioni") or [],
                     "progressivo": p.get("progressivo"), "perifrasi": p.get("perifrasi_modali") or {},
                     "futuro": p.get("futuro_perifrastico") or {}, "aus_futuro": p.get("ausiliari_futuro") or [],
                     "marcatori": ((p.get("strutturatore") or {}).get("marcatore_passato"),
                                   (p.get("strutturatore") or {}).get("marcatore_futuro"))})
    return render_template("guida_lingue/pagina.html", modulo_attivo="aiuto", segni=righe, parlate=parl,
                           S=SIGNIFICATI, D=PREDEFINITI)


def installa(app):
    app.register_blueprint(bp)
    import comune
    originale = comune._sezioni_aiuto

    def sezioni_con_guida(a):
        s = originale(a)
        if not any(x.get("chiave") == "guida_lingue" for x in s):
            s.append({"chiave": "guida_lingue", "titolo": "Le lingue e le loro regole", "url": "/guida-lingue",
                      "colore": "#2E7D6B", "azione": "Apri la guida delle lingue",
                      "descrizione": "SOV, SVO, negazione, modali… spiegati",
                      "template": "guida_lingue/aiuto.html"})
        return s

    comune._sezioni_aiuto = sezioni_con_guida
    print("[guida_lingue] guida delle lingue: /guida-lingue")
