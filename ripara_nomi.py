"""
ripara_nomi.py  -  Riconosce e (quando e' sicuro) ripara i nomi dei video rovinati.

In alcune librerie le lettere accentate sono state sostituite da '_' o da un'altra lettera
quando i file sono stati copiati:
    allerg_nique   -> allergénique         c_ur          -> cœur
    associativit   -> associativité        boëte         -> boîte
    CH_TEAU_SENSO_1_SEGNO_1 -> château  (senso 1, segno 1)
La riparazione usa il vocabolario del modello spaCy della lingua scritta (es. fr_core_news_md):
una parola viene corretta solo se la forma riparata esiste nel vocabolario e la parola rovinata no.
Il NOME DEL FILE non cambia: cambia solo la parola usata per cercare il segno. Le riparazioni
finiscono nel rapporto (colonna 'riparato') per essere controllate.
"""
import re
import unicodedata

ACCENTATE = "éèêëàâäîïôöûùüçœæ"
# pezzi corti che sono parole vere anche se non stanno da soli nel vocabolario (mi-temps, néo-...)
PREFISSI = {"fr": "mi demi anti bi co ex néo pré re ré semi sous sur vice mini maxi micro macro multi post pro auto "
                  "a y à ô".split(),
            "it": "ex pre post anti semi super iper mini maxi micro macro multi auto".split(),
            "es": "ex pre post anti semi super mini maxi micro macro multi auto".split()}
_LESSICI = {}


def lessico(lingua_scritta):
    """Insieme delle parole conosciute (minuscole) dal modello spaCy della lingua."""
    if lingua_scritta not in _LESSICI:
        parole = set()
        try:
            import spacy
            import profili
            nlp = spacy.load(profili.parlata(lingua_scritta)["spacy"], exclude=["parser", "ner", "tagger"])
            parole = {nlp.vocab.strings[k].lower() for k in nlp.vocab.vectors.keys()}
            parole = {unicodedata.normalize("NFC", p) for p in parole if p.isalpha()}
        except Exception as e:
            print(f"    (riparazione nomi non disponibile per '{lingua_scritta}': {e})")
        _LESSICI[lingua_scritta] = parole
    return _LESSICI[lingua_scritta]


_PULITI = {}


def pulito(lingua_scritta):
    """Dizionario 'pulito': forme e lemmi di simplemma + parole funzionali di spaCy (au, du, hui...)."""
    if lingua_scritta not in _PULITI:
        parole = set()
        try:
            from simplemma.strategies.dictionaries import DefaultDictionaryFactory
            d = DefaultDictionaryFactory().get_dictionary(lingua_scritta)
            parole = {k.lower() for k in d.keys()} | {str(v, "utf-8") if isinstance(v, bytes) else str(v)
                                                     for v in d.values()}
        except Exception as e:
            print(f"    (dizionario simplemma non disponibile per '{lingua_scritta}': {e})")
        try:
            import spacy.util
            parole |= set(spacy.util.get_lang_class(lingua_scritta).Defaults.stop_words)
        except Exception:
            pass
        try:   # tabelle di spacy-lookups-data (forme e lemmi, molto piu' complete per le parole invariabili)
            import glob, gzip, json, os
            import spacy_lookups_data
            cartella = os.path.join(os.path.dirname(spacy_lookups_data.__file__), "data")
            for f in glob.glob(os.path.join(cartella, f"{lingua_scritta}_lemma_lookup*.json.gz")):
                d = json.load(gzip.open(f, "rt", encoding="utf-8"))
                parole |= {k.lower() for k in d} | {str(v).lower() for v in d.values()}
            for f in glob.glob(os.path.join(cartella, f"{lingua_scritta}_lemma_index.json.gz")):
                for lst in json.load(gzip.open(f, "rt", encoding="utf-8")).values():
                    parole |= {w.lower() for w in lst}
        except Exception:
            pass
        parole |= {"hui"}                     # aujourd'hui
        _PULITI[lingua_scritta] = {unicodedata.normalize("NFC", p) for p in parole}
    return _PULITI[lingua_scritta]


def conosciuta(w, lingua_scritta):
    """Parola vera? Nel dizionario pulito, oppure lunga (>= 7 lettere) e nel vocabolario di spaCy
    (piu' ampio, ma con nomi stranieri e parole spezzate). Anche numeri romani (charles VI)."""
    return (w in pulito(lingua_scritta) or w in PREFISSI.get(lingua_scritta, ())
            or (len(w) >= 7 and w in lessico(lingua_scritta)) or bool(re.fullmatch(r"[ivxlc]{1,4}", w) and len(w) > 1))


