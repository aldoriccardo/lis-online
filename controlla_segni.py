"""
controlla_segni.py  -  mostra per alcuni segni: durata, parte "attiva" e mano dominante.

Uso (dalla cartella flask_app):
    ..\\venv\\Scripts\\python.exe controlla_segni.py lis io interesse infermier invidia

Per ogni .vrma di static\\vrma\\<lingua>\\ il cui nome INIZIA con una delle parole indicate stampa:
  durata del video, intervallo attivo (senza le pause a mani abbassate), secondi tagliati
  all'inizio e alla fine, mano dominante (da _mano.json).
Se un segno ha "tagliati 0.00 / 0.00" ma nel video l'attore parte e finisce con le mani
ferme, quel segno viene eseguito con la pausa dentro: e' la pausa che si vede nella frase.
"""
import json
import os
import struct
import sys
import unicodedata


def leggi_extras(percorso):
    with open(percorso, "rb") as f:
        dati = f.read()
    if dati[:4] != b"glTF":
        return None
    lung = struct.unpack_from("<I", dati, 12)[0]
    js = json.loads(dati[20:20 + lung])
    return js.get("extras", {})


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    lingua, parole = sys.argv[1], [unicodedata.normalize("NFC", p.lower()) for p in sys.argv[2:]]
    cart = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "vrma", lingua)
    if not os.path.isdir(cart):
        sys.exit(f"cartella non trovata: {cart}")
    try:
        with open(os.path.join(cart, "_mano.json"), encoding="utf-8") as f:
            mani = json.load(f).get("segni", {})
    except OSError:
        mani = {}
    print(f"{'segno':38} {'durata':>7} {'attivo':>15} {'tagliati inizio/fine':>21}  mano")
    trovati = 0
    for nome in sorted(os.listdir(cart)):
        if not nome.endswith(".vrma"):
            continue
        stem = unicodedata.normalize("NFC", nome[:-5])
        if not any(stem.lower().startswith(p) for p in parole):
            continue
        trovati += 1
        ex = leggi_extras(os.path.join(cart, nome)) or {}
        fps, frames = ex.get("fps") or 0, ex.get("frames") or 0
        durata = frames / fps if fps else 0
        a0, a1 = ex.get("attivo", [0, durata])
        m = mani.get(stem, {})
        mano = m.get("mano", "?") if isinstance(m, dict) else m
        fid = m.get("fiducia", "") if isinstance(m, dict) else ""
        print(f"{stem[:38]:38} {durata:6.2f}s {a0:6.2f}-{a1:5.2f}s {a0:9.2f} / {max(0, durata - a1):5.2f}s  "
              f"{mano} {fid}")
    if not trovati:
        print("nessun .vrma trovato con quei nomi")


if __name__ == "__main__":
    main()
