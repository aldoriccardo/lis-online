"""
app_android  -  Scaricare l'app Android (lis.apk, fatta con App Inventor) dalla barra in alto.

  /app-android          pagina con il pulsante «Scarica», il codice QR e le istruzioni per il cellulare
  /app-android/lis.apk  il file (con il tipo giusto, cosi' Android lo riconosce come app)

DOVE METTERE IL FILE:  flask_app\scarica\lis.apk
(per metterlo altrove, in config.py:  APP_ANDROID = r"H:\\NuovaLIS\\app\\lis.apk")
Per aggiornare l'app basta sostituire il file: non serve riavviare.

Il QR si disegna se e' installato il pacchetto qrcode (pip install qrcode); senza, c'e' l'indirizzo da scrivere.

In app.py (dopo comune.installa(...)):
    import app_android
    app_android.installa(app)
"""
import io
import os
import time

from flask import Blueprint, abort, render_template, request, send_file

QUI = os.path.dirname(os.path.abspath(__file__))
FLASK_APP = os.path.dirname(QUI)
bp = Blueprint("app_android", __name__, template_folder="templates")


def percorso_apk():
    try:
        import config
        p = getattr(config, "APP_ANDROID", None)
    except Exception:
        p = None
    return p or os.path.join(FLASK_APP, "scarica", "lis.apk")


def _locale():
    try:
        from gestione import e_locale
        return e_locale()
    except Exception:
        return request.remote_addr in ("127.0.0.1", "::1") and "Cf-Connecting-Ip" not in request.headers


def indirizzo_pubblico():
    """L'indirizzo che il cellulare puo' raggiungere: quello da cui e' aperta la pagina se arriva da internet,
    altrimenti quello del tunnel di «Metti online» se e' acceso. None = solo questo PC (localhost)."""
    if not _locale():
        proto = request.headers.get("X-Forwarded-Proto", request.scheme)
        return f"{proto}://{request.host}"
    try:
        from gestione import TUNNEL
        if TUNNEL.url:
            return TUNNEL.url.rstrip("/")
    except Exception:
        pass
    return None


def qr_svg(testo):
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return None
    img = qrcode.make(testo, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8").split("?>", 1)[-1]


@bp.get("/app-android")
def pagina():
    p = percorso_apk()
    info = None
    if os.path.isfile(p):
        st = os.stat(p)
        info = {"mb": f"{st.st_size / 1048576:.1f}".replace(".", ","),
                "data": time.strftime("%d/%m/%Y %H:%M", time.localtime(st.st_mtime))}
    base = indirizzo_pubblico()
    link = f"{base}/app-android" if base else None
    return render_template("app_android/pagina.html", modulo_attivo="app_android", info=info,
                           locale=_locale(), percorso=p, link=link, qr=qr_svg(link) if link else None)


@bp.get("/app-android/lis.apk")
def scarica():
    p = percorso_apk()
    if not os.path.isfile(p):
        abort(404)
    r = send_file(p, mimetype="application/vnd.android.package-archive", as_attachment=True,
                  download_name="lis.apk", max_age=0)
    r.headers["Cache-Control"] = "no-cache"
    return r


def installa(app):
    app.register_blueprint(bp)

    @app.context_processor
    def _voce_barra():
        return {"suite_app_android": "/app-android"}

    print(f"[app_android] app Android: /app-android  (file: {percorso_apk()}"
          f"{'' if os.path.isfile(percorso_apk()) else '  <- NON ANCORA PRESENTE'})")
