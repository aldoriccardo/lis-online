"""
Traduzione testuale con MyMemoryTranslator (Gratuito, senza limiti di frequenza).
"""

import json
import sys
from functools import lru_cache
from deep_translator import MyMemoryTranslator

import config

'''
LINGUE = {
    "it": "italiano",
    "fr": "francese",
    "en": "inglese",
    "es": "spagnolo",
    "de": "tedesco",
    "pt": "portoghese",
    "ru": "russo",
    "ar": "arabo",
    "ur": "urdu",
}
'''

def _cfg(nome, default=None):
    return getattr(config, nome, default)


@lru_cache(maxsize=512)
def _traduci_deep(frase, proposizioni, da, a):
    # Mappa i codici brevi alle varianti accettate da MyMemoryTranslator
    mappa_lingue = {
        "it": "it-IT",
        "en": "en-GB",
        "fr": "fr-FR",
        "es": "es-ES",
        "de": "de-DE",
        "pt": "pt-PT",
        "ru": "ru-RU",
        "ar": "ar-SA",
        "ur": "ur-PK",
        "ja": "ja-JP",
        "ko": "ko-KR",         # coreano - KSL
        "zh": "zh-CN",
        "zh-tw": "zh-TW",      # cinese tradizionale (Taiwan) - TSL
        "zh-hk": "zh-TW",      # cinese tradizionale (Hong Kong) - HKSL: stessi caratteri tradizionali
    }

    source_lang = mappa_lingue.get(da, da)
    target_lang = mappa_lingue.get(a, a)

    translator = MyMemoryTranslator(source=source_lang, target=target_lang)

    # Traduce la frase principale
    frase_tradotta = translator.translate(frase) or ""

    # Traduce le singole proposizioni mantenendo l'ordine
    props_tradotte = []
    for p in proposizioni:
        if p.strip():
            trad_p = translator.translate(p) or ""
            props_tradotte.append(trad_p)
        else:
            props_tradotte.append("")

    return frase_tradotta, tuple(props_tradotte)


def traduci(frase, proposizioni, da, a, motore=None):
    props = list(proposizioni)
    da = da.strip().lower()
    a = a.strip().lower()

    motore = (motore or _cfg("TRADUTTORE", "deep")).strip().lower()

    if da == a or motore == "nessuno":
        return {
            "frase": frase,
            "proposizioni": props,
            "motore": "nessuno",
            "errore": None,
        }

    try:
        f, p = _traduci_deep(frase, tuple(props), da, a)
        return {
            "frase": f,
            "proposizioni": list(p),
            "motore": "mymemory",
            "errore": None,
        }

    except Exception as exc:
        errore = f"{type(exc).__name__}: {exc}"
        print(f"[TRADUTTORE] {errore}", file=sys.stderr)

        return {
            "frase": "",
            "proposizioni": [""] * len(props),
            "motore": motore,
            "errore": errore,
        }