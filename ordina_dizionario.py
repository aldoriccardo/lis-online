r"""
ordina_dizionario.py - mette in ordine i video del dizionario (nomi tipo SpreadTheSign).

Nomi di partenza:   lemma [nota]_GRUPPO_INDICE.mp4
    giallo [variante 3]_584_2.mp4      -> lemma giallo,  senso 584, variante 3
    gestire [dirigere o amministrare]_589_0.mp4
    coda [fila di persone]_6879_0.mp4  e  coda [parte posteriore di animale]_7169_0.mp4  -> 2 sensi
    Comune [sostantivo, ente territoriale locale, variante 2]_8642_1.mp4
GRUPPO = un significato (senso) del lemma;  INDICE = le varianti dello stesso significato.

Nomi di arrivo (quelli che importa_segni.py / carica_dizionari.bat gia' capiscono):
    senso principale:   perdere.mp4, perdere_1.mp4, perdere_2.mp4 ...   (le varianti: _1 = seconda versione)
    altri sensi:        coda (parte posteriore di animale).mp4, comune (ente territoriale locale)_1.mp4
    La spiegazione tra parentesi finisce nella colonna 'significato' del database: il traduttore
    preferisce il segno senza parentesi e usa gli altri quando gli indizi della frase li indicano.
    Tutti i video sono anche esempi in piu' per la unLIS.
Niente si perde: indice_segni.csv (si apre con Excel) dice per ogni file
    codice; lemma; senso (spiegazione); gruppo; variante; principale; nome originale.

Senso principale: quello con il numero di gruppo piu' basso (in SpreadTheSign i numeri bassi sono
il vocabolario di base: es. "come" 477 = avverbio interrogativo).
I file senza _GRUPPO_INDICE (A.mp4, bb.mp4 ... alfabeto) restano con il loro nome.
Per cambiarlo: in indice_segni.csv metti "si" nella colonna principale del senso giusto e rilancia
con  --indice indice_segni.csv  (i nomi vengono ricalcolati).

Uso:
    python ordina_dizionario.py --da "CARTELLA_VIDEO" --a "CARTELLA_NUOVA"            (prova: scrive solo l'indice)
    python ordina_dizionario.py --da "CARTELLA_VIDEO" --a "CARTELLA_NUOVA" --applica  (crea i video rinominati)
I video originali non vengono mai toccati: nella cartella nuova vanno copie (o collegamenti, se sullo stesso disco).
"""
import argparse, csv, os, re, shutil, sys, unicodedata
from collections import defaultdict
from pathlib import Path

NOME = re.compile(r"^(?P<lemma>.*?)(?:\s*\[(?P<nota>[^\]]*)\])?_(?P<g>\d+)_(?P<i>\d+)$")
VAR = re.compile(r"(?:^|,\s*)(?:variante(?: segno)?(?:\s*(?P<n>\d+))?|primo segno)\s*$", re.I)
PAR = re.compile(r"^(?P<l>.*?)\s*\((?P<p>[^)]*)\)\s*$")
VIETATI = re.compile(r'[<>:"/\\|?*]')


def chiave(s):
    return unicodedata.normalize("NFC", s).strip().lower()


def pulisci_lemma(lemma):
    """Toglie ! ? finali e mette il contenuto tra parentesi tonde nella spiegazione."""
    extra = ""
    m = PAR.match(lemma)
    if m and m["l"]:
        lemma, extra = m["l"], m["p"]
    lemma = re.sub(r"[!?¡¿]+$", "", lemma).strip()
    lemma = VIETATI.sub("", lemma).strip().rstrip(".")
    return lemma, extra


def leggi(cartella):
    voci = []
    for f in sorted(Path(cartella).rglob("*.mp4")):
        m = NOME.match(f.stem)
        if not m:
            # A.mp4, bb.mp4 ... (alfabeto e simili): nome lasciato com'e', fuori dai lemmi
            voci.append(dict(file=f, lemma=f.stem, senso="", gruppo=None, indice=0, mostra=f.stem, fisso=True))
            continue
        nota = (m["nota"] or "").strip()
        senso = VAR.sub("", nota).strip(" ,") if VAR.search(nota) else nota
        lemma, extra = pulisci_lemma(m["lemma"].strip())
        if extra:
            senso = f"{extra}, {senso}" if senso else extra
        voci.append(dict(file=f, lemma=lemma, senso=senso, gruppo=int(m["g"]), indice=int(m["i"]), mostra=m["lemma"].strip()))
    return voci


