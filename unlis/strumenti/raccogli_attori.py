#!/usr/bin/env python3
"""
raccogli_attori.py  -  Prepara per la unLIS i video di TUTTI gli attori, presi da UNA cartella:

    <radice>\\<attore>\\<parola>.mp4        es.  Vocabolari_it\\Erika\\grazie.mp4
    <radice>\\<attore>\\<parola>_2.mp4      seconda versione dello stesso segno

  - ogni sottocartella e' un attore (il nome lo decide chi la crea)
  - le sottocartelle che iniziano con "_" e la libreria base (--base) sono escluse
  - <attore>\\_attore.json (facoltativo): {"nome": ..., "mano": "DX"|"SX"|"misto", ...}

I video vengono copiati (o collegati, se sullo stesso disco) in --out con i nomi che
crea_dizionario_unlis.py capisce:  grazie_101.mp4, grazie_102.mp4 ...  L'elenco e' in _indice.csv
(file;parola;attore;mano;categoria;sorgente) e la "sorgente" e' scritta RELATIVA alla radice
(<attore>/<file>): se la radice si sposta su un altro disco non si rifa' niente.

Si puo' rilanciare quante volte si vuole:
  - copia solo i video nuovi
  - i video IDENTICI a quelli della libreria base non vengono copiati (sono gia' nella unLIS)
  - PRIVACY: se un video o la cartella di un attore non c'e' piu', la sua copia in --out e il suo
    JSON in --json vengono cancellati (al prossimo dizionario della unLIS non c'e' piu').

Uso (dalla cartella flask_app):
  ..\\venv\\Scripts\\python.exe unlis\\strumenti\\raccogli_attori.py --radice H:\\NuovaLIS\\Vocabolari_it
        --base H:\\NuovaLIS\\Vocabolari_it\\vocabolario_originario
        --out H:\\NuovaLIS\\ESEMPI_ATTORI\\VIDEO --json H:\\NuovaLIS\\ESEMPI_ATTORI\\JSON   [--prova]
"""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from collections import defaultdict, Counter

ESTENSIONI = (".mp4", ".webm", ".mov", ".mkv", ".avi")
CAMPI = ["file", "parola", "attore", "mano", "categoria", "sorgente"]


def parola_da_file(stem):
    """'grazie' / 'grazie_2' / 'rosso_90' / 'valle_d_aosta' -> 'grazie' / 'grazie' / 'rosso' / 'valle d aosta'."""
    s = unicodedata.normalize("NFC", stem)
    s = re.sub(r"_(9\d|\d)$", "", s)
    return s.replace("_", " ").strip()


def nome_base(parola):
    """Nome di file per la glossa (spazi veri, minuscole: come nella libreria LIS)."""
    p = unicodedata.normalize("NFC", parola).strip().lower()
    p = re.sub(r'[<>:"/\\|?*]', " ", p)
    return re.sub(r"\s+", " ", p).strip(" .") or "parola"


