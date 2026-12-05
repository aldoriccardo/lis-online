r"""
riposa_mano_ferma.py - mette in posa di riposo la mano che nel video era ferma in basso.

Il problema: in molti video l'attore tiene la mano che non segna appoggiata in basso, spesso
al bordo dell'inquadratura o fuori. MediaPipe la "indovina" male e nel .vrma quel braccio resta
teso lungo il fianco o allargato di lato (es. contocorrente: mano 30 cm di lato, all'altezza
dell'anca, per tutto il segno). Sull'avatar si vede un braccio rigido e scostato dal corpo.

Cosa fa: per ogni .vrma calcola dove sono le due mani in ogni fotogramma. Se una mano
  - resta quasi ferma per tutto il segno (si muove in media meno di --ferma metri), e
  - sta in basso (sotto l'anca + --altezza metri),
il suo braccio (spalla, braccio, avambraccio, polso) viene messo nella STESSA posa di riposo
che l'avatar usa tra un segno e l'altro (braccia abbassate). Dita e mano che segna non si toccano.
Le mani ferme davanti al petto NON vengono toccate: possono essere la base di un segno (es. DOVERE).

Uso (dalla cartella flask_app, con il venv):
    ..\venv\Scripts\python.exe riposa_mano_ferma.py --in static\vrma\lis              (solo elenco: non cambia niente)
    ..\venv\Scripts\python.exe riposa_mano_ferma.py --in static\vrma\lis --applica    (corregge, con copia di sicurezza)
    ..\venv\Scripts\python.exe riposa_mano_ferma.py --in static\vrma\lis --solo contocorrente --applica

Copia di sicurezza: i file originali vanno in <cartella>\_prima_del_riposo\ (solo la prima volta).
Rilanciarlo e' sicuro: un braccio gia' a riposo risulta "gia' a posto".
"""
import argparse, json, math, shutil, struct, sys
from pathlib import Path
import numpy as np

# posa di riposo dell'avatar (static/javascript/avatar.js, idleClip) - CON i gomiti piegati in avanti
# (leftLowerArm Y -15, rightLowerArm Y +15). Se in avatar.js usi altri numeri, cambiali anche qui.
def _q(asse, gradi):
    a = math.radians(gradi) / 2
    return np.array([asse[0] * math.sin(a), asse[1] * math.sin(a), asse[2] * math.sin(a), math.cos(a)], np.float32)

RIPOSO = {
    "left":  {"Shoulder": _q((0, 0, 1), 0), "UpperArm": _q((0, 0, 1), -72), "LowerArm": _q((0, 1, 0), -15), "Hand": _q((0, 0, 1), 0)},
    "right": {"Shoulder": _q((0, 0, 1), 0), "UpperArm": _q((0, 0, 1), 72), "LowerArm": _q((0, 1, 0), 15), "Hand": _q((0, 0, 1), 0)},
}


def qmul(a, b):
    x1, y1, z1, w1 = a; x2, y2, z2, w2 = b
    return np.array([w1*x2 + x1*w2 + y1*z2 - z1*y2, w1*y2 - x1*z2 + y1*w2 + z1*x2,
                     w1*z2 + x1*y2 - y1*x2 + z1*w2, w1*w2 - x1*x2 - y1*y2 - z1*z2])


def qrot(q, v):
    u, s = q[:3], q[3]
    return 2*np.dot(u, v)*u + (s*s - np.dot(u, u))*v + 2*s*np.cross(u, v)


class Vrma:
    def __init__(self, p):
        b = Path(p).read_bytes()
        if b[:4] != b"glTF":
            raise ValueError("non e' un file glTF/VRMA")
        off, self.chunks = 12, []
        while off < len(b):
            L, T = struct.unpack("<II", b[off:off + 8])
            self.chunks.append([T, bytearray(b[off + 8:off + 8 + L])]); off += 8 + L
        self.js = json.loads(self.chunks[0][1].decode("utf-8"))
        self.bin = next(c[1] for c in self.chunks if c[0] == 0x004E4942)

    def _view(self, i):
        a = self.js["accessors"][i]; bv = self.js["bufferViews"][a["bufferView"]]
        n = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        o = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        return o, a["count"], n

    def leggi(self, i):
        o, c, n = self._view(i)
        return np.frombuffer(bytes(self.bin[o:o + 4*c*n]), "<f4").reshape(c, n).copy()

    def scrivi(self, i, arr):
        o, c, n = self._view(i)
        self.bin[o:o + 4*c*n] = np.asarray(arr, "<f4").reshape(c, n).tobytes()

    def salva(self, p):
        out = bytearray()
        for T, data in self.chunks:
            pad = (-len(data)) % 4
            data = data + (b" " if T == 0x4E4F534A else b"\0") * pad
            out += struct.pack("<II", len(data), T) + data
        Path(p).write_bytes(struct.pack("<III", 0x46546C67, 2, 12 + len(out)) + out)


