"""
diagnosi_tsl.py  -  Perche' i segni TSL risultano "senza animazione"?
Confronta il codice salvato nel database con il nome del file .vrma.

Uso (dalla cartella flask_app, anche con Flask acceso):
    ..\\venv\\Scripts\\python.exe diagnosi_tsl.py
"""
import os
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app  # noqa: E402  (stessa configurazione del sito)

LINGUA = sys.argv[1] if len(sys.argv) > 1 else "tsl"
PAROLE = ["我", "明天", "山", "去"]          # 我 明天 山 去

cart, url = app.cartella_vrma(LINGUA)
print("cartella vrma:", os.path.abspath(cart), "  esiste:", os.path.isdir(cart))
file_vrma = [f for f in os.listdir(cart) if f.endswith(".vrma")] if os.path.isdir(cart) else []
print("file .vrma:", len(file_vrma))
print("esempi di file:", [ascii(f) for f in file_vrma[:3]])

diz = app.dizionario(LINGUA)
print("lemmi nel dizionario:", len(diz.voci))
import caratteri_cinesi as cc  # noqa: E402
for p in PAROLE:
    voci = diz.voci.get(cc.chiave(p), [])
    print(f"\nparola {ascii(p)}: {len(voci)} segni nel dizionario")
    for r in voci[:3]:
        c = r["codice"]
        print("   codice:", ascii(c), "   tipo:", type(c).__name__)
        print("   NFC uguale:", unicodedata.normalize("NFC", c) == c,
              "   .vrma esiste:", os.path.exists(os.path.join(cart, c + ".vrma")))
        simili = [f for f in file_vrma if f.startswith(p)][:3]
        print("   file che iniziano con la parola:", [ascii(f) for f in simili])

print("\nprova completa:", [(v["glossa"], v["file"]) for v in app._traduci_segni("我明天要去山上", LINGUA)["sequenza"]])
