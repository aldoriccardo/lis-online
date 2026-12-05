"""
verifica.py  -  Controlla che il progetto sia pronto, lingua per lingua.

Uso:   python verifica.py            (tutte le lingue con un database)
       python verifica.py lis lsf    (solo alcune)

Controlla, in ordine:
  1. librerie Python e modelli spaCy installati
  2. MySQL raggiungibile
  3. per ogni lingua dei segni: database, numero di segni/lemmi/lettere, animazioni .vrma
  4. una frase di prova tradotta in glosse, con le parole senza segno
  5. l'avatar (config.AVATAR_FILE)
Alla fine stampa un riepilogo con OK / ATTENZIONE / ERRORE.
"""
import importlib
import os
import sys

import config
import profili

OK, ATT, ERR = "OK ", "ATTENZIONE", "ERRORE"
esiti = []

# frasi di prova nella lingua scritta di ogni lingua dei segni
FRASI = {"it": "Domani vado in montagna con mio fratello.",
         "fr": "Demain je vais à la montagne avec mon frère.",
         "es": "Mañana voy a la montaña con mi hermano.",
         "en": "Tomorrow I will go to the mountains with my brother.",
         "de": "Morgen fahre ich mit meinem Bruder in die Berge.",
         "pt": "Amanhã vou à montanha com o meu irmão.",
         "ru": "Завтра я поеду в горы с братом."}


def esito(livello, cosa, dettaglio=""):
    esiti.append((livello, cosa))
    print(f"  [{livello:<10}] {cosa}" + (f"  - {dettaglio}" if dettaglio else ""))


def main():
    scelte = [a.lower() for a in sys.argv[1:]]
    print("\n1) Librerie Python")
    for mod in ("flask", "pymysql", "spacy", "simplemma", "numpy"):
        try:
            importlib.import_module(mod)
            esito(OK, mod)
        except ImportError:
            esito(ERR, mod, f"manca: pip install {mod}")
    try:
        importlib.import_module("spacy_lookups_data")
        esito(OK, "spacy-lookups-data")
    except ImportError:
        esito(ATT, "spacy-lookups-data", "serve per riparare i nomi (LSF) e per i verbi tedeschi")

    print("\n2) MySQL")
    import crea_database
    try:
        crea_database._connetti().close()
        esito(OK, f"MySQL su {config.MYSQL.get('host')}:{config.MYSQL.get('port', 3306)}")
    except SystemExit as e:
        esito(ERR, "MySQL", str(e).strip())
        return riepilogo()
    except Exception as e:
        esito(ERR, "MySQL", f"{type(e).__name__}: {e}")
        return riepilogo()

    print("\n3) Lingue dei segni")
    import spacy.util
    from app import cartella_vrma
    for codice, prof in profili.LINGUE_SEGNI.items():
        if scelte and codice not in scelte:
            continue
        db = prof.get("database", codice)
        if not crea_database.esiste(db):
            if scelte:
                esito(ERR, f"{codice.upper()}: database '{db}' non esiste", "lancia carica_dizionari.bat")
            continue
        print(f"\n  --- {prof['nome']}  (database '{db}')")
        scritta = prof["lingua_scritta"]
        # lingue senza modello spaCy (JSL, HKSL, TSL: lettura per caratteri): niente controllo del modello
        modello = profili.LINGUE_PARLATE.get(scritta, {}).get("spacy")
        if modello and not spacy.util.is_package(modello):
            esito(ERR, f"{codice.upper()}: modello spaCy {modello}", f"python -m spacy download {modello}")
            continue
        try:
            from dizionario import Dizionario
            import strutturatore
            d = Dizionario(lingua_segni=codice)
        except Exception as e:
            esito(ERR, f"{codice.upper()}: dizionario", f"{type(e).__name__}: {e}")
            continue
        n_lettere = len(d.lettere)
        esito(OK if d.voci else ERR, f"{codice.upper()}: {len(d.voci)} parole nel dizionario")
        esito(OK if n_lettere >= 20 else ATT, f"{codice.upper()}: {n_lettere} lettere dell'alfabeto manuale",
              "" if n_lettere >= 20 else "lo spelling dei nomi propri non sara' possibile per tutte le lettere")
        cart, _ = cartella_vrma(codice)
        n_vrma = len([f for f in os.listdir(cart) if f.endswith(".vrma")]) if os.path.isdir(cart) else 0
        esito(OK if n_vrma else ATT, f"{codice.upper()}: {n_vrma} animazioni .vrma",
              "" if n_vrma else f"l'avatar non potra' segnare: metti le .vrma in {cart}")
        frase = FRASI.get(scritta)
        if frase:
            try:
                r = strutturatore.struttura(frase, d)
                print(f"      frase : {frase}")
                print(f"      glosse: {r['glosse']}")
                if r["mancanti"]:
                    print(f"      senza segno: {', '.join(r['mancanti'])}")
                con_anim = sum(1 for n in r["playlist"] if n.get("codice") and
                               os.path.exists(os.path.join(cart, n["codice"] + ".vrma")))
                print(f"      segni con animazione: {con_anim} su {len(r['playlist'])}")
                esito(OK, f"{codice.upper()}: traduzione di prova")
            except Exception as e:
                esito(ERR, f"{codice.upper()}: traduzione di prova", f"{type(e).__name__}: {e}")

    print("\n4) Avatar")
    av = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", config.AVATAR_FILE)
    esito(OK if os.path.exists(av) else ERR, f"avatar {config.AVATAR_FILE}",
          "" if os.path.exists(av) else f"file non trovato: {av}")
    riepilogo()


def riepilogo():
    print("\n================ RIEPILOGO ================")
    for liv in (ERR, ATT):
        righe = [c for l, c in esiti if l == liv]
        if righe:
            print(f"{liv}: {len(righe)}")
            for c in righe:
                print(f"   - {c}")
    if not any(l in (ERR, ATT) for l, _ in esiti):
        print("Tutto a posto.")
    print("\nPoi avvia l'app:  python app.py   e apri  http://localhost:5000/stato")


if __name__ == "__main__":
    main()
