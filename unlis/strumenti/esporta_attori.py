#!/usr/bin/env python3
"""
esporta_attori.py  -  Prende i video di TUTTI gli attori del dizionario_lis e li prepara
per il dizionario della unLIS (riconoscimento dei segni).

Il dizionario_lis tiene i video cosi':
    registrazioni/<categoria>/<parola>/<attore>/<file>.mp4|.webm
(sia quelli registrati nell'app da attori locali, sia le clip importate: Erika, Babbel, ...).

Questo script li copia in UNA cartella con i nomi che crea_dizionario_unlis.py capisce:
    <parola>_<numero>.mp4        es.  grazie_101.mp4, grazie_102.mp4, grazie_103.mp4
(il numero finale viene tolto: diventano tutti esempi della glossa GRAZIE, insieme a grazie.json
del dizionario LIS principale). I numeri partono da 101 per non confondersi con le varianti
del dizionario principale (grazie_2 ...).

Si puo' rilanciare: copia solo i video nuovi (l'elenco e' in _indice.csv, con l'attore di ogni
file: serve anche per controllare quanti attori ha ogni segno).

Uso (dalla cartella flask_app):
  ..\\venv\\Scripts\\python.exe unlis\\strumenti\\esporta_attori.py --dizionario H:\\NuovaLIS\\dizionario_lis --out H:\\NuovaLIS\\ESEMPI_ATTORI\\VIDEO
  ... --prova            mostra cosa farebbe
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from collections import defaultdict

ESTENSIONI = (".mp4", ".webm", ".mov", ".mkv", ".avi")
NON_VALIDI = re.compile(r'[<>:"/\\|?*]')


def slugify(v):
    v = unicodedata.normalize("NFKD", str(v)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-zA-Z0-9]+", "-", v.strip().lower()).strip("-") or "parola"


def nome_file(parola):
    p = unicodedata.normalize("NFC", parola).strip().lower()
    p = NON_VALIDI.sub(" ", p)
    return re.sub(r"\s+", " ", p).strip(" .") or "parola"


def leggi_json(p, vuoto):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return vuoto


def main():
    ap = argparse.ArgumentParser(description="dizionario_lis (tutti gli attori) -> video per la unLIS")
    ap.add_argument("--dizionario", required=True, help="cartella del dizionario_lis")
    ap.add_argument("--out", required=True, help="cartella dei video per la unLIS")
    ap.add_argument("--ffmpeg", default=None, help="ffmpeg.exe (serve solo per i video .webm registrati nel browser)")
    ap.add_argument("--prova", action="store_true", help="non copia niente")
    ap.add_argument("--librerie", nargs="*", default=[],
                    help="cartelle di librerie intere (es. spreadTheSign, svizzera): ogni video DIVERSO da quelli "
                         "di --libreria-lis viene esportato come esempio in piu' della stessa parola")
    ap.add_argument("--libreria-lis", nargs="*", default=[],
                    help="cartelle dei video da cui sono nati i JSON della LIS (gia' nella unLIS): "
                         "i video IDENTICI a uno di questi non vengono esportati, per non averli due volte")
    a = ap.parse_args()

    base = os.path.abspath(a.dizionario)
    rec_dir = os.path.join(base, "registrazioni")
    if not os.path.isdir(rec_dir):
        sys.exit(f"Non trovo {rec_dir}")

    # parola scritta per esteso (con accenti/apostrofi) da slug, presa da dizionario.json
    diz = leggi_json(os.path.join(base, "dizionario.json"), {})
    parola_di = {}
    for c in diz.get("categorie", []):
        for w in c.get("parole", []):
            parola_di[(c.get("id"), slugify(w))] = w
            parola_di.setdefault((None, slugify(w)), w)
    # parola registrata nelle singole righe di registrazioni.json (se c'e')
    reg = leggi_json(os.path.join(base, "registrazioni.json"), {})
    reg = reg.get("registrazioni", reg) if isinstance(reg, dict) else {}
    parola_file = {}
    for cat, parole in (reg.items() if isinstance(reg, dict) else []):
        if not isinstance(parole, dict):
            continue
        for slug, righe in parole.items():
            for r in righe if isinstance(righe, list) else []:
                if isinstance(r, dict) and r.get("file") and r.get("parola"):
                    parola_file[os.path.normcase(os.path.normpath(os.path.join(rec_dir, r["file"])))] = r["parola"]
    attori = {x.get("id"): x for x in leggi_json(os.path.join(base, "attori.json"), {}).get("attori", [])}

    os.makedirs(a.out, exist_ok=True)
    indice_f = os.path.join(a.out, "_indice.csv")
    gia, usati = {}, defaultdict(set)
    if os.path.isfile(indice_f):
        with open(indice_f, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f, delimiter=";"):
                gia[r["sorgente"]] = r
                m = re.match(r"(.*)_(\d+)$", r["file"][:-4])
                if m:
                    usati[m.group(1)].add(int(m.group(2)))

    ff = a.ffmpeg
    if not ff:
        for c in (os.path.join(os.getcwd(), "..", "strumenti", "ffmpeg", "ffmpeg.exe"), shutil.which("ffmpeg")):
            if c and os.path.isfile(c):
                ff = c
                break

    # video gia' nella unLIS: indice per dimensione, impronta calcolata solo quando serve
    import hashlib
    per_dim = defaultdict(list)
    for cart in a.libreria_lis:
        for radice, _, files in os.walk(cart):
            for f in files:
                if f.lower().endswith(ESTENSIONI):
                    p = os.path.join(radice, f)
                    try:
                        per_dim[os.path.getsize(p)].append(p)
                    except OSError:
                        pass
    _impronte = {}

    def impronta(p):
        if p not in _impronte:
            h = hashlib.sha1()
            with open(p, "rb") as fh:
                for blocco in iter(lambda: fh.read(1 << 20), b""):
                    h.update(blocco)
            _impronte[p] = h.hexdigest()
        return _impronte[p]

    def gia_nella_lis(src):
        try:
            cand = per_dim.get(os.path.getsize(src), [])
        except OSError:
            return False
        if not cand:
            return False
        try:
            if any(os.path.samefile(src, c) for c in cand):
                return True
        except OSError:
            pass
        i = impronta(src)
        return any(impronta(c) == i for c in cand)

    if a.libreria_lis:
        print(f"Video della libreria LIS (gia' nella unLIS): {sum(len(v) for v in per_dim.values())}")
    nuovi, saltati, problemi = [], 0, []
    saltati_lib = 0
    per_parola = defaultdict(set)
    for cat in os.listdir(rec_dir):                     # tutti gli attori, anche quelli gia' nella unLIS
        dc = os.path.join(rec_dir, cat)
        if not os.path.isdir(dc):
            continue
        for slug in os.listdir(dc):
            ds = os.path.join(dc, slug)
            if os.path.isdir(ds):
                for att in os.listdir(ds):
                    if os.path.isdir(os.path.join(ds, att)) and any(
                            x.lower().endswith(ESTENSIONI) for x in os.listdir(os.path.join(ds, att))):
                        per_parola[(cat, slug)].add(att)
    for r in gia.values():
        pass

    for cat in sorted(os.listdir(rec_dir)):
        dc = os.path.join(rec_dir, cat)
        if not os.path.isdir(dc):
            continue
        for slug in sorted(os.listdir(dc)):
            ds = os.path.join(dc, slug)
            if not os.path.isdir(ds):
                continue
            for att in sorted(os.listdir(ds)):
                da = os.path.join(ds, att)
                if not os.path.isdir(da):
                    continue
                for f in sorted(os.listdir(da)):
                    if not f.lower().endswith(ESTENSIONI):
                        continue
                    src = os.path.join(da, f)
                    rel = os.path.relpath(src, rec_dir).replace("\\", "/")
                    if (attori.get(att) or {}).get("gia_in_unlis") or gia_nella_lis(src):
                        saltati_lib += 1     # stesso video della libreria LIS: e' gia' nel dizionario della unLIS
                        continue
                    if rel in gia:
                        saltati += 1
                        continue
                    parola = (parola_file.get(os.path.normcase(os.path.normpath(src)))
                              or parola_di.get((cat, slug)) or parola_di.get((None, slug)) or slug.replace("-", " "))
                    stem = nome_file(parola)
                    k = 101
                    while k in usati[stem]:
                        k += 1
                    usati[stem].add(k)
                    nome = f"{stem}_{k}.mp4"
                    nuovi.append({"file": nome, "parola": parola, "attore": att,
                                  "mano": (attori.get(att) or {}).get("mano", ""),
                                  "categoria": cat, "sorgente": rel})

    # librerie intere: il secondo attore di tutte le parole che hanno due versioni
    lib_nuovi = defaultdict(int)
    for cart in a.librerie:
        nome_lib = os.path.basename(os.path.normpath(cart))
        for radice, _, files in os.walk(cart):
            for f in sorted(files):
                if not f.lower().endswith(ESTENSIONI):
                    continue
                src = os.path.join(radice, f)
                rel = "lib:" + nome_lib + "/" + os.path.relpath(src, cart).replace("\\", "/")
                if rel in gia:
                    saltati += 1
                    continue
                if gia_nella_lis(src):
                    saltati_lib += 1
                    continue
                stem = unicodedata.normalize("NFC", os.path.splitext(f)[0])
                base = re.sub(r"_(9\d|\d)$", "", stem)              # gatto_2 -> gatto (stessa glossa)
                parola = base.replace("_", " ").strip()
                k = 201
                while k in usati[base]:
                    k += 1
                usati[base].add(k)
                nuovi.append({"file": f"{base}_{k}.mp4", "parola": parola, "attore": nome_lib, "mano": "",
                              "categoria": "libreria", "sorgente": rel, "_src": src})
                lib_nuovi[nome_lib] += 1
                per_parola[("libreria", slugify(parola))].add(nome_lib)
    for nome_lib, n in lib_nuovi.items():
        print(f"Libreria {nome_lib}: {n} video diversi da quelli gia' nella unLIS (secondo attore)")

    print(f"Video gia' esportati: {saltati}   nuovi: {len(nuovi)}   "
          f"saltati perche' identici a un video gia' nella unLIS: {saltati_lib}")
    for n in nuovi[:15]:
        print(f"  {n['sorgente']}  ->  {n['file']}   [{n['attore']}]")
    if len(nuovi) > 15:
        print(f"  ... altri {len(nuovi) - 15}")

    if not a.prova:
        for n in nuovi:
            src = n.pop("_src", None) or os.path.join(rec_dir, n["sorgente"])
            dst = os.path.join(a.out, n["file"])
            if src.lower().endswith(".mp4"):
                shutil.copy2(src, dst)
            elif ff:
                # i video registrati nel browser sono .webm: li converto in .mp4 (MediaPipe li legge cosi')
                rc = subprocess.run([ff, "-loglevel", "error", "-y", "-i", src, "-an", "-c:v", "libx264",
                                     "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "veryfast", dst]).returncode
                if rc != 0:
                    problemi.append(f"{n['sorgente']}: conversione non riuscita")
                    continue
            else:
                problemi.append(f"{n['sorgente']}: e' {os.path.splitext(src)[1]}, serve ffmpeg per convertirlo (--ffmpeg)")
                continue
            gia[n["sorgente"]] = n
        with open(indice_f, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, ["file", "parola", "attore", "mano", "categoria", "sorgente"], delimiter=";")
            w.writeheader()
            for r in sorted(gia.values(), key=lambda x: x["file"]):
                w.writerow({k: r.get(k, "") for k in w.fieldnames})

    # quanti attori per segno (obiettivo: almeno 5)
    conta = defaultdict(int)
    for p, s in per_parola.items():
        conta[min(len(s), 5)] += 1
    print("\nParole del dizionario_lis per numero di attori (tutti, librerie comprese):")
    for n in sorted(conta):
        print(f"  {n}{'+' if n == 5 else ' '} attori: {conta[n]} segni")
    for p in problemi:
        print("  ! " + p)
    print("\nModalita' prova: niente copiato." if a.prova else f"\nFatto. Elenco completo: {indice_f}")


if __name__ == "__main__":
    main()
