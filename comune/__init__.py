"""
comune  -  parti condivise dei moduli (Frase -> Segni, Segni -> Frase, portale).

Contiene SOLO l'aspetto comune e la navigazione:
  - static/comune.css             colori, carattere, barra in alto (variabili --c-*)
  - templates/comune/barra.html   la barra con il marchio, i moduli installati e "Aiuto"
  - templates/comune/aiuto.html   la pagina /aiuto (anche /help)

Ogni modulo si registra con registra_modulo(); la barra mostra solo i moduli presenti.
Cosi' ogni prodotto funziona anche da solo: se venduto separatamente, si consegna
il modulo + questa cartella 'comune' (che non dipende da nient'altro).

AIUTO: la pagina /aiuto raccoglie una sezione per ogni modulo installato. La sezione
di un modulo e' il template "<chiave>/aiuto.html" (es. lis/aiuto.html, unlis/aiuto.html),
cercato automaticamente: un modulo senza quel file semplicemente non ha la sua sezione.
"""
from flask import Blueprint, render_template
from jinja2 import TemplateNotFound

bp = Blueprint("comune", __name__, static_folder="static", static_url_path="/comune/static",
               template_folder="templates")

# chiave -> {"titolo", "url", "colore", "descrizione"}  (in ordine di registrazione)
MODULI = {}

# Nome mostrato nella barra e nella pagina iniziale: si cambia da config.py con SUITE_NOME
SUITE = {"nome": "Segni", "portale": None}


def registra_modulo(chiave, titolo, url, colore, descrizione="", azione="Apri", info=None, interno=False):
    """info: indirizzo facoltativo che risponde {"riga": "..."} (mostrata sotto la descrizione).
    interno=True: strumento di lavoro (es. revisione): nella barra si', nella pagina iniziale no."""
    MODULI[chiave] = {"chiave": chiave, "titolo": titolo, "url": url, "colore": colore,
                      "descrizione": descrizione, "azione": azione, "info": info, "interno": interno}


def _sezioni_aiuto(app):
    sezioni = []
    for m in MODULI.values():
        nome = f"{m['chiave']}/aiuto.html"
        try:
            app.jinja_env.get_template(nome)
        except TemplateNotFound:
            continue
        sezioni.append({**m, "template": nome})
    return sezioni


def installa(app, nome=None):
    if nome:
        SUITE["nome"] = nome
    if "comune" not in app.blueprints:
        app.register_blueprint(bp)

    def aiuto():
        return render_template("comune/aiuto.html", sezioni=_sezioni_aiuto(app),
                               modulo_attivo="aiuto")

    if "aiuto" not in app.view_functions:
        app.add_url_rule("/aiuto", "aiuto", aiuto)
        app.add_url_rule("/help", "help", aiuto)

    @app.context_processor
    def _suite():
        return {"suite_nome": SUITE["nome"], "suite_portale": SUITE["portale"],
                "suite_moduli": list(MODULI.values())}