def analizza(v):
    js = v.js; nodi = js["nodes"]; nomi = [n.get("name", "") for n in nodi]
    padre = [-1] * len(nodi)
    for i, n in enumerate(nodi):
        for c in n.get("children", []):
            padre[c] = i
    an = js["animations"][0]
    rot, tra, canali, T = {}, {}, {}, None
    for c in an["channels"]:
        s = an["samplers"][c["sampler"]]; nodo = c["target"]["node"]
        if c["target"]["path"] == "rotation":
            rot[nodo] = v.leggi(s["output"]); canali[nomi[nodo]] = s["output"]; T = v.leggi(s["input"])[:, 0]
        elif c["target"]["path"] == "translation":
            tra[nodo] = v.leggi(s["output"])
    F = len(T)
    serve = {nomi.index(x) for x in ("hips", "leftHand", "rightHand") if x in nomi}
    pos = {nomi[i]: np.zeros((F, 3)) for i in serve}
    for f in range(F):
        W = {}
        def w(i):
            if i in W: return W[i]
            n = nodi[i]
            t = tra[i][f].astype(float) if i in tra else np.array(n.get("translation", [0, 0, 0]), float)
            r = rot[i][f].astype(float) if i in rot else np.array(n.get("rotation", [0, 0, 0, 1]), float)
            W[i] = (t, r) if padre[i] < 0 else (w(padre[i])[0] + qrot(w(padre[i])[1], t), qmul(w(padre[i])[1], r))
            return W[i]
        for i in serve:
            pos[nomi[i]][f] = w(i)[0]
    ex = js.get("extras", {})
    a0, a1 = ex.get("attivo", [0, T[-1]])
    sel = (T >= a0 - 1e-6) & (T <= a1 + 1e-6)
    return T, pos, canali, sel


def gia_a_riposo(v, canali, lato):
    for osso, q in RIPOSO[lato].items():
        i = canali.get(lato + osso)
        if i is not None:
            d = v.leggi(i)
            if np.abs(np.abs(d @ q) - 1).max() > 1e-4:
                return False
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="cartella", required=True, help=r"cartella dei .vrma (es. static\vrma\lis)")
    ap.add_argument("--applica", action="store_true", help="corregge i file (senza: solo elenco)")
    ap.add_argument("--solo", nargs="*", help="solo questi segni (nomi senza .vrma)")
    ap.add_argument("--ferma", type=float, default=0.07, help="movimento massimo (deviazione standard, metri) della mano 'ferma' (0.07)")
    ap.add_argument("--altezza", type=float, default=0.12, help="la mano e' 'in basso' se sta sotto anca + questi metri (0.12)")
    a = ap.parse_args()
    cart = Path(a.cartella)
    files = sorted(cart.glob("*.vrma"))
    if a.solo:
        voluti = {s.lower() for s in a.solo}
        files = [f for f in files if f.stem.lower() in voluti]
    if not files:
        sys.exit(f"Nessun .vrma in {cart}")
    bk = cart / "_prima_del_riposo"
    n_cor = n_gia = n_err = 0
    righe = []
    for f in files:
        try:
            v = Vrma(f)
            T, pos, canali, sel = analizza(v)
            hips_y = pos["hips"][sel, 1].mean()
            da_fare = []
            for lato in ("left", "right"):
                p = pos[lato + "Hand"][sel]
                spost = float(np.linalg.norm(p.std(0)))      # movimento tipico (robusto ai tremolii di MediaPipe)
                alt = float(p[:, 1].mean() - hips_y)
                if spost < a.ferma and alt < a.altezza:
                    if gia_a_riposo(v, canali, lato):
                        n_gia += 1
                    else:
                        da_fare.append((lato, spost, alt))
            if not da_fare:
                continue
            desc = ", ".join(f"{'sinistra' if l == 'left' else 'destra'} (si muove in media {s*100:.0f} cm, "
                             f"{'sotto' if h < 0 else 'sopra'} l'anca di {abs(h)*100:.0f} cm)" for l, s, h in da_fare)
            righe.append(f"{f.stem}: mano {desc}")
            if a.applica:
                bk.mkdir(exist_ok=True)
                if not (bk / f.name).exists():
                    shutil.copy2(f, bk / f.name)
                for lato, _, _ in da_fare:
                    for osso, q in RIPOSO[lato].items():
                        i = canali.get(lato + osso)
                        if i is not None:
                            n = v.leggi(i).shape[0]
                            v.scrivi(i, np.tile(q, (n, 1)))
                tmp = f.with_suffix(".vrma.part")
                v.salva(tmp)
                tmp.replace(f)
            n_cor += 1
        except Exception as e:
            n_err += 1
            print(f"!!! {f.name}: {type(e).__name__}: {e}")
    for r in righe:
        print(r)
    print(f"\nSegni esaminati: {len(files)}   con una mano ferma in basso: {n_cor}"
          f"   gia' a riposo: {n_gia}   errori: {n_err}")
    if n_cor and not a.applica:
        print("Nessun file modificato. Per correggerli rilancia con  --applica")
    elif n_cor:
        print(f"Corretti. Originali in {bk}. Ricarica la pagina con Ctrl+F5.")


if __name__ == "__main__":
    main()
