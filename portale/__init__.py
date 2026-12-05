"""
portale  -  pagina iniziale che presenta i moduli installati (Frase -> Segni, Segni -> Frase).

Si installa solo quando i moduli sono piu' di uno. Senza questa cartella, l'indirizzo "/"
apre direttamente il modulo LIS come prima.
"""
from flask import Blueprint, render_template

import comune

bp = Blueprint("portale", __name__, static_folder="static", static_url_path="/portale/static",
               template_folder="templates")


@bp.route("/")
def pagina():
    return render_template("portale/index.html", modulo_attivo=None)


def installa(app):
    app.register_blueprint(bp)
    comune.SUITE["portale"] = "/"