def nota_larga(w, lingua_scritta):
    """Parola che esiste in almeno uno dei vocabolari: se e' cosi' NON la si tocca."""
    if conosciuta(w, lingua_scritta) or (len(w) >= 5 and w in lessico(lingua_scritta)):
        return True
    try:
        import simplemma
        return simplemma.is_known(w, lang=lingua_scritta)
    except Exception:
        return False


def schema_senso_segno(nome):
    """'CH_TEAU_SENSO_1_SEGNO_2' -> ('ch_teau', 1, 2); altrimenti (nome, None, None)."""
    m = re.match(r"^(.*?)_+SENSO_(\d+)_SEGNO_(\d+)$", nome, re.IGNORECASE)
    if not m:
        return nome, None, None
    return m.group(1).lower(), int(m.group(2)), int(m.group(3))


def _parola_ok(p, lingua_scritta, elisioni, ultima=False):
    if len(p) == 1 and not p.isdigit():
        return p in elisioni or ultima or p in PREFISSI.get(lingua_scritta, ())   # l_air, vitamine_a, qui_a
    return conosciuta(p, lingua_scritta) or (p in elisioni and not ultima) or p.isdigit()


def _ripara_parola(p, lingua_scritta):
    """Una sola parola sconosciuta: accento finale perso (associativit -> associativité)
    o una lettera accentata sbagliata (boëte -> boîte)."""
    candidati = [p + "é", p + "e"] + ([p[:-1] + "é"] if p.endswith("e") else [])
    if lingua_scritta == "it":                       # in italiano l'accento perso e' quasi sempre finale
        candidati += [p + x for x in "àèéìòù"]
    for i, c in enumerate(p):
        if c in "ëïüäö":
            candidati += [p[:i] + a + p[i + 1:] for a in ACCENTATE + "e" if a != c]
    trovati = [c for c in candidati if conosciuta(c, lingua_scritta)]
    return trovati[0] if len(set(trovati)) == 1 else None


_ORDINATI = {}


def _ha_prefisso(pref, lingua_scritta):
    import bisect
    if lingua_scritta not in _ORDINATI:
        _ORDINATI[lingua_scritta] = sorted(lessico(lingua_scritta) | pulito(lingua_scritta))
    lst = _ORDINATI[lingua_scritta]
    k = bisect.bisect_left(lst, pref)
    return k < len(lst) and lst[k].startswith(pref)


def _segmenta(pezzi, lingua_scritta, el):
    """Tutte le letture possibili dei pezzi: ogni '_' e' uno spazio, oppure una lettera accentata
    persa (allerg_nique), oppure uno spazio + accento perso all'inizio della parola dopo
    (affaires_trang_res -> affaires étrangères). Ritorna [(modifiche, [parole])]."""
    lex = lessico(lingua_scritta)
    originali = {p for p in pezzi if len(p) >= 3 and p in lex}     # pezzi gia' parole: si tengono
    ok = lambda w, ultima=False: w in originali or _parola_ok(w, lingua_scritta, el, ultima)
    risultati = []

    def fine_parola(w, ultima=False):
        """parola completa? anche con l'accento finale perso (t_l -> télé, associativit -> associativité)
        o una lettera sbagliata (boëte -> boîte): queste correzioni costano di piu'."""
        if ok(w, ultima):
            return [(w, 0)]
        alt = [(w + x, 2) for x in ("é", "e") if len(w) >= 2 and conosciuta(w + x, lingua_scritta)]
        r = _ripara_parola(w, lingua_scritta) if len(w) >= 4 and not alt else None
        return alt or ([(r, 2)] if r else [])

    def passo(i, parola, fatte, mod):
        if mod > 4 or len(risultati) > 50:
            return
        if len(parola) > 3 and not _ha_prefisso(parola, lingua_scritta) and not ok(parola):
            return
        if i == len(pezzi) - 1:
            for w, m in fine_parola(parola, ultima=True):
                risultati.append((mod + m, fatte + [w]))
            return
        nxt = pezzi[i + 1]
        for w, m in fine_parola(parola):                        # '_' = spazio
            passo(i + 1, nxt, fatte + [w], mod + m)
            for x in ACCENTATE:                                 # spazio + accento iniziale perso
                passo(i + 1, x + nxt, fatte + [w], mod + m + 1)
        if len(parola) >= 2 and parola[-1] in ACCENTATE:       # jeu_dé_checs -> jeu d' échecs
            for w, m in fine_parola(parola[:-1]):
                passo(i + 1, parola[-1] + nxt, fatte + [w], mod + m + 1)
        for x in list(ACCENTATE) + ["oe"]:                # '_' = lettera accentata persa
            passo(i + 1, parola + x + nxt, fatte, mod + (2 if x == "oe" else 1))

    if pezzi and all(pezzi):
        passo(0, pezzi[0], [], 0)
    return risultati