def assegna(voci, principali=None):
    """Dà a ogni video il nome nuovo (codice). principali: {lemma: gruppo scelto a mano}."""
    per_lemma = defaultdict(list)
    fissi = set()
    for v in voci:
        if v.get("fisso"):
            v.update(codice=v["file"].stem, variante=1, principale="si", n_sensi=1)
            per_lemma["\0" + v["file"].stem].append(v)      # chiave a parte: non si mescola con i lemmi
            fissi.add(v["file"].stem.lower())
        else:
            per_lemma[chiave(v["lemma"])].append(v)
    usati = set(fissi)                       # Windows non distingue A.mp4 da a.mp4
    for k, lista in per_lemma.items():
        if k.startswith("\0"):
            continue
        gruppi = defaultdict(list)
        for v in lista:
            gruppi[v["gruppo"]].append(v)
        scelto = principali.get(k) if principali else None
        ordine = sorted(gruppi, key=lambda g: (0 if scelto is not None and str(g) == str(scelto) else 1, g))
        contatori = {}                       # nome base -> quante versioni ha gia'
        for j, g in enumerate(ordine):
            for var, v in enumerate(sorted(gruppi[g], key=lambda x: (x["indice"], x["file"].name)), 1):
                lemma = v["lemma"]
                senso = re.sub(r"[()\[\]]", "", VIETATI.sub(" ", v["senso"])).strip(" ,.")
                # senso principale: nome semplice (il traduttore lo preferisce);
                # gli altri sensi: 'lemma (spiegazione)' -> colonna 'significato' del database
                if j == 0 and f"{lemma}".lower() not in fissi:
                    base = lemma
                else:
                    base = f"{lemma} ({senso})" if senso else lemma
                n = contatori.get(base.lower(), 0)
                codice = base if n == 0 else f"{base}_{n}"     # _1 = seconda versione, _2 = terza ...
                while codice.lower() in usati:
                    n += 1
                    codice = f"{base}_{n}"
                contatori[base.lower()] = n + 1
                usati.add(codice.lower())
                v["codice"] = codice
                v["variante"] = var
                v["principale"] = "si" if j == 0 else ""
                v["n_sensi"] = len(gruppi)
    return per_lemma


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--da", required=True, help="cartella dei video originali (anche con sottocartelle)")
    ap.add_argument("--a", required=True, help="cartella nuova dove mettere i video rinominati")
    ap.add_argument("--applica", action="store_true", help="crea davvero i video (senza: solo indice)")
    ap.add_argument("--indice", help="indice_segni.csv corretto a mano: rispetta la colonna 'principale'")
    a = ap.parse_args()
    da, dest = Path(a.da), Path(a.a)
    if not da.is_dir():
        sys.exit(f"Non trovo la cartella {da}")
    if dest.resolve() == da.resolve():
        sys.exit("La cartella nuova deve essere diversa da quella dei video originali.")
    voci = leggi(da)
    if not voci:
        sys.exit("Nessun .mp4 trovato.")
    principali = {}
    if a.indice:
        with open(a.indice, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh, delimiter=";"):
                if r.get("principale", "").strip().lower() in ("si", "sì", "x", "1") and r.get("gruppo"):
                    principali.setdefault(chiave(r["lemma"]), r["gruppo"])
    per_lemma = assegna(voci, principali)

    dest.mkdir(parents=True, exist_ok=True)
    indice = dest / "indice_segni.csv"
    with open(indice, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["codice", "lemma", "senso", "gruppo", "variante", "principale", "sensi_del_lemma", "file_originale"])
        # ordine: per lemma, poi senso principale, poi gli altri
        for k in sorted(per_lemma, key=lambda x: x.lstrip("\0").lower()):
            for v in sorted(per_lemma[k], key=lambda x: (x["principale"] != "si", x["gruppo"] or 0, x["variante"])):
                w.writerow([v["codice"], v["mostra"], v["senso"], v["gruppo"] or "", v["variante"],
                            v["principale"], v["n_sensi"], str(v["file"].relative_to(da))])

    n_sensi = sum(1 for l in per_lemma.values() if len({v["gruppo"] for v in l}) > 1)
    n_var = sum(1 for l in per_lemma.values() if len(l) > 1)
    print(f"Video: {len(voci)}   parole (lemmi): {len(per_lemma)}")
    print(f"  parole con piu' video: {n_var}   di cui con piu' SIGNIFICATI diversi: {n_sensi}")
    print(f"Indice scritto in: {indice}")

    if not a.applica:
        print("\nProva: nessun video creato. Controlla l'indice con Excel, poi rilancia con  --applica")
        return
    fatti = gia = 0
    for v in voci:
        out = dest / (v["codice"] + ".mp4")
        if out.exists() and out.stat().st_size == v["file"].stat().st_size:
            gia += 1
            continue
        if out.exists():
            out.unlink()
        try:
            os.link(v["file"], out)          # stesso disco: nessuno spazio in piu'
        except OSError:
            shutil.copy2(v["file"], out)
        fatti += 1
    print(f"\nVideo creati: {fatti}   gia' presenti: {gia}   in {dest}")


if __name__ == "__main__":
    main()
