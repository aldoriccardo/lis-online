"""Prova il chunker su un elenco di frasi.
Uso: python test_chunker.py                         (frasi di esempio)
     python test_chunker.py frasi.txt               (le tue frasi, una per riga)
     python test_chunker.py frasi.txt JSON_LIBRARY  (+ espressioni di piu' parole dal dizionario)"""
import sys
import chunker

FRASI = [
    "Domani vado in montagna.",
    "Domani devo andare dal medico perché non sto bene.",
    "Ho fatto riparare la macchina e sono tornato a casa.",
    "Marco è stanco ma vuole uscire con gli amici.",
    "Il libro che mi hai regalato è stato letto da tutti.",
    "Lascia giocare i bambini!",
    "Sto mangiando una mela.",
    "Vorrei che tu venissi con me.",
    "Quando arriverai a Roma, chiamami.",
    "Buongiorno a tutti!",
    "Dove andate domani?",
    "Se piove, non usciamo e restiamo a casa a guardare un film.",
    "Mia madre mi ha fatto mangiare la verdura.",
    "Non posso venire perché devo lavorare.",
    "Ieri sera abbiamo mangiato la pizza e poi siamo andati al cinema.",
    "Mi puoi dire che ore sono?",
    "Il medico ha detto che devo riposare.",
    "Mentre leggevo, mio fratello guardava la televisione.",
]

if __name__ == "__main__":
    frasi = open(sys.argv[1], encoding="utf-8").read().splitlines() if len(sys.argv) > 1 else FRASI
    if len(sys.argv) > 2:
        mp = chunker.imposta_multiparola(sys.argv[2])
        print(f"Espressioni di piu' parole caricate: {len(mp)}")
    for f in frasi:
        if f.strip():
            chunker.stampa(chunker.dividi(f))
