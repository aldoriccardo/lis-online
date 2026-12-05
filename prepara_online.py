"""
prepara_online.py  -  Lo lancia Render durante il "build" (non serve lanciarlo a mano).

Per ogni lingua dei segni prepara una copia gia' analizzata delle espressioni di piu' parole
(dati_online/pronti/*.pkl): cosi' online la prima traduzione e' molto piu' veloce.
Ogni lingua in un processo a parte, per non usare troppa memoria.
"""
import os
import subprocess
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
os.environ["LIS_ONLINE"] = "1"

if len(sys.argv) > 1:          # una sola lingua (chiamato da qui sotto)
    sys.path.insert(0, QUI)
    from dizionario import Dizionario
    Dizionario(lingua_segni=sys.argv[1])
    sys.exit(0)

sys.path.insert(0, QUI)
import profili            # noqa: E402
import vrma_online        # noqa: E402

errori = 0
for codice, prof in profili.LINGUE_SEGNI.items():
    db = prof.get("database", codice)
    if prof.get("abilitata", True) is False or not os.path.exists(vrma_online.file_dizionario(db)):
        print(f"  {codice}: saltata (manca dati_online/{db}.json.gz)")
        continue
    r = subprocess.run([sys.executable, os.path.abspath(__file__), codice], cwd=QUI)
    if r.returncode:
        errori += 1
        print(f"  {codice}: ERRORE nel dizionario di questa lingua (vedi i messaggi sopra)")
print("Preparazione finita." + (f" Lingue con errori: {errori}" if errori else ""))