def ripara(nome, lingua_scritta, elisioni=(), separatore="_"):
    """Ritorna (nome_riparato, descrizione) - descrizione vuota se non c'era niente da fare.
    Lavora sul nome SENZA estensione; il separatore delle parole resta '_' (o quello indicato).
    Ripara solo se c'e' UNA sola lettura migliore e tutte le parole esistono nel vocabolario."""
    lex = lessico(lingua_scritta)
    if not lex:
        return nome, ""
    el = set(elisioni)
    pezzi = re.sub(re.escape(separatore) + "{2,}", separatore, nome).split(separatore)
    pezzi = [p for p in pezzi if p]
    def gia_buono(k, p):
        if len(p) == 1 and not p.isdigit():
            return p in el or k == len(pezzi) - 1 or p in PREFISSI.get(lingua_scritta, ())
        return p in el or p.isdigit() or conosciuta(p, lingua_scritta) or (len(p) >= 3 and p in lex)
    if all(gia_buono(k, p) for k, p in enumerate(pezzi)) or all(len(p) == 1 for p in pezzi):
        return nome, ""                                         # gia' a posto, o una sigla (p_s): non si tocca
    if len(pezzi) == 1:
        # parola singola: si ripara solo se non esiste in NESSUN vocabolario (trop, repas restano)
        if pezzi[0] in lex or nota_larga(pezzi[0], lingua_scritta):
            return nome, ""
        r = _ripara_parola(pezzi[0], lingua_scritta) if len(pezzi[0]) >= 4 else None
        return (r, f"{nome} -> {r}") if r else (nome, "")
    letture = _segmenta(pezzi, lingua_scritta, el)
    if not letture:
        return nome, ""
    # a parita' di modifiche vince la lettura con piu' parole del dizionario pulito
    # (étrangères batte étrangéres, che e' solo un errore di battitura presente nel vocabolario di spaCy)
    pul = pulito(lingua_scritta)
    letture = [((m, sum(x not in pul and x not in el and not x.isdigit() for x in w)), w) for m, w in letture]
    minimo = min(m for m, _ in letture)
    # coeur / cœur sono la stessa parola: si tiene la forma con œ
    per_chiave = {}
    for m, w in letture:
        if m == minimo:
            per_chiave.setdefault(tuple(x.replace("œ", "oe") for x in w), set()).add(tuple(w))
    migliori = {max(v, key=lambda t: sum(x.count("œ") for x in t)) for v in per_chiave.values()}
    if minimo[0] == 0 or len(migliori) != 1:
        return nome, ""                                         # niente da riparare, o ambiguo
    parole = list(migliori.pop())
    nuovo = separatore.join(parole)
    return nuovo, f"{nome} -> {nuovo}"


def sospetto(nome, lingua_scritta, elisioni=(), separatore="_"):
    """Pezzi del nome che non sembrano parole (probabili lettere perse): da controllare a mano."""
    lex, pul = lessico(lingua_scritta), pulito(lingua_scritta)
    if not lex or separatore not in nome:
        return []
    pz = [p for p in nome.split(separatore) if p]
    if all(len(p) == 1 for p in pz):
        return []                                            # sigla: s_o_s
    el, pref = set(elisioni), set(PREFISSI.get(lingua_scritta, ()))
    out = []
    for k, p in enumerate(pz):
        if p.isdigit() or p in el or p in pref or p in pul or re.fullmatch(r"[a-z]\d", p):
            continue
        if len(p) == 1 and k == len(pz) - 1:
            continue                                         # vitamine_a
        if len(p) >= 3 and p in lex:
            continue                                         # parola esistente (anche straniera)
        out.append(p)
    return out


if __name__ == "__main__":
    import sys
    import profili
    el = profili.parlata("fr")["elisioni"]
    for n in (sys.argv[1:] or ["allerg_nique", "c_ur", "arrêt_du_c_ur", "associativit", "boëte_de_nuit",
                               "antif_minisme", "bébé_prouvette", "affaires_trang_res", "avoir_l_air",
                               "bord_de_l_eau", "aujourd_hui", "brélant", "abandonné", "au_fur_été_mesure"]):
        base, senso, segno = schema_senso_segno(n)
        r, d = ripara(base, "fr", el)
        print(f"{n:<28} -> {r:<28} sospetti={sospetto(r, 'fr', el)}")
