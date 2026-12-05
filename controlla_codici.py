"""
controlla_codici.py  -  Per ogni lingua: quanti segni del database hanno davvero la loro animazione.

Il collegamento segno -> animazione e' il NOME: codice nel database = nome del file .vrma.
Se il dizionario e' stato caricato da una cartella di video e le animazioni create da un'altra
(con nomi un po' diversi), i segni ci sono ma l'avatar non si muove.

Uso (dalla cartella flask_app):
    ..\\venv\\Scripts\\python.exe controlla_codici.py tsl hksl jsl
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app  # noqa: E402

for lingua in sys.argv[1:] or ["tsl", "hksl", "jsl"]:
    try:
        diz = app.dizionario(lingua)
    except Exception as e:  # noqa: BLE001
        print(f"\n[{lingua}] database non disponibile: {e}")
        continue
    cart, _ = app.cartella_vrma(lingua)
    file_vrma = {f[:-5] for f in os.listdir(cart) if f.endswith(".vrma")} if os.path.isdir(cart) else set()
    codici = {r["codice"] for voci in diz.voci.values() for r in voci}
    ok = codici & file_vrma
    senza_numero = {c for c in codici - ok if re.sub(r"_\d+[a-z]?$", "", c) in file_vrma}
    print(f"\n[{lingua}] segni nel database: {len(codici)}   file .vrma: {len(file_vrma)}")
    print(f"    con animazione (nome uguale):             {len(ok)}")
    print(f"    animazione con il nome SENZA il numero finale: {len(senza_numero)}")
    print(f"    nessuna animazione trovata:               {len(codici) - len(ok) - len(senza_numero)}")
    esempi = sorted(codici - ok - senza_numero)[:3]
    if esempi:
        print("    esempi senza animazione:", [ascii(c) for c in esempi])
