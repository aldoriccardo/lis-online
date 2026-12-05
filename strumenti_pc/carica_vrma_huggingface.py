"""
carica_vrma_huggingface.py  -  SUL TUO PC. Carica le animazioni .vrma su Hugging Face (gratis)
e scrive gli elenchi che servono alla versione online.

COSA FA
  1. Per ogni lingua scelta prepara una cartella "da_caricare" con i file divisi in 256
     sottocartelle (Hugging Face accetta al massimo 10.000 file per cartella; la LIS ne ha 20.000).
     I file NON vengono copiati: si usano "collegamenti" (hard link), quindi non serve altro spazio
     sul disco (se il disco non li permette, i file vengono copiati).
  2. Scrive  elenco_vrma\\<lingua>.txt  (i nomi delle animazioni) e  elenco_vrma\\indirizzi.json
     nella cartella dell'app: questi file vanno caricati su GitHub insieme all'app.
  3. Carica la cartella su Hugging Face. Se si interrompe (internet, PC spento) basta
     rilanciare lo stesso comando: riparte da dove era arrivato.

PRIMA (una volta sola), nel Prompt dei comandi:
    venv\\Scripts\\python.exe -m pip install -U huggingface_hub
    venv\\Scripts\\hf.exe auth login          (incolla il token "Write" di Hugging Face)

USO (dalla cartella con app.py):
    venv\\Scripts\\python.exe strumenti_pc\\carica_vrma_huggingface.py ^
        --vrma "H:\\NuovaLIS\\flask_app\\static\\vrma" ^
        --dataset TUO_NOME/lis-vrma-1 --lingue lis bsl rsl lsf dgs

    venv\\Scripts\\python.exe strumenti_pc\\carica_vrma_huggingface.py ^
        --vrma "H:\\NuovaLIS\\flask_app\\static\\vrma" ^
        --dataset TUO_NOME/lis-vrma-2 --lingue asl lse lgp libras arsl psl jsl hksl tsl ksl csl

    Con  --solo-elenchi  scrive solo gli elenchi, senza caricare niente (per provare).
"""
import argparse
import hashlib
import json
import os
import shutil
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)


def sottocartella(nome_file):
    # DEVE essere uguale a vrma_online.sottocartella()
    return hashlib.md5(nome_file.encode("utf-8")).hexdigest()[:2]


def cartella_lingua(vrma, lingua):
    """static/vrma/<lingua>/ ; per la LIS anche direttamente static/vrma/ (come nell'app)."""
    sotto = os.path.join(vrma, lingua)
    if os.path.isdir(sotto):
        return sotto
    if lingua == "lis" and any(f.lower().endswith(".vrma") for f in os.listdir(vrma)):
        return vrma
    return None


def collega(da, a):
    if os.path.exists(a):
        return
    try:
        os.link(da, a)
    except OSError:
        shutil.copy2(da, a)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vrma", required=True, help="la cartella static\\vrma del PC")
    ap.add_argument("--dataset", required=True, help="TUO_NOME/nome-dataset su Hugging Face")
    ap.add_argument("--lingue", nargs="+", required=True, help="es. lis asl bsl")
    ap.add_argument("--appoggio", default=None,
                    help="cartella di lavoro (stesso disco dei .vrma). Predefinita: <vrma>\\..\\da_caricare_<dataset>")
    ap.add_argument("--solo-elenchi", action="store_true", help="non carica niente, scrive solo gli elenchi")
    a = ap.parse_args()

    vrma = os.path.abspath(a.vrma)
    nome_dataset = a.dataset.strip().strip("/")
    appoggio = a.appoggio or os.path.join(os.path.dirname(vrma), "da_caricare_" + nome_dataset.replace("/", "_"))
    elenchi = os.path.join(RADICE, "elenco_vrma")
    os.makedirs(elenchi, exist_ok=True)
    f_indirizzi = os.path.join(elenchi, "indirizzi.json")
    indirizzi = {}
    if os.path.exists(f_indirizzi):
        with open(f_indirizzi, encoding="utf-8-sig") as f:
            indirizzi = json.load(f)
    url = f"https://huggingface.co/datasets/{nome_dataset}/resolve/main"

    for lingua in a.lingue:
        lingua = lingua.lower()
        cart = cartella_lingua(vrma, lingua)
        if not cart:
            print(f"  {lingua}: nessuna cartella {os.path.join(vrma, lingua)} - saltata")
            continue
        nomi = []
        for f in sorted(os.listdir(cart)):
            sorgente = os.path.join(cart, f)
            if not os.path.isfile(sorgente):
                continue
            if f.lower().endswith(".vrma"):
                dest = os.path.join(appoggio, lingua, sottocartella(f))
                nomi.append(f[:-5])
            elif f.lower().endswith(".json"):          # _mano.json e simili: nella cartella della lingua
                dest = os.path.join(appoggio, lingua)
            else:
                continue
            os.makedirs(dest, exist_ok=True)
            collega(sorgente, os.path.join(dest, f))
        with open(os.path.join(elenchi, lingua + ".txt"), "w", encoding="utf-8", newline="\n") as out:
            out.write("\n".join(nomi) + "\n")
        indirizzi[lingua] = url
        print(f"  {lingua}: {len(nomi)} animazioni pronte")

    with open(f_indirizzi, "w", encoding="utf-8") as f:
        json.dump(indirizzi, f, ensure_ascii=False, indent=1)
    print(f"Elenchi scritti in {elenchi}  (da caricare su GitHub nella cartella elenco_vrma)")

    if a.solo_elenchi:
        return
    try:
        from huggingface_hub import HfApi
    except ImportError:
        sys.exit("Manca huggingface_hub:  venv\\Scripts\\python.exe -m pip install -U huggingface_hub")
    api = HfApi()
    api.create_repo(nome_dataset, repo_type="dataset", private=False, exist_ok=True)
    print(f"Caricamento di {appoggio} su https://huggingface.co/datasets/{nome_dataset} ...")
    print("(puo' durare molte ore; se si interrompe, rilancia lo stesso comando)")
    api.upload_large_folder(repo_id=nome_dataset, repo_type="dataset", folder_path=appoggio)
    print("Caricamento finito. Puoi cancellare la cartella", appoggio,
          "(i .vrma originali restano dove sono).")


if __name__ == "__main__":
    main()
