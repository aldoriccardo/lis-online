"""
vrma_online.py  -  Animazioni .vrma e dizionari quando l'app gira ONLINE (Render).

Online le animazioni (17 GB) NON sono dentro l'app: stanno su Hugging Face.
  - Per sapere quali segni hanno l'animazione l'app legge  elenco_vrma/<lingua>.txt
    (un nome di file per riga, senza .vrma), creato sul PC da strumenti_pc/carica_vrma_huggingface.py
  - Quando il browser chiede  /static/vrma/<lingua>/<segno>.vrma  l'app lo rimanda
    all'indirizzo del file su Hugging Face.
  - Su Hugging Face ogni cartella puo' avere al massimo 10.000 file: per questo i file di ogni
    lingua sono divisi in 256 sottocartelle (00 ... ff) scelte dal nome del file (vedi sottocartella()).
"""
import gzip
import hashlib
import json
import os

import config

QUI = os.path.dirname(os.path.abspath(__file__))
_ELENCHI = {}


def attivo():
    return bool(getattr(config, "ONLINE", False))


def sottocartella(nome_file):
    """'rosa_fiore.vrma' -> '3f' (sempre la stessa per lo stesso nome: la usa anche lo script di caricamento)."""
    return hashlib.md5(nome_file.encode("utf-8")).hexdigest()[:2]


class _Elenco(set):
    """Insieme dei nomi che NON guarda maiuscole/minuscole, come Windows sul PC.
    Esempio: il dizionario chiede "Africa" ma il file caricato si chiama "africa.vrma":
    sul PC funziona (Windows non distingue), online serve questo per trovarlo."""

    def __init__(self, nomi):
        super().__init__(nomi)
        self._minuscole = {}
        for n in nomi:
            self._minuscole.setdefault(n.lower(), n)

    def __contains__(self, nome):
        return set.__contains__(self, nome) or (isinstance(nome, str) and nome.lower() in self._minuscole)

    def vero(self, nome):
        """Il nome scritto come nel file vero ("Africa" -> "africa"), oppure None."""
        if set.__contains__(self, nome):
            return nome
        return self._minuscole.get(nome.lower()) if isinstance(nome, str) else None


def elenco(lingua):
    """Nomi (senza .vrma) delle animazioni di una lingua, da elenco_vrma/<lingua>.txt"""
    if lingua not in _ELENCHI:
        nomi = set()
        f = os.path.join(QUI, "elenco_vrma", lingua + ".txt")
        if os.path.exists(f):
            with open(f, encoding="utf-8-sig") as fh:
                nomi = {r.rstrip("\r\n") for r in fh if r.strip()}
        _ELENCHI[lingua] = _Elenco(nomi)
    return _ELENCHI[lingua]


def ricarica_elenchi():
    global _INDIRIZZI
    _ELENCHI.clear()
    _INDIRIZZI = None


def indirizzo_base(lingua):
    """Indirizzo del dataset Hugging Face che contiene la lingua (senza / finale).
    Di solito uno solo per tutte le lingue (variabile VRMA_URL); se una lingua sta in un altro
    dataset si scrive la variabile VRMA_URL_<LINGUA>, per esempio VRMA_URL_LIS."""
    base = os.environ.get("VRMA_URL_" + lingua.upper()) or _indirizzi().get(lingua) \
        or getattr(config, "VRMA_URL", "")
    return base.strip().rstrip("/")


_INDIRIZZI = None


def _indirizzi():
    """elenco_vrma/indirizzi.json: {lingua: indirizzo del dataset}, scritto da carica_vrma_huggingface.py"""
    global _INDIRIZZI
    if _INDIRIZZI is None:
        f = os.path.join(QUI, "elenco_vrma", "indirizzi.json")
        try:
            with open(f, encoding="utf-8-sig") as fh:
                _INDIRIZZI = json.load(fh)
        except (OSError, ValueError):
            _INDIRIZZI = {}
    return _INDIRIZZI


def indirizzo(lingua, nome_file):
    """<dataset>/<lingua>/<sottocartella>/<file>.vrma   oppure   <dataset>/<lingua>/_mano.json"""
    from urllib.parse import quote
    base = indirizzo_base(lingua)
    if not base:
        return None
    if nome_file.endswith(".vrma"):
        vero = elenco(lingua).vero(nome_file[:-5])     # maiuscole/minuscole come nel file caricato
        if vero:
            nome_file = vero + ".vrma"
        return f"{base}/{lingua}/{sottocartella(nome_file)}/{quote(nome_file)}"
    return f"{base}/{lingua}/{quote(nome_file)}"


def file_dizionario(database):
    return os.path.join(QUI, "dati_online", database + ".json.gz")


def file_multiparola(database):
    """Espressioni di piu' parole gia' analizzate con spaCy (create da prepara_online.py durante il build)."""
    import spacy
    return os.path.join(QUI, "dati_online", "pronti", f"{database}-spacy{spacy.__version__}.pkl")


def leggi_dizionario(database):
    """Il dizionario esportato con strumenti_pc/esporta_dizionari_json.py"""
    with gzip.open(file_dizionario(database), "rt", encoding="utf-8") as f:
        return json.load(f)


def libera_memoria():
    """Dopo aver tolto un dizionario o un modello: restituisce la memoria al sistema (Linux)."""
    import gc
    gc.collect()
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass


def memoria_mb():
    """Memoria usata ora da questo processo (Linux), in MB."""
    try:
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") // (1024 * 1024)
    except (OSError, ValueError, AttributeError):
        return 0
