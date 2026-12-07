"""
Traduzione testuale (pagina /traduttore e "scrivo/parlo in" diverso dalla lingua scritta di arrivo).

Perche' prima falliva con "TooManyRequests":
  - si usava solo MyMemory, che senza registrazione concede pochi caratteri al giorno PER INDIRIZZO IP;
    su Render l'indirizzo IP e' condiviso con molti altri siti, quindi il limite si esauriva subito;
  - la stessa frase veniva tradotta due volte (frase intera + proposizione uguale alla frase).
  (Il messaggio "According to google..." e' un testo fisso della libreria deep_translator,
   compare per qualsiasi servizio che risponde "troppe richieste".)

Poi si e' visto che anche Google Translate gratuito rifiuta gli indirizzi IP di Render.

Ora:
  1. ogni testo si traduce UNA volta sola, e il risultato resta in memoria (cache);
  2. si prova prima GEMINI (Google AI Studio) con la VOSTRA chiave gratuita personale:
     su Render, variabile d'ambiente GEMINI_API_KEY (MAI scriverla nel codice);
  3. se manca la chiave o Gemini non risponde: Google Translate gratuito, poi MyMemory;
  4. se un servizio risponde "troppe richieste" si aspetta un attimo e si riprova.
  Facoltativo: su Render, variabile d'ambiente MYMEMORY_EMAIL = un vostro indirizzo email
  -> MyMemory concede piu' caratteri al giorno.
"""

import os
import sys
import time
from functools import lru_cache

import requests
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

ATTESE = (0, 2, 5)       # secondi di attesa prima di ogni tentativo

# nomi delle lingue per Gemini
NOMI = {
    "it": "Italian", "en": "English", "fr": "French", "es": "Spanish", "de": "German",
    "pt": "Portuguese", "ru": "Russian", "ar": "Arabic", "ur": "Urdu", "ja": "Japanese",
    "ko": "Korean", "zh": "Simplified Chinese", "zh-tw": "Traditional Chinese (Taiwan)",
    "zh-hk": "Traditional Chinese (Hong Kong)",
}

# modelli Gemini da provare in ordine (se Google cambia i nomi, si passa al successivo)
MODELLI_GEMINI = ("gemini-flash-lite-latest", "gemini-flash-latest", "gemini-2.5-flash-lite", "gemini-2.5-flash")


class TroppeRichieste(Exception):
    pass


def _gemini(testo, da, a):
    chiave = os.environ.get("GEMINI_API_KEY") or _cfg("GEMINI_API_KEY", "")
    if not chiave:
        raise RuntimeError("manca GEMINI_API_KEY")
    istruzione = (f"Translate the following text from {NOMI.get(da, da)} to {NOMI.get(a, a)}. "
                  "Reply with the translation only, no quotes, no explanations.\n\n" + testo)
    corpo = {"contents": [{"parts": [{"text": istruzione}]}], "generationConfig": {"temperature": 0}}
    ultimo, tutti_429 = None, True
    for modello in MODELLI_GEMINI:
        r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{modello}:generateContent",
                          headers={"x-goog-api-key": chiave}, json=corpo, timeout=30)
        if r.status_code in (404, 429, 500, 503):
            # modello non disponibile, quota del modello finita o server occupato:
            # ogni modello ha la sua quota gratuita, quindi si prova il successivo
            ultimo = f"{modello} HTTP {r.status_code}"
            tutti_429 = tutti_429 and r.status_code == 429
            continue
        if r.status_code != 200:          # es. 400/403: chiave sbagliata o non valida
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
        parti = r.json()["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parti).strip()
    if tutti_429:
        raise TroppeRichieste(f"quota gratuita finita su tutti i modelli ({ultimo})")
    raise RuntimeError(f"nessun modello ha risposto (ultimo: {ultimo})")


def _google(testo, da, a):
    return GoogleTranslator(source=GOOGLE.get(da, da), target=GOOGLE.get(a, a)).translate(testo)


def _mymemory(testo, da, a):
    email = os.environ.get("MYMEMORY_EMAIL") or None
    return MyMemoryTranslator(source=MYMEMORY.get(da, da), target=MYMEMORY.get(a, a),
                              email=email).translate(testo)


SERVIZI = (("gemini", _gemini), ("google", _google), ("mymemory", _mymemory))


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
                errori.append(f"{nome}: {exc}" if nome == "gemini" else f"{nome}: {type(exc).__name__}")
                print(f"[TRADUTTORE] {nome}: {type(exc).__name__}: {exc}", file=sys.stderr)
                troppe = isinstance(exc, TroppeRichieste) or "TooManyRequests" in type(exc).__name__
                if not troppe or nome != "gemini":
                    break   # si riprova solo Gemini; Google e MyMemory gratuiti da Render sono bloccati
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
