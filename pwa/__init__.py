"""
pwa  -  rende il sito installabile come app sul telefono ("Installa app" in Chrome).

Aggiunge:
  /manifest.webmanifest   nome, icone e colori dell'app
  /sw.js                  piccolo "service worker" (serve a Chrome per proporre l'installazione;
                          se manca la rete mostra una pagina "Sei offline" invece dell'errore)
  /pwa/static/...         le icone
e mette da solo, in ogni pagina HTML, i collegamenti al manifest e al service worker
(senza toccare i template).

Per toglierlo basta cancellare le due righe "import pwa / pwa.installa(app)" in app.py.
"""
import json

from flask import Blueprint, Response, request

bp = Blueprint("pwa", __name__, static_folder="static", static_url_path="/pwa/static")

NOME = "LIS"
NOME_LUNGO = "LIS - Traduttore in lingua dei segni"
INDIRIZZO_INIZIO = "/mobile"
COLORE_BARRA = "#1F6B73"      # lo stesso verde-azzurro della barra del sito (--c-arno)
COLORE_SFONDO = "#FFFFFF"
VERSIONE = "1"                # cambiare il numero se si modifica la pagina "Sei offline"

MANIFEST = {
    "id": INDIRIZZO_INIZIO,
    "name": NOME_LUNGO,
    "short_name": NOME,
    "description": "Scrivi o detta una frase: l'avatar la traduce nella lingua dei segni.",
    "lang": "it",
    "start_url": INDIRIZZO_INIZIO,
    "scope": "/",
    "display": "standalone",
    "orientation": "any",
    "background_color": COLORE_SFONDO,
    "theme_color": COLORE_BARRA,
    "icons": [
        {"src": "/pwa/static/icona-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/pwa/static/icona-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "/pwa/static/icona-192-maskable.png", "sizes": "192x192", "type": "image/png",
         "purpose": "maskable"},
        {"src": "/pwa/static/icona-512-maskable.png", "sizes": "512x512", "type": "image/png",
         "purpose": "maskable"},
    ],
}

PAGINA_OFFLINE = """<!doctype html><html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>LIS - offline</title>
<style>body{font-family:system-ui,sans-serif;text-align:center;padding:15vh 24px;color:#1A2633}
button{font-size:1.1em;padding:12px 28px;border:0;border-radius:14px;background:#1F6B73;color:#fff}</style>
</head><body><h1>Sei offline</h1><p>Per usare il traduttore LIS serve la connessione a Internet.</p>
<button onclick="location.reload()">Riprova</button></body></html>"""

SERVICE_WORKER = """// Service worker del sito LIS: niente cache delle pagine, solo la pagina "Sei offline".
const CACHE = "lis-offline-%(versione)s";
const OFFLINE = "/pwa/offline";
self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.add(OFFLINE)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys()
    .then(k => Promise.all(k.filter(n => n !== CACHE).map(n => caches.delete(n))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  if (e.request.mode !== "navigate") return;     // tutto il resto va in rete come sempre
  e.respondWith(fetch(e.request).catch(() => caches.match(OFFLINE)));
});
""" % {"versione": VERSIONE}

TAG = (
    '<link rel="manifest" href="/manifest.webmanifest">\n'
    f'<meta name="theme-color" content="{COLORE_BARRA}">\n'
    '<meta name="mobile-web-app-capable" content="yes">\n'
    '<meta name="apple-mobile-web-app-capable" content="yes">\n'
    f'<meta name="apple-mobile-web-app-title" content="{NOME}">\n'
    '<link rel="apple-touch-icon" href="/pwa/static/apple-touch-icon.png">\n'
    '<script>if("serviceWorker" in navigator){addEventListener("load",function(){'
    'navigator.serviceWorker.register("/sw.js").catch(function(){});});}</script>\n'
)


@bp.get("/manifest.webmanifest")
def manifest():
    return Response(json.dumps(MANIFEST, ensure_ascii=False, indent=1),
                    mimetype="application/manifest+json")


@bp.get("/sw.js")
def service_worker():
    r = Response(SERVICE_WORKER, mimetype="text/javascript")
    r.headers["Cache-Control"] = "no-cache"
    r.headers["Service-Worker-Allowed"] = "/"
    return r


@bp.get("/pwa/offline")
def offline():
    return Response(PAGINA_OFFLINE, mimetype="text/html")


def installa(app):
    if "pwa" in app.blueprints:
        return
    app.register_blueprint(bp)

    @app.after_request
    def _aggiungi_collegamenti(resp):
        """Mette manifest e service worker in ogni pagina HTML (senza toccare i template)."""
        try:
            if (resp.status_code != 200 or resp.mimetype != "text/html" or resp.direct_passthrough
                    or resp.is_streamed or request.path.startswith(("/static/", "/pwa/"))):
                return resp
            html = resp.get_data(as_text=True)
            basso = html.lower()
            i = basso.find("</head>")
            if i < 0 or "manifest.webmanifest" in html:
                return resp
            resp.set_data(html[:i] + TAG + html[i:])
        except Exception as e:      # non deve mai rompere le pagine
            print("[pwa] collegamenti non aggiunti:", e)
        return resp
