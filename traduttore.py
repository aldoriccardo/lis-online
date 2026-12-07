"""
Traduzione testuale (pagina /traduttore e "scrivo/parlo in" diverso dalla lingua scritta di arrivo).

Perche' prima falliva con "TooManyRequests":
  - si usava solo MyMemory, che senza registrazione concede pochi caratteri al giorno PER INDIRIZZO IP;
    su Render l'indirizzo IP e' condiviso con molti altri siti, quindi il limite si esauriva subito;
  - la stessa frase veniva tradotta due volte (frase intera + proposizione uguale alla frase).
  (Il messaggio "According to google..." e' un testo fisso della libreria deep_translator,
   compare per qualsiasi servizio che risponde "troppe richieste".)

Ora:
  1. ogni testo si traduce UNA volta sola, e il risultato resta in memoria (cache);
  2. si prova prima Google Translate (gratuito), poi MyMemory come riserva;
  3. se un servizio risponde "troppe richieste" si aspetta un attimo e si riprova.
  Facoltativo: su Render, variabile d'ambiente MYMEMORY_EMAIL = un vostro indirizzo email
  -> MyMemory concede 10 volte piu' caratteri al giorno.
"""

import os
import sys
import time
from functools import lru_cache

from deep_translator import GoogleTranslator, MyMemoryTranslator

import config


def _cfg(nome, default=None):
    return getattr(config, nome, default)


# codici lingua per Google Translate
GOOGLE = {"zh": "zh-CN", "zh-tw": "zh-TW", "zh-hk": "zh-TW"}

# codici lingua per MyMemory
MYMEMORY = {
    "it": "it-IT", "en": "en-GB", "fr": "fr-FR", "es": "es-ES", "de": "de-DE",
    "pt": "pt-PT", "ru": "ru-RU", "ar": "ar-SA", "ur": "ur-PK", "ja": "ja-JP",
    "ko": "ko-KR", "zh": "zh-CN", "zh-tw": "zh-TW", "zh-hk": "zh-TW",
}

ATTESE = (0, 1.5, 4)     # secondi di attesa prima di ogni tentativo


def _google(testo, da, a):
    return GoogleTranslator(source=GOOGLE.get(da, da), target=GOOGLE.get(a, a)).translate(testo)


def _mymemory(testo, da, a):
    email = os.environ.get("MYMEMORY_EMAIL") or None
    return MyMemoryTranslator(source=MYMEMORY.get(da, da), target=MYMEMORY.get(a, a),
                              email=email).translate(testo)


SERVIZI = (("google", _google), ("mymemory", _mymemory))


@lru_cache(maxsize=2048)
def _traduci_testo(testo, da, a):
    """Traduce un testo provando i servizi uno dopo l'altro. Restituisce (traduzione, servizio)."""
    errori = []
    for nome, funzione in SERVIZI:
        for attesa in ATTESE:
            if attesa:
                time.sleep(attesa)
            try:
                risultato = (funzione(testo, da, a) or "").strip()
                if risultato:
                    return risultato, nome
                errori.append(f"{nome}: traduzione vuota")
                break                      # risposta vuota: inutile riprovare lo stesso servizio
            except Exception as exc:
                errori.append(f"{nome}: {type(exc).__name__}")
                print(f"[TRADUTTORE] {nome}: {type(exc).__name__}: {exc}", file=sys.stderr)
                if "TooManyRequests" not in type(exc).__name__ and "429" not in str(exc):
                    break                  # errore diverso da "troppe richieste": si passa al servizio dopo
    raise RuntimeError("nessun servizio di traduzione disponibile (" + "; ".join(errori) + ")")


def traduci(frase, proposizioni, da, a, motore=None):
    props = list(proposizioni)
    da = (da or "").strip().lower()
    a = (a or "").strip().lower()
    motore = (motore or _cfg("TRADUTTORE", "deep")).strip().lower()

    if da == a or motore == "nessuno":
        return {"frase": frase, "proposizioni": props, "motore": "nessuno", "errore": None}

    try:
        frase_tradotta, servizio = _traduci_testo(frase.strip(), da, a)
        props_tradotte = []
        for p in props:
            p = p.strip()
            if not p:
                props_tradotte.append("")
            elif p == frase.strip():          # proposizione uguale alla frase: niente seconda richiesta
                props_tradotte.append(frase_tradotta)
            else:
                props_tradotte.append(_traduci_testo(p, da, a)[0])
        return {"frase": frase_tradotta, "proposizioni": props_tradotte, "motore": servizio, "errore": None}

    except Exception as exc:
        errore = f"{type(exc).__name__}: {exc}"
        print(f"[TRADUTTORE] {errore}", file=sys.stderr)
        return {"frase": "", "proposizioni": [""] * len(props), "motore": motore, "errore": errore}
