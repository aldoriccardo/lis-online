#!/usr/bin/env python3
"""
crea_dizionario_unlis.py  -  Dizionario dei segni per la unLIS (riconoscimento nel browser).

Legge i JSON dei landmark e scrive dizionario_unlis.json, che il browser carica.
Accetta due formati di ingresso:
  - una CARTELLA di JSON prodotti da crea_json_da_video.py (formato della procedura LIS:
    "metadata" + "frames" con "pose", "left_hand", "right_hand")
  - un templates.json della versione precedente (crea_templates.py), per ricodificarlo

Perche' "forme tipo"
--------------------
Nel browser, ogni fotogramma della webcam va confrontato con ogni fotogramma di ogni segno.
Con 12.000 segni sono ~450.000 confronti della forma della mano (20 punti) 15 volte al secondo:
troppo. Le forme della mano pero' si raggruppano: qui si calcolano K "forme tipo" (k-means)
e ogni fotogramma del dizionario conserva solo il NUMERO della forma tipo piu' vicina.
Nel browser la mano della webcam si confronta con le K forme tipo una volta per fotogramma
e il resto sono letture da tabella. La posizione delle mani resta esatta.

Uso
---
  python crea_dizionario_unlis.py --in H:\\NuovaLIS\\JSON\\lis --out flask_app\\unlis\\dati\\dizionario_unlis.json
  python crea_dizionario_unlis.py --in templates.json --out dizionario_unlis.json
  python crea_dizionario_unlis.py --in H:\\NuovaLIS\\JSON\\lis H:\\NuovaLIS\\ESEMPI\\JSON --taglia-riposo --out ...
      (piu' cartelle: es. il dizionario di Spread The Sign + gli esempi di altri segnanti;
       file con lo stesso nome base, es. rosso.json e rosso_90.json, diventano esempi della stessa glossa)
Opzioni:
  --taglia-riposo      toglie i fotogrammi a mani abbassate all'inizio e alla fine di ogni segno
                       (serve per i ritagli da video lunghi; innocuo sui video gia' stretti)
  --forme 512          numero di forme tipo (piu' alto = piu' preciso e piu' lento)
  --completo FILE      scrive anche il dizionario con tutti i punti delle mani (per i test
                       valuta.js / test_frase.js; NON va caricato nel browser: e' grande)
  --processi 4         file letti in parallelo
"""
import argparse
import json
import os
import re
import sys
import time
import unicodedata
from concurrent.futures import ProcessPoolExecutor

import numpy as np

FPS_OUT = 15.0                 # = LIS.FPS in lis_core.js
NPTS = 20                      # = LIS.NPTS
POSE = ("left_shoulder", "right_shoulder", "left_wrist", "right_wrist")
HAND_NAMES = ["wrist", "thumb_cmc", "thumb_mcp", "thumb_ip", "thumb_tip", "index_mcp", "index_pip",
              "index_dip", "index_tip", "middle_mcp", "middle_pip", "middle_dip", "middle_tip",
              "ring_mcp", "ring_pip", "ring_dip", "ring_tip", "pinky_mcp", "pinky_pip", "pinky_dip",
              "pinky_tip"]
ESCLUDI = {"FILE_NON_TROVATO", "PAROLA_NON_TROVATA"}
_OPZ = {}


# ------------------------------------------------------------------------------ glossa
def glossa_da_nome(stem):
    """'lavorare' -> 'LAVORARE';  'lavorare_2' -> 'LAVORARE' (variante dello stesso segno)."""
    g = unicodedata.normalize("NFC", stem).upper()
    return re.sub(r"_\d+$", "", g)


# ------------------------------------------------------------------------------ lettura
def _hand(h, aspect):
    if not h:
        return None
    return [v for n in HAND_NAMES for v in (round(h[n]["x"] * aspect, 4), round(h[n]["y"], 4))]


def leggi_json_video(path):
    """JSON di crea_json_da_video.py -> (id, glossa, [fotogrammi {p,l,r}] a 15 fps)."""
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    meta, frames = d["metadata"], d["frames"]
    aspect = float(meta["width"]) / float(meta["height"])
    fps = float(meta["fps"]) or 25.0
    stem = os.path.splitext(os.path.basename(path))[0]
    n_out = max(1, int(round(len(frames) / fps * FPS_OUT)))
    seq = []
    for k in range(n_out):
        fr = frames[min(len(frames) - 1, int(round(k * fps / FPS_OUT)))]
        p = fr.get("pose")
        if not p:
            continue
        pose = []
        for nome in POSE:
            pose += [round(p[nome]["x"] * aspect, 4), round(p[nome]["y"], 4)]
        # mani assegnate ai polsi della posa (piu' affidabile dell'etichetta Left/Right)
        cand = [h for h in (fr.get("left_hand"), fr.get("right_hand")) if h]
        lw, rw = (pose[4], pose[5]), (pose[6], pose[7])
        dist = lambda h, w: ((h["wrist"]["x"] * aspect - w[0]) ** 2 + (h["wrist"]["y"] - w[1]) ** 2) ** 0.5
        l = r = None
        if len(cand) == 1:
            if dist(cand[0], lw) <= dist(cand[0], rw):
                l = cand[0]
            else:
                r = cand[0]
        elif len(cand) == 2:
            a, b = cand
            if dist(a, lw) + dist(b, rw) <= dist(a, rw) + dist(b, lw):
                l, r = a, b
            else:
                l, r = b, a
        seq.append({"p": pose, "l": _hand(l, aspect), "r": _hand(r, aspect)})
    if TAGLIA_RIPOSO:
        seq = taglia_riposo(seq)
    return stem, glossa_da_nome(stem), seq


