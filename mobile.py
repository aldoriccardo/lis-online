"""
Versione per telefono del traduttore LIS:  http://<indirizzo del PC>:5001/mobile

Usa gli stessi /api della pagina /lis (avatar, lingue, traduci) e gli stessi moduli JavaScript.
Si attiva in app.py con due righe (prima di  if __name__ == "__main__":):

    import mobile
    mobile.installa(app)
"""
import os
import re

from flask import render_template

QUI = os.path.dirname(os.path.abspath(__file__))
_IMPORTMAP = None


def _importmap():
    """Copia la <script type="importmap"> della pagina /lis (stesse versioni di three e three-vrm)."""
    global _IMPORTMAP
    if _IMPORTMAP is None:
        _IMPORTMAP = ""
        for radice, cartelle, file in os.walk(QUI):
            cartelle[:] = [c for c in cartelle if c not in ("node_modules", "venv", ".git", "__pycache__")]
            for f in sorted(file):
                if not f.endswith(".html") or f == "lis_mobile.html":
                    continue
                try:
                    testo = open(os.path.join(radice, f), encoding="utf-8").read()
                except OSError:
                    continue
                m = re.search(r'<script[^>]*type=["\']importmap["\'][^>]*>.*?</script>', testo, re.S | re.I)
                if m and "{{" not in m.group(0) and "{%" not in m.group(0):
                    _IMPORTMAP = m.group(0)
                    print(f"[mobile] importmap presa da {os.path.relpath(os.path.join(radice, f), QUI)}")
                    return _IMPORTMAP
        print("[mobile] ATTENZIONE: nessuna importmap trovata nelle pagine: three.js non si carichera'")
    return _IMPORTMAP


def installa(app):
    import config

    @app.route("/mobile")
    def pagina_mobile():
        return render_template("lis_mobile.html", importmap=_importmap(),
                               lingua_interfaccia=getattr(config, "LINGUA_INTERFACCIA", "auto"))
