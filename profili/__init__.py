"""Caricamento dei profili delle lingue."""
import json
import os

_DIR = os.path.dirname(os.path.abspath(__file__))


def _carica(nome):
    with open(os.path.join(_DIR, nome), encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


LINGUE_PARLATE = _carica("lingue_parlate.json")
LINGUE_SEGNI = _carica("lingue_segni.json")


def parlata(codice):
    if codice not in LINGUE_PARLATE:
        raise ValueError(f"Lingua '{codice}' non configurata in profili/lingue_parlate.json")
    return LINGUE_PARLATE[codice]


def segni(codice):
    if codice not in LINGUE_SEGNI:
        raise ValueError(f"Lingua dei segni '{codice}' non configurata in profili/lingue_segni.json")
    return LINGUE_SEGNI[codice]


def verifica_codifica(codice):
    """Blocca le lingue registrate ma non ancora pronte per tradurre."""
    profilo = segni(codice)
    if profilo.get('abilitata', True) is False:
        raise ValueError(profilo.get('motivo_non_disponibile') or 'Lingua in preparazione.')
    return profilo


def nome_lingua_scritta(profilo):
    """Nome per l'interfaccia, anche senza un modello di analisi della lingua."""
    codice = profilo['lingua_scritta']
    return profilo.get('nome_lingua_scritta') or LINGUE_PARLATE.get(codice, {}).get('nome', codice)