def main():
    ap = argparse.ArgumentParser(description="cartelle degli attori -> video per la unLIS")
    ap.add_argument("--radice", required=True, help="cartella che contiene una sottocartella per attore")
    ap.add_argument("--base", default="", help="libreria da cui sono nati i JSON della LIS (esclusa, e usata per "
                                              "non copiare i video identici)")
    ap.add_argument("--out", required=True, help="cartella delle copie per la unLIS")
    ap.add_argument("--json", default="", help="cartella dei JSON delle copie (per cancellare quelli tolti)")
    ap.add_argument("--ffmpeg", default=None, help="ffmpeg.exe (serve solo per i video non .mp4)")
    ap.add_argument("--attore", action="append", default=[], metavar="NOME=CARTELLA",
                    help="un attore e la sua cartella (ripetibile, da configDizionario.py): se c'e', si usano SOLO questi")
    ap.add_argument("--prova", action="store_true", help="mostra cosa farebbe, senza cambiare niente")
    a = ap.parse_args()

    radice = os.path.abspath(a.radice)
    base = os.path.abspath(a.base) if a.base else ""
    if not os.path.isdir(radice):
        sys.exit(f"Non trovo la cartella degli attori: {radice}")

    # --- gli attori
    attori = []
    for voce in a.attore:
        nome, _, cart = voce.partition("=")
        if not os.path.isdir(cart):
            sys.exit(f"La cartella dell'attore «{nome}» non esiste: {cart}")
        info = {}
        try:
            with open(os.path.join(cart, "_attore.json"), encoding="utf-8") as f:
                info = json.load(f)
        except (OSError, ValueError):
            pass
        attori.append((nome, cart, info))
    for e in ([] if a.attore else sorted(os.scandir(radice), key=lambda x: x.name.lower())):
        if not e.is_dir() or e.name.startswith((".", "_")):
            continue
        if base and os.path.normcase(os.path.normpath(e.path)) == os.path.normcase(os.path.normpath(base)):
            continue
        info = {}
        try:
            with open(os.path.join(e.path, "_attore.json"), encoding="utf-8") as f:
                info = json.load(f)
        except (OSError, ValueError):
            pass
        attori.append((e.name, e.path, info))
    print(f"Cartella degli attori: {radice}")
    print(("Attori (da configDizionario.py): " if a.attore else "Attori trovati: ")
          + f"{len(attori)}  ({', '.join(n for n, _, _ in attori)})")
    if base:
        print(f"Libreria base (esclusa): {base}" + ("" if os.path.isdir(base) else "   ! NON TROVATA"))

    # --- indice delle copie gia' fatte
    os.makedirs(a.out, exist_ok=True)
    indice_f = os.path.join(a.out, "_indice.csv")
    gia, usati = {}, defaultdict(set)
    if os.path.isfile(indice_f):
        with open(indice_f, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f, delimiter=";"):
                gia[r["sorgente"]] = r
                m = re.match(r"(.*)_(\d+)$", os.path.splitext(r["file"])[0])
                if m:
                    usati[m.group(1)].add(int(m.group(2)))

    # --- video della libreria base: per dimensione (impronta solo quando serve)
    per_dim = defaultdict(list)
    if base and os.path.isdir(base):
        for f in os.scandir(base):
            if f.is_file() and f.name.lower().endswith(ESTENSIONI):
                per_dim[f.stat().st_size].append(f.path)
    impronte = {}

    def impronta(p):
        if p not in impronte:
            h = hashlib.sha1()
            with open(p, "rb") as fh:
                for blocco in iter(lambda: fh.read(1 << 20), b""):
                    h.update(blocco)
            impronte[p] = h.hexdigest()
        return impronte[p]

    def uguale_alla_base(src):
        cand = per_dim.get(os.path.getsize(src), [])
        if not cand:
            return False
        try:
            if any(os.path.samefile(src, c) for c in cand):
                return True
        except OSError:
            pass
        i = impronta(src)
        return any(impronta(c) == i for c in cand)

    # --- i video di ogni attore
    presenti, nuovi = set(), []
    per_attore = Counter()
    uguali = Counter()
    for nome, cart, info in attori:
        for f in sorted(os.scandir(cart), key=lambda x: x.name):
            if not f.is_file() or not f.name.lower().endswith(ESTENSIONI) or f.name.startswith("_"):
                continue
            sorg = f"{nome}/{f.name}"
            presenti.add(sorg)
            per_attore[nome] += 1
            if sorg in gia:
                continue
            if uguale_alla_base(f.path):
                uguali[nome] += 1
                continue
            parola = parola_da_file(os.path.splitext(f.name)[0])
            stem = nome_base(parola)
            k = 101
            while k in usati[stem]:
                k += 1
            usati[stem].add(k)
            nuovi.append({"file": f"{stem}_{k}.mp4", "parola": parola, "attore": nome,
                          "mano": info.get("mano", ""), "categoria": "attore", "sorgente": sorg, "_src": f.path})

    # --- PRIVACY: copie di video che non ci sono piu' (attore o video cancellato)
    tolti = [r for s, r in gia.items() if s not in presenti]

    print()
    for nome, _, _ in attori:
        print(f"  {nome:30s} {per_attore[nome]:6d} video" +
              (f"   ({uguali[nome]} identici alla libreria base: gia' nella unLIS)" if uguali[nome] else ""))
    print(f"\nGia' copiati: {len(gia) - len(tolti)}   nuovi da copiare: {len(nuovi)}   "
          f"da togliere (non ci sono piu'): {len(tolti)}")
    for n in nuovi[:10]:
        print(f"  + {n['sorgente']}  ->  {n['file']}")
    if len(nuovi) > 10:
        print(f"  + ... altri {len(nuovi) - 10}")
    for r in tolti[:10]:
        print(f"  - {r['sorgente']}  (copia {r['file']})")
    if len(tolti) > 10:
        print(f"  - ... altri {len(tolti) - 10}")
    if a.prova:
        print("\nModalita' prova: niente cambiato.")
        return

    # cancella le copie e i JSON dei video tolti
    for r in tolti:
        stem = os.path.splitext(r["file"])[0]
        for p in [os.path.join(a.out, r["file"])] + ([os.path.join(a.json, stem + ".json")] if a.json else []):
            try:
                os.remove(p)
            except FileNotFoundError:
                pass
            except OSError as e:
                print(f"  ! non riesco a cancellare {p}: {e}")
        gia.pop(r["sorgente"], None)

    ff = a.ffmpeg or shutil.which("ffmpeg")
    problemi = []
    for i, n in enumerate(nuovi, 1):
        src, dst = n.pop("_src"), os.path.join(a.out, n["file"])
        try:
            if src.lower().endswith(".mp4"):
                try:
                    os.link(src, dst)                 # stesso disco: nessuno spazio in piu'
                except OSError:
                    shutil.copy2(src, dst)
            elif ff:
                rc = subprocess.run([ff, "-loglevel", "error", "-y", "-i", src, "-an", "-c:v", "libx264",
                                     "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "veryfast", dst]).returncode
                if rc != 0:
                    raise OSError("conversione non riuscita")
            else:
                raise OSError("non e' .mp4 e manca ffmpeg per convertirlo")
        except OSError as e:
            problemi.append(f"{n['sorgente']}: {e}")
            continue
        gia[n["sorgente"]] = n
        if i % 500 == 0:
            print(f"  copiati {i}/{len(nuovi)}")

    with open(indice_f + ".tmp", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, CAMPI, delimiter=";")
        w.writeheader()
        for r in sorted(gia.values(), key=lambda x: x["file"]):
            w.writerow({k: r.get(k, "") for k in CAMPI})
    os.replace(indice_f + ".tmp", indice_f)

    # quanti attori per parola (copie per la unLIS + libreria base)
    per_parola = defaultdict(set)
    for r in gia.values():
        per_parola[nome_base(r["parola"])].add(r["attore"])
    if per_dim:
        for lst in per_dim.values():
            for p in lst:
                per_parola[nome_base(parola_da_file(os.path.splitext(os.path.basename(p))[0]))].add("_base")
    conta = Counter(min(len(s), 5) for s in per_parola.values())
    print("\nParole per numero di attori (libreria base compresa):")
    for k in sorted(conta):
        print(f"  {k}{'+' if k == 5 else ' '} attori: {conta[k]}")
    for p in problemi:
        print("  ! " + p)
    print(f"\nFatto. Elenco completo: {indice_f}")


if __name__ == "__main__":
    main()
