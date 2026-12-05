"""
importa_equivalenze.py  -  Carica nel database di una lingua dei segni le EQUIVALENZE:
modi di dire che si segnano con un altro segno o con piu' segni in fila.

    domani l'altro = dopodomani          tv = televisione
    pasado mañana  = mañana + después    (con '+': piu' segni uno dopo l'altro)

Le liste sono in  db/equivalenze/<lingua scritta>.txt  (it.txt per la LIS, fr.txt per la LSF, ...):
le puoi modificare con il Blocco note e rilanciare questo script. Si possono anche aggiungere
a mano in phpMyAdmin, tabella 'equivalenze' del database della lingua.

Uso:
    python importa_equivalenze.py --lingua lis
    python importa_equivalenze.py --tutte
    python importa_equivalenze.py --lingua lsf --file mie_equivalenze.txt
Alla fine dice quali sostituti NON hanno un segno nel dizionario (da correggere).
"""
import argparse
import os
import unicodedata

import profili
import crea_database
from multiparola import norma

QUI = os.path.dirname(os.path.abspath(__file__))
CARTELLA = os.path.join(QUI, "..", "db", "equivalenze")


def leggi_file(percorso):
    voci = []
    with open(percorso, encoding="utf-8-sig") as f:
        for n, riga in enumerate(f, 1):
            riga = unicodedata.normalize("NFC", riga.strip())
            if not riga or riga.startswith("#"):
                continue
            if "=" not in riga:
                print(f"    ! riga {n} ignorata (manca '='): {riga}")
                continue
            esp, sost = (x.strip() for x in riga.split("=", 1))
            if esp and sost:
                voci.append((esp, sost))
    return voci


def importa(lingua, percorso=None):
    prof = profili.segni(lingua)
    scritta = prof["lingua_scritta"]
    percorso = percorso or os.path.join(CARTELLA, f"{scritta}.txt")
    db = crea_database.nome_db(lingua)
    print(f"\n=== {lingua.upper()} - {os.path.normpath(percorso)} -> database '{db}'")
    if not os.path.exists(percorso):
        print("    nessun file di equivalenze per questa lingua")
        return
    if not crea_database.esiste(db):
        print(f"    ! il database '{db}' non esiste")
        return
    crea_database.crea(lingua)              # aggiunge la tabella 'equivalenze' ai database creati prima
    voci = leggi_file(percorso)
    con = crea_database._connetti(db)
    with con.cursor() as cur:
        for esp, sost in voci:
            cur.execute("""INSERT INTO equivalenze (espressione, sostituto) VALUES (%s, %s)
                           ON DUPLICATE KEY UPDATE sostituto = VALUES(sostituto)""", (esp, sost))
        con.commit()
        cur.execute("SELECT DISTINCT chiave FROM lemmi")
        chiavi = {r[0] for r in cur.fetchall()}
    con.close()
    print(f"    {len(voci)} equivalenze caricate")
    for esp, sost in voci:
        mancano = [p.strip() for p in sost.split("+") if norma(p) not in chiavi]
        if mancano:
            print(f"    ! '{esp} = {sost}': nel dizionario non c'e' il segno di {', '.join(mancano)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lingua", nargs="+")
    ap.add_argument("--tutte", action="store_true")
    ap.add_argument("--file", help="file di equivalenze diverso da quello standard")
    a = ap.parse_args()
    lingue = list(profili.LINGUE_SEGNI) if a.tutte else (a.lingua or [])
    if not lingue:
        ap.error("usa --lingua CODICE oppure --tutte")
    for l in lingue:
        importa(l, a.file)
    print("\nSe l'app e' accesa, riavviala (oppure apri http://localhost:5000/api/ricarica con un POST) "
          "per usare le equivalenze nuove.")


if __name__ == "__main__":
    main()