TAGLIA_RIPOSO = False


def taglia_riposo(seq, margine=2):
    """Come trimSign() in unlis.js: tiene il tratto con una mano alzata (piu' 2 fotogrammi prima e dopo).
    "Alzata" = polso sopra 1 larghezza spalle sotto le spalle con la mano vista, o sopra 0,6 senza."""
    def attivo(fr):
        p = fr["p"]
        cy = (p[1] + p[3]) / 2
        sw = ((p[0] - p[2]) ** 2 + (p[1] - p[3]) ** 2) ** 0.5
        if sw < 1e-6:
            return False
        yl = ((fr["l"][1] if fr["l"] else p[5]) - cy) / sw
        yr = ((fr["r"][1] if fr["r"] else p[7]) - cy) / sw
        return (fr["r"] and yr < 1.0) or (fr["l"] and yl < 1.0) or yr < 0.6 or yl < 0.6
    att = [bool(attivo(f)) for f in seq]
    if True not in att:
        return seq
    a = att.index(True)
    b = len(att) - 1 - att[::-1].index(True)
    out = seq[max(0, a - margine):min(len(seq), b + margine + 1)]
    return out if len(out) >= 3 else seq


def _init(taglia):
    _OPZ["taglia"] = taglia


def _uno(path):
    global TAGLIA_RIPOSO
    TAGLIA_RIPOSO = _OPZ.get("taglia", False)
    try:
        return leggi_json_video(path), None
    except Exception as e:
        return None, f"{os.path.basename(path)}: {type(e).__name__}: {e}"


# ------------------------------------------------------------------------------ forme
def forma(h, sx):
    """Come handShape() in lis_core.js: 20 punti rispetto al polso, scala = polso -> nocca medio."""
    if not h:
        return None
    h = np.asarray(h, dtype=np.float32).reshape(21, 2)
    s = np.linalg.norm(h[9] - h[0])
    if not s > 1e-6:
        return None
    v = (h[1:] - h[0]) / s
    v[:, 0] *= sx
    return v.reshape(-1)


def kmeans(X, K, iters=25, seed=7, campione=200_000):
    """k-means (Lloyd) su un campione, con inizializzazione k-means++ leggera."""
    rng = np.random.default_rng(seed)
    if len(X) > campione:
        X = X[rng.choice(len(X), campione, replace=False)]
    K = min(K, len(X))
    C = [X[rng.integers(len(X))]]
    d2 = ((X - C[0]) ** 2).sum(1)
    for _ in range(1, K):
        C.append(X[rng.choice(len(X), p=d2 / d2.sum())])
        d2 = np.minimum(d2, ((X - C[-1]) ** 2).sum(1))
    C = np.array(C)
    for it in range(iters):
        a = assegna(X, C)
        nuovo = np.zeros_like(C)
        cnt = np.bincount(a, minlength=K).astype(np.float32)
        np.add.at(nuovo, a, X)
        vuoti = cnt == 0
        nuovo[~vuoti] /= cnt[~vuoti, None]
        nuovo[vuoti] = X[rng.choice(len(X), vuoti.sum())]
        spost = np.abs(nuovo - C).max()
        C = nuovo
        if spost < 1e-4:
            break
    return C


def assegna(X, C, blocco=20000):
    out = np.empty(len(X), dtype=np.int32)
    cc = (C ** 2).sum(1)
    for i in range(0, len(X), blocco):
        x = X[i:i + blocco]
        out[i:i + blocco] = np.argmin(cc[None, :] - 2 * x @ C.T, axis=1)
    return out


