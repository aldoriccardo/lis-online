"""Pagina /scarica-app: scaricare l'app Android (static/app/LIS.apk) dal telefono, con codice QR.

Si attiva in app.py con:
    from app_android import installa as _installa_app_android
    _installa_app_android(app)
L'APK va messo in  flask_app/static/app/  (il primo .apk trovato; meglio chiamarlo LIS.apk).
"""
import mimetypes
import os
import socket
from datetime import datetime

mimetypes.add_type("application/vnd.android.package-archive", ".apk")


def _ip_rete():
    """L'indirizzo del PC nella rete locale (quello che il telefono deve usare, non 'localhost')."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))        # non invia niente: serve solo a scegliere la scheda di rete
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def installa(app):
    from flask import render_template, request

    cartella = os.path.join(app.static_folder, "app")

    @app.get("/scarica-app")
    def scarica_app():
        apk = None
        if os.path.isdir(cartella):
            nomi = sorted(f for f in os.listdir(cartella) if f.lower().endswith(".apk"))
            if nomi:
                nome = "LIS.apk" if "LIS.apk" in nomi else nomi[0]
                p = os.path.join(cartella, nome)
                apk = {"nome": nome, "mb": round(os.path.getsize(p) / 1048576, 1),
                       "data": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%d/%m/%Y")}
        host = request.host                       # es. localhost:5001 oppure 192.168.1.8:5001
        nome_host, _, porta = host.partition(":")
        if nome_host in ("localhost", "127.0.0.1"):
            ip = _ip_rete()
            if ip:
                host = f"{ip}:{porta}" if porta else ip
        base = f"{request.scheme}://{host}"
        return render_template("scarica_app.html", apk=apk,
                               link=f"{base}/static/app/{apk['nome']}" if apk else None)