# ------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True, nargs="+",
                    help="una o piu' cartelle di JSON, oppure un templates.json")
    ap.add_argument("--taglia-riposo", action="store_true",
                    help="toglie i fotogrammi a mani abbassate all'inizio e alla fine")
    ap.add_argument("--out", required=True)
    ap.add_argument("--forme", type=int, default=512)
    ap.add_argument("--completo", help="scrive anche il dizionario con i punti delle mani (test)")
    ap.add_argument("--processi", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    a = ap.parse_args()
    t0 = time.time()

    # 1) lettura
    segni, errori = [], []
    _OPZ["taglia"] = a.taglia_riposo
    if len(a.inp) == 1 and os.path.isfile(a.inp[0]):
        T = json.load(open(a.inp[0], encoding="utf-8"))
        segni = [(t["id"], t.get("gloss", t["id"]), t["frames"]) for t in T["templates"]]
    else:
        files = []
        for cartella in a.inp:
            if not os.path.isdir(cartella):
                sys.exit(f"Cartella non trovata: {cartella}")
            trovati = sorted(os.path.join(cartella, f) for f in os.listdir(cartella)
                             if f.lower().endswith(".json") and not f.startswith("_"))
            print(f"{cartella}: {len(trovati)} file", flush=True)
            files += trovati
        print(f"File da leggere: {len(files)}", flush=True)
        with ProcessPoolExecutor(a.processi, initializer=_init, initargs=(a.taglia_riposo,)) as ex:
            for k, (r, err) in enumerate(ex.map(_uno, files, chunksize=32), 1):
                if err:
                    errori.append(err)
                elif r:
                    segni.append(r)
                if k % 1000 == 0:
                    print(f"  letti {k}/{len(files)}", flush=True)
    scartati = [s[0] for s in segni if len(s[2]) < 3 or s[1] in ESCLUDI]
    segni = [s for s in segni if len(s[2]) >= 3 and s[1] not in ESCLUDI]
    print(f"Segni validi: {len(segni)}   scartati (troppo corti): {len(scartati)}   errori: {len(errori)}")

    # 2) forme tipo: tutte le forme della mano, normali e specchiate
    tutte = []
    for _, _, seq in segni:
        for fr in seq:
            for h in (fr["l"], fr["r"]):
                for sx in (1, -1):
                    v = forma(h, sx)
                    if v is not None:
                        tutte.append(v)
    X = np.array(tutte, dtype=np.float32)
    print(f"Forme della mano: {len(X)}  ->  {a.forme} forme tipo...", flush=True)
    C = kmeans(X, a.forme)

    # 3) codifica (tutte le forme insieme, per velocita')
    vett, dove = [], []            # dove: (segno, fotogramma, posizione nel vettore c)
    for i, (_, _, seq) in enumerate(segni):
        for j, fr in enumerate(seq):
            for pos, (h, sx) in enumerate(((fr["r"], 1), (fr["l"], 1), (fr["l"], -1), (fr["r"], -1))):
                v = forma(h, sx)
                if v is not None:
                    vett.append(v); dove.append((i, j, pos))
    V = np.array(vett, dtype=np.float32)
    codici = assegna(V, C)
    dist_pt = np.linalg.norm((V - C[codici]).reshape(-1, NPTS, 2), axis=2).mean(1)   # come shapeDist
    err = dist_pt.mean()
    # raggio medio di ogni forma tipo: il browser lo sottrae (in parte) dalla distanza, perche'
    # confrontare con la forma tipo invece che con la forma vera aggiunge in media questo errore
    somma = np.bincount(codici, weights=dist_pt, minlength=len(C))
    quanti = np.bincount(codici, minlength=len(C))
    raggi = np.where(quanti > 0, somma / np.maximum(quanti, 1), 0.0)
    cod = [[[-1, -1, -1, -1] for _ in seq] for _, _, seq in segni]
    for (i, j, pos), k in zip(dove, codici):
        cod[i][j][pos] = int(k)

    templates = []
    for i, (sid, gl, seq) in enumerate(segni):
        out = []
        for j, fr in enumerate(seq):
            p = list(fr["p"])
            if fr["l"]:
                p[4], p[5] = fr["l"][0], fr["l"][1]
            if fr["r"]:
                p[6], p[7] = fr["r"][0], fr["r"][1]
            out.append({"p": [round(x, 3) for x in p], "c": cod[i][j]})
        templates.append({"id": sid, "gloss": gl, "frames": out})

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"version": 2, "fps": FPS_OUT,
                   "forme": [[round(float(x), 3) for x in v] for v in C],
                   "raggi": [round(float(r), 3) for r in raggi],
                   "templates": templates}, f, ensure_ascii=False, separators=(",", ":"))
    if a.completo:
        with open(a.completo, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "fps": FPS_OUT,
                       "templates": [{"id": s, "gloss": g, "frames": q} for s, g, q in segni]},
                      f, ensure_ascii=False, separators=(",", ":"))
    if errori:
        with open(os.path.splitext(a.out)[0] + "_errori.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(errori) + "\n")
    print(f"Errore medio della forma tipo: {err:.3f} (unita' = polso->nocca medio)")
    print(f"Scritto {a.out}  ({os.path.getsize(a.out) / 1e6:.1f} MB, {len(templates)} segni,"
          f" {len({t['gloss'] for t in templates})} glosse)  in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
