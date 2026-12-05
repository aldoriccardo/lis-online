"""chunker.py — analisi delle proposizioni.
Richiede: pip install spacy simplemma  +  i modelli spaCy delle lingue usate (requirements.txt)
"""
import json
import os
import re
import unicodedata
import sys
import threading

import spacy

import profili

try:
    import simplemma
except ImportError:  # facoltativo, ma migliora molto i lemmi dei verbi
    simplemma = None

# ruolo della proposizione in base alla relazione sintattica del suo verbo
# (etichette Universal Dependencies + quelle dei modelli inglesi di spaCy)
RUOLI = {
    "ROOT": "principale",
    "conj": "coordinata",
    "parataxis": "coordinata",
    "advcl": "subordinata avverbiale",     # perché..., quando..., se...
    "ccomp": "subordinata completiva",     # (dico) che...
    "xcomp": "subordinata completiva",     # (spero) di venire
    "csubj": "subordinata soggettiva",
    "acl:relcl": "relativa",               # (il libro) che mi hai regalato
    "relcl": "relativa",                   # (inglese)
    "acl": "implicita",
}
DEP_SOGGETTO = {"nsubj", "nsubj:pass", "nsubjpass", "csubj"}

_modelli = {}
_ctx = threading.local()      # contesto della frase in elaborazione (lingua, testo originale...)
MULTIPAROLA = {}              # lingua -> Multiparola


def nlp(lingua="it"):
    if lingua not in _modelli:
        nome = profili.parlata(lingua)["spacy"]
        try:
            import config
            if getattr(config, "SPACY_PICCOLI", False) and nome:
                nome = nome.replace("_md", "_sm").replace("_lg", "_sm")   # online: modelli piccoli
            massimo = getattr(config, "MAX_IN_MEMORIA", 100)
        except ImportError:
            massimo = 100
        while len(_modelli) >= massimo:        # poca memoria: si toglie il modello usato per primo
            vecchia = next(iter(_modelli))
            _modelli.pop(vecchia)
            MULTIPAROLA.pop(vecchia, None)     # usa quel modello: si ricrea quando serve (app.dizionario)
            import gc
            gc.collect()
        try:
            # online: senza il riconoscimento dei nomi (ner), che l'app non usa: meno memoria
            _modelli[lingua] = spacy.load(nome, exclude=["ner"]) if massimo < 100 else spacy.load(nome)
        except OSError:
            if lingua == "it":
                _modelli[lingua] = spacy.load("it_core_news_sm")
            else:
                raise RuntimeError(f"Modello spaCy '{nome}' non installato (vedi requirements.txt)")
    return _modelli[lingua]


def _P():
    return _ctx.profilo


def _L():
    return _ctx.lingua


def lingua_corrente():
    """lingua dell'ultima frase analizzata in questo thread (per tokenizer e strutturatore)"""
    return getattr(_ctx, "lingua", "it")


# ------------------------------------------------------------------------------------------
# Lemmi e preparazione del testo
# ------------------------------------------------------------------------------------------
# solo italiano: forme ambigue che entrambi i lemmatizzatori a volte sbagliano
LEMMI_FORZATI_IT = {"detto": "dire", "detta": "dire", "detti": "dire", "dette": "dire",
                    "vado": "andare", "vai": "andare", "va": "andare", "vanno": "andare",
                    "sto": "stare", "stai": "stare", "sta": "stare", "stanno": "stare"}


def _inf_ok(lemma):
    rx = _P().get("infinito_regex")
    return True if not rx else bool(re.search(rx, lemma))


def lemma_di(tok):
    if tok.has_extension("multiparola") and tok._.multiparola:
        return tok._.multiparola["forma"]
    return _lemma_di(tok)


_TABELLE_LEMMI = {}


def _tabella_lemmi(lingua):
    """forma -> lemma da spacy-lookups-data (se installato), per correggere i participi tedeschi"""
    if lingua not in _TABELLE_LEMMI:
        t = {}
        try:
            import gzip, json as _json, os as _os, spacy_lookups_data
            f = _os.path.join(_os.path.dirname(spacy_lookups_data.__file__), "data", f"{lingua}_lemma_lookup.json.gz")
            if _os.path.exists(f):
                t = _json.load(gzip.open(f, "rt", encoding="utf-8"))
        except Exception:
            pass
        _TABELLE_LEMMI[lingua] = t
    return _TABELLE_LEMMI[lingua]


def _lemma_di(tok):
    """Lemma affidabile per verbi e ausiliari: combina spaCy e simplemma."""
    low = tok.text.lower()
    if _L() == "it" and low in LEMMI_FORZATI_IT and tok.pos_ in ("VERB", "AUX"):
        return LEMMI_FORZATI_IT[low]
    sp = tok.lemma_.lower()
    if _L() in ("it", "es") and low in _TRONCHI and tok.pos_ not in ("PRON", "DET", "ADP", "PUNCT"):
        return _TRONCHI[low]                          # infinito troncato prima di un pronome: dir(glielo)
    if tok.pos_ in ("VERB", "AUX") and _P().get("infinito_regex"):
        participio = "VerbForm=Part" in str(tok.morph) and sp == low     # tedesco: gegessen (lemma = forma)
        if participio and _L() == "de":
            l = _tabella_lemmi("de").get(low) or _tabella_lemmi("de").get(tok.text)
            if l and _inf_ok(l.lower()):
                return l.lower()
        if _inf_ok(sp) and not participio and (simplemma is None or simplemma.is_known(sp, lang=_L())):
            return sp
        if simplemma is not None:
            l = simplemma.lemmatize(low, lang=_L())
            if l and _inf_ok(l):
                return l
    return sp


# pronomi attaccati in fondo al verbo (enclitici): "farmi", "vederti", "dargli", "mangiarlo", "dirglielo",
# "hacerme", "dármelo". spaCy li lascia attaccati e sbaglia l'analisi ("farmi curare" non diventa
# causativo): li stacchiamo nel tokenizer, senza cambiare il testo.
_ENCLITICI = {
    "it": re.compile(r"^(\w+?)((?:me|te|se|ce|ve|glie)(?:lo|la|li|le|ne)|mi|ti|si|ci|vi|lo|la|li|le|gli|ne)$", re.I),
    "es": re.compile(r"^(\w+?)((?:me|te|se|nos|os)(?:lo|la|los|las)|me|te|se|nos|os|lo|la|los|las|le|les)$", re.I),
}


_TRONCHI = {}


def _separa_enclitici(testo, lingua):
    rx = _ENCLITICI.get(lingua)
    if rx is None or simplemma is None:
        return
    tok = nlp(lingua).tokenizer
    for w in set(re.findall(r"[^\W\d_]+", testo)):
        m = rx.match(w)
        if not m or len(m.group(1)) < 3:
            continue
        base, low = m.group(1), m.group(1).lower()
        if lingua == "it":
            # infinito troncato (far-, veder-, dir-) o gerundio (facendo-, dicendo-)
            def infinito(x):        # x e' davvero un infinito (e' il lemma di se stesso)?
                return _inf_ok(x) and simplemma.is_known(x, lang="it") and simplemma.lemmatize(x, lang="it") == x
            inf = None
            if re.search(r"(ar|er|ir|rr)$", low) and infinito(low + "e"):
                inf = low + "e"                                   # far-mi, veder-ti, dir-glielo
            elif re.search(r"[aei]$", low) and infinito(low + "re") and m.group(2).lower() in ("mi", "ci", "lo", "la", "li", "le", "gli", "ne"):
                inf = low + "re"                                  # imperativo: chiama-mi, guarda-lo
            ok = inf is not None or (low.endswith("ndo") and _inf_ok(simplemma.lemmatize(low, lang="it")))
        else:
            senza_acc = unicodedata.normalize("NFD", low)
            senza_acc = "".join(c for c in senza_acc if unicodedata.category(c) != "Mn")
            ok = re.search(r"(ar|er|ir)$", senza_acc) and simplemma.is_known(senza_acc, lang="es") or \
                 re.search(r"ndo$", senza_acc)
            if ok:
                _TRONCHI[base.lower()] = senza_acc if re.search(r"(ar|er|ir)$", senza_acc) else \
                    (simplemma.lemmatize(senza_acc, lang="es") or senza_acc)     # decír(telo) -> decir
        if ok:
            for v in {w, w.lower(), w[:1].upper() + w[1:].lower()}:   # anche dopo _prepara (minuscola)
                tok.add_special_case(v, [{"ORTH": v[:len(base)]}, {"ORTH": v[len(base):]}])
            if lingua == "it" and inf:
                _TRONCHI[base.lower()] = inf          # "dir" -> "dire", "far" -> "fare"


def _prepara(testo):
    """Mette in minuscolo la prima parola della frase se e' un verbo (spaCy scambia spesso
    "Sto", "Vado", "Lascia" a inizio frase per nomi propri). Il testo originale resta."""
    if simplemma is None or not _P().get("infinito_regex"):
        return testo.strip()

    def minusc(m):
        w = m.group(2)
        l = simplemma.lemmatize(w.lower(), lang=_L())
        if l != w.lower() and _inf_ok(l):
            return m.group(1) + w[0].lower() + w[1:]
        return m.group(0)
    return re.sub(r"(^|[.!?]\s+)([^\W\d_][\w'’]*)", minusc, testo.strip())


def _m(tok, key):
    v = tok.morph.get(key)
    return v[0] if v else None


def _testo(toks):
    """ricompone il testo con gli spazi originali: "J'ai", "allez-vous", "parce que" """
    toks = sorted(toks, key=lambda t: t.i)
    out = ""
    for k, t in enumerate(toks):
        out += T(t)
        if k < len(toks) - 1:
            out += t.whitespace_ if toks[k + 1].i == t.i + 1 else " "
    return out.strip()


def T(tok):
    """testo originale della parola (con le maiuscole come le ha scritte l'utente)"""
    o = _ctx.orig
    return o[tok.idx:tok.idx + len(tok.text)] if o else tok.text


# ------------------------------------------------------------------------------------------
# Tempo e persona
# ------------------------------------------------------------------------------------------
def _tempo(nucleo_toks, lessicale, tipo):
    P = _P()
    finiti = [t for t in nucleo_toks if _m(t, "VerbForm") == "Fin"]
    fin = finiti[0] if finiti else None
    modo = _m(fin, "Mood") if fin is not None else None
    tense = _m(fin, "Tense") if fin is not None else None
    lem = [lemma_di(t) for t in nucleo_toks]
    if tipo == "futuro" or any(l in P.get("ausiliari_futuro", []) for l in lem) and lessicale is not None \
            and lemma_di(lessicale) not in P.get("ausiliari_futuro", []):
        return "futuro"
    if _L() == "it" and fin is not None and re.search(r"(rò|rai|rà|remo|rete|ranno)$", fin.text.lower()):
        tense = "Fut"   # futuro semplice non sempre riconosciuto dal modello italiano
    if modo == "Imp" and _ctx.domanda:
        modo = "Ind"    # in una domanda non c'e' imperativo ("Dove andate?")
    if modo == "Imp":
        return "imperativo"
    if modo == "Cnd":
        return "condizionale"
    prefisso = "congiuntivo " if modo == "Sub" else ""
    composto = tipo != "progressivo" and fin is not None \
        and any(_m(t, "VerbForm") == "Part" and t is not fin for t in nucleo_toks) \
        and any(lemma_di(t) in P["ausiliari"] and (t.dep_ in ("aux", "aux:tense", "ROOT", "xcomp", "conj")
                                                   or _con_essere(lessicale))
                for t in nucleo_toks if t is not lessicale)
    if fin is None and tipo == "modale" and any(t.pos_ in ("ADJ", "ADV") for t in nucleo_toks):
        return "presente"   # "я должен пойти": il modale e' un aggettivo, senza verbo finito
    if tense == "Fut":
        t = "futuro"
    elif composto:
        t = "passato"
    elif tense in ("Past", "Imp"):
        t = "passato"
    elif fin is None:
        forma = _m(lessicale, "VerbForm") if lessicale is not None else None
        return {"Inf": "infinito", "Ger": "gerundio", "Part": "participio"}.get(forma, "")
    else:
        t = "presente"
    return (prefisso + t).strip()


def _con_essere(lessicale):
    """verbi che formano il passato con essere/être (je suis rentré): non sono passivi"""
    return lessicale is not None and lemma_di(lessicale) in _P().get("verbi_con_essere", [])


_PERS = {("1", "Sing"): "1s", ("2", "Sing"): "2s", ("3", "Sing"): "3s",
         ("1", "Plur"): "1p", ("2", "Plur"): "2p", ("3", "Plur"): "3p"}
_FUTURO_IT = [("rò", "1s"), ("rai", "2s"), ("rà", "3s"), ("remo", "1p"), ("rete", "2p"), ("ranno", "3p")]


def _persona(nucleo, tempo):
    """Codice persona: 1s 2s 3s 1p 2p 3p"""
    fin = next((t for t in nucleo if _m(t, "VerbForm") == "Fin"), None)
    if fin is None:
        return None
    if _L() == "it":   # correzioni specifiche dell'italiano
        f = fin.text.lower()
        if tempo == "imperativo":
            return "2p" if re.search(r"[aei]te(l[aeio]|ci|vi|ne|mi|gli)?$", f) else "2s"
        if tempo == "futuro":
            for suf, pr in _FUTURO_IT:
                if f.endswith(suf):
                    return pr
        if f == "sono":  # "io sono" / "loro sono": decide il participio
            part = next((t for t in nucleo if _m(t, "VerbForm") == "Part"), None)
            if part is not None:
                return "3p" if _m(part, "Number") == "Plur" else "1s"
    if tempo == "imperativo":
        return "2p" if _m(fin, "Number") == "Plur" else "2s"
    return _PERS.get((_m(fin, "Person"), _m(fin, "Number")))


# ------------------------------------------------------------------------------------------
# Teste di proposizione e nuclei
# ------------------------------------------------------------------------------------------
def _aux_sbagliato(t):
    """Errore frequente del modello: un infinito analizzato come 'ausiliare' di un altro
    infinito ("Non posso VENIRE perché devo lavorare")."""
    return t.dep_ == "aux" and t.pos_ == "VERB" and _m(t, "VerbForm") == "Inf" \
        and _m(t.head, "VerbForm") == "Inf" and t.head.i != t.i


def _verbo_retto(t):
    """Se t regge un infinito che forma con lui un unico nucleo, restituisce (infinito, tipo):
         modale    : devo andare, je dois aller, I want to go, я должен пойти
         causativo : lascia giocare, j'ai fait réparer, let him go
         modale    : tengo que ir, I have to go          (perifrasi con particella)
         futuro    : voy a comer, I am going to eat, je vais manger"""
    P, lem = _P(), lemma_di(t)
    candidati = []
    if lem in P["modali"]:
        candidati.append(("modale", None))
    if lem in P["causativi"]:
        candidati.append(("causativo", None))
    if lem in P.get("perifrasi_modali", {}):
        candidati.append(("modale", P["perifrasi_modali"][lem]))
    if lem in P.get("futuro_perifrastico", {}):
        candidati.append(("futuro", P["futuro_perifrastico"][lem] or None))
    if not candidati:
        return None
    for c in t.children:
        if c.pos_ not in ("VERB", "AUX") or _m(c, "VerbForm") != "Inf" or c.i < t.i:
            continue
        tra = [x for x in t.doc[t.i + 1:c.i] if x.dep_ not in ("expl:pv", "expl", "obj", "iobj") or x.pos_ != "PRON"]
        testi_tra = {x.text.lower() for x in tra}
        for tipo, particella in candidati:
            if particella:
                # perifrasi: la particella deve stare SUBITO prima dell'infinito (tengo que ir, going to eat)
                if c.dep_ in ("xcomp", "ccomp", "conj") and particella in testi_tra and len(tra) <= 2:
                    return c, tipo
            elif c.dep_ in ("xcomp", "ccomp") and not any(g.dep_ == "mark" for g in c.children) \
                    and not ({"de", "di", "à", "a"} & testi_tra and _L() in ("it", "fr")) and len(tra) <= 3:
                return c, tipo
    return None


def _e_testa_di_proposizione(t):
    if _aux_sbagliato(t):
        return True
    if t.dep_.startswith("aux") or t.dep_ in ("cop", "amod", "fixed", "flat"):
        return False
    if t.has_extension("multiparola") and t._.multiparola:
        return t.pos_ == "VERB"          # es. "fare finta": la testa e' un verbo
    if _verbo_retto(t) is not None:      # anche "должен" (aggettivo-modale russo)
        return True
    if t.pos_ == "VERB":
        # un vero verbo ha una forma verbale: evita che "Buongiorno" o "Grazie" siano verbi
        return _m(t, "VerbForm") is not None and _inf_ok(lemma_di(t))
    if any(c.dep_ == "cop" for c in t.children):   # "è stanco", "est fatigué"
        return True
    if t.pos_ == "AUX":
        # Un ausiliare puo essere la testa di un predicato autonomo anche in
        # una subordinata/coordinata. I veri ausiliari (aux, aux:pass...) e le
        # copule dipendenti sono gia esclusi sopra: non vanno separati dal verbo.
        if t.dep_ == "ROOT":
            return True
        relazioni = {"conj", "parataxis", "advcl", "ccomp", "xcomp",
                     "csubj", "acl", "acl:relcl", "relcl"}
        if t.dep_ in relazioni and _m(t, "VerbForm") is not None:
            return True
    return False


def imposta_multiparola(voci_o_cartella, lingua="it", copia=None):
    """Carica le espressioni di piu' parole per una lingua: una cartella (.vrma/.json) o una lista.
    copia: file con le espressioni gia' analizzate (versione online): se c'e' si usa, se no si crea."""
    from multiparola import Multiparola
    _ctx.lingua, _ctx.profilo = lingua, profili.parlata(lingua)
    el = profili.parlata(lingua).get("elisioni", [])
    if copia and os.path.exists(copia):
        MULTIPAROLA[lingua] = Multiparola.da_file(nlp(lingua), copia)
    elif copia:
        MULTIPAROLA[lingua] = Multiparola(nlp(lingua), voci_o_cartella, el)
        try:
            MULTIPAROLA[lingua].salva(copia)
        except OSError as e:
            print("Copia delle multiparola non salvata:", e)
    elif isinstance(voci_o_cartella, str):
        MULTIPAROLA[lingua] = Multiparola.da_cartella(nlp(lingua), voci_o_cartella, elisioni=el)
    else:
        MULTIPAROLA[lingua] = Multiparola(nlp(lingua), voci_o_cartella, el)
    return MULTIPAROLA[lingua]


def _ripara_copule_nominali(doc):
    """Recupera amod con copula finita e connettivo di proposizione.

    Esempio del modello italiano: brutto/amod -> tempo/obl -> vado,
    ma sia/cop e benche/mark dipendono da brutto. Il predicato nominale
    diventa tempo/advcl, con brutto/amod, sia/cop e benche/mark.
    Non interviene sugli aggettivi senza copula o senza connettivo.
    """
    correzioni = []
    for agg in list(doc):
        if agg.pos_ != "ADJ" or agg.dep_ != "amod":
            continue
        nome = agg.head
        if nome.pos_ not in ("NOUN", "PROPN") or nome.i == agg.i:
            continue
        figli = list(agg.children)
        copule = [c for c in figli if c.dep_ == "cop" and _m(c, "VerbForm") == "Fin"]
        marche = [c for c in figli if c.dep_ == "mark"]
        coordinate = [c for c in figli if c.dep_ == "cc"]
        if not copule or not (marche or coordinate):
            continue
        # Il nome deve essere collegato a un predicato esterno, non essere
        # gia la testa della frase nominale. Nessuna separazione inventata.
        esterno = nome.head
        if esterno.i in (nome.i, agg.i):
            continue
        if esterno.pos_ not in ("VERB", "AUX"):
            continue
        nuova_dep = "advcl" if marche else "conj"
        vecchia_dep = nome.dep_
        for figlio in figli:
            if figlio.dep_ in ("cop", "mark", "cc", "nsubj", "nsubj:pass", "csubj"):
                figlio.head = nome
        nome.dep_ = nuova_dep
        correzioni.append(
            f"{nome.text}: {vecchia_dep} -> {nuova_dep}; "
            f"copula/connettivo spostati da {agg.text} a {nome.text}"
        )
    return correzioni


def dividi(testo, lingua="it"):
    """Restituisce {"testo", "lingua", "interrogativa", "esclamativa", "proposizioni": [...]}"""
    testo = testo.strip()
    _ctx.lingua, _ctx.profilo = lingua, profili.parlata(lingua)
    _ctx.orig, _ctx.domanda = testo, testo.endswith("?")
    P = _P()
    _separa_enclitici(testo, lingua)
    doc = nlp(lingua)(_prepara(testo))
    if P.get("sintassi") == "tiger":          # tedesco: etichette TIGER -> UD
        import tiger_ud
        doc = tiger_ud.converti(doc)
    mp = MULTIPAROLA.get(lingua)
    if mp is not None and len(mp):
        mp.fondi(doc, _lemma_di)   # "a due livelli" -> un solo token
    correzioni_copule = _ripara_copule_nominali(doc)
    teste = [t for t in doc if _e_testa_di_proposizione(t)]

    # unione modale/causativo/perifrasi + infinito analizzati come due verbi
    assorbito_da, tipo_retto = {}, {}
    for t in teste:
        r = _verbo_retto(t)
        if r is not None:
            assorbito_da[r[0].i] = t.i
            tipo_retto[t.i] = r[1]
    teste = [t for t in teste if t.i not in assorbito_da]
    indice_testa = {t.i: k for k, t in enumerate(teste)}

    # ogni parola appartiene alla proposizione del verbo piu' vicino risalendo l'albero
    appartenenza = {}
    for tok in doc:
        cur = tok
        for _ in range(60):
            if cur.i in assorbito_da:
                cur = doc[assorbito_da[cur.i]]
            if cur.i in indice_testa:
                appartenenza[tok.i] = indice_testa[cur.i]
                break
            if cur.head.i == cur.i:
                break
            cur = cur.head
    # congiunzioni coordinanti attaccate al primo verbo (stile inglese): vanno alla coordinata che segue
    for tok in doc:
        if tok.dep_ == "cc":
            seg = [c for c in tok.head.children if c.dep_ == "conj" and c.i > tok.i and c.i in indice_testa]
            if seg:
                appartenenza[tok.i] = indice_testa[min(seg, key=lambda c: c.i).i]
    # parole rimaste fuori (radice che non e' un verbo): alla proposizione piu' vicina
    if teste:
        for tok in doc:
            if tok.i not in appartenenza:
                vicina = min(teste, key=lambda h: abs(h.i - tok.i))
                appartenenza[tok.i] = indice_testa[vicina.i]

    proposizioni = []
    if not teste:  # frase nominale
        parole = [t for t in doc if not t.is_punct]
        proposizioni.append(_proposizione(parole, None, [], "nominale", None, "principale", None, []))
    else:
        for k, h in enumerate(teste):
            parole = [t for t in doc if appartenenza.get(t.i) == k]
            aus = [c for c in h.children if (c.dep_.startswith("aux")) and c.i not in indice_testa
                   and c.pos_ in ("AUX", "VERB")]
            cop = [c for c in h.children if c.dep_ == "cop"]
            inf = next((doc[i] for i, j in assorbito_da.items() if j == h.i), None)
            if inf is not None:
                lessicale, tipo = inf, tipo_retto[h.i]
                nucleo = sorted(aus + [h, inf] + [c for c in inf.children if c.dep_.startswith("aux") and c.pos_ in ("AUX", "VERB")],
                                key=lambda t: t.i)
            elif cop:
                lessicale, tipo = h, "copulativo"
                nucleo = sorted(aus + cop + [h], key=lambda t: t.i)
            elif h.pos_ == "AUX" and any(c.dep_ in ("acomp", "attr") for c in h.children):
                pred = next(c for c in h.children if c.dep_ in ("acomp", "attr"))
                lessicale, tipo, nucleo = pred, "copulativo", sorted(aus + [h, pred], key=lambda t: t.i)
            else:
                lessicale = h
                lem_aus = [lemma_di(a) for a in aus]
                prog = P.get("progressivo") or {}
                if any(l in P["modali"] for l in lem_aus) and _m(h, "VerbForm") == "Inf" \
                        and not all(l in P.get("ausiliari_futuro", []) for l in lem_aus if l in P["modali"]):
                    tipo = "modale"
                elif any(l in P["causativi"] for l in lem_aus) and _m(h, "VerbForm") == "Inf":
                    tipo = "causativo"
                elif prog and prog["ausiliare"] in lem_aus and (_m(h, "VerbForm") == prog["forma"] or _m(h, "Aspect") == "Prog"):
                    tipo = "progressivo"
                elif any(l in P.get("futuro_perifrastico", {}) for l in lem_aus) and _m(h, "VerbForm") == "Inf":
                    tipo = "futuro"
                elif any(l in P.get("ausiliari_futuro", []) for l in lem_aus):
                    tipo = "futuro"
                elif any(l in P["ausiliari"] for l in lem_aus if l != "do"):
                    tipo = "ausiliare"
                else:
                    tipo = "semplice"
                nucleo = sorted(aus + [h], key=lambda t: t.i)
            particelle = set(P.get("perifrasi_modali", {}).values()) | set(P.get("futuro_perifrastico", {}).values())
            connettivo = [c for c in parole if c.dep_ in ("cc", "mark") and c.pos_ in ("CCONJ", "SCONJ", "ADP", "ADV", "PRON")
                          and (c.head.i == h.i or c.head.i in {x.i for x in nucleo} or appartenenza.get(c.i) == k and c.dep_ == "cc")
                          and not (inf is not None and c.text.lower() in particelle)
                          and not (tipo == "futuro" and c.text.lower() in particelle)]
            ruolo = RUOLI.get(h.dep_, "subordinata" if h.dep_ != "ROOT" else "principale")
            if _aux_sbagliato(h):
                ruolo = "principale"
            padre = None
            if h.dep_ != "ROOT":
                cur = h.head
                while cur.i not in indice_testa and cur.head.i != cur.i:
                    cur = doc[assorbito_da.get(cur.i, cur.head.i)]
                padre = indice_testa.get(cur.i)
                if padre is None and ruolo != "principale":
                    ruolo = "principale" if h.head.dep_ == "ROOT" and h.head.i not in indice_testa else ruolo
            proposizioni.append(_proposizione(parole, h, nucleo, tipo, lessicale, ruolo, padre, connettivo))

    # una 'principale' introdotta da perché/quando/se..., con un'altra principale, diventa subordinata
    princ = [k for k, p in enumerate(proposizioni) if p["ruolo"] == "principale"]
    if len(princ) > 1:
        for k in princ:
            p = proposizioni[k]
            if p["connettivo"] and p["connettivo"].split()[0] in P["subordinanti_prima"]:
                altra = next(j for j in princ if j != k)
                p["ruolo"], p["dipende_da"] = "subordinata avverbiale", altra
                proposizioni[altra]["dipende_da"] = None
                break

    for p in proposizioni:
        if p["soggetto"] is None and p["ruolo"] == "coordinata" and p["dipende_da"] is not None:
            s0 = proposizioni[p["dipende_da"]]["soggetto"]
            if s0:
                p["soggetto"] = {"testo": s0["testo"], "esplicito": False}

    # ordine di lettura
    ordine = sorted(range(len(proposizioni)), key=lambda k: proposizioni[k]["_inizio"])
    rinumera = {old: new for new, old in enumerate(ordine)}
    out = []
    for old in ordine:
        p = proposizioni[old]
        p["id"] = rinumera[old] + 1
        p["dipende_da"] = (rinumera[p["dipende_da"]] + 1) if p["dipende_da"] is not None else None
        del p["_inizio"]
        out.append(p)
    print("\n" + "=" * 90, flush=True)
    print("DIAGNOSTICA CHUNKER", flush=True)
    print("FRASE:", testo, flush=True)
    print("LINGUA:", lingua, flush=True)
    print("CORREZIONI COPULE:", correzioni_copule or "nessuna", flush=True)
    print("\nANALISI SPACY DOPO LE EVENTUALI MULTIPAROLE", flush=True)
    print("INDICE | PAROLA | LEMMA | POS | DIPENDENZA | HEAD | MORFOLOGIA", flush=True)
    for tok in doc:
        print(
            f"{tok.i} | {tok.text} | {lemma_di(tok)} | {tok.pos_} | "
            f"{tok.dep_} | {tok.head.i}:{tok.head.text} | {tok.morph}",
            flush=True
        )
    print("\nTESTE DI PROPOSIZIONE:", flush=True)
    for h in teste:
        print(f"  {h.i}: {h.text} | POS={h.pos_} | DEP={h.dep_}", flush=True)
    print("\nPROPOSIZIONI TROVATE:", len(out), flush=True)
    for p in out:
        print(
            f"\nPROPOSIZIONE {p['id']} | RUOLO={p['ruolo']} | "
            f"DIPENDE_DA={p['dipende_da']}", flush=True
        )
        print("TESTO:", p["testo"], flush=True)
        print("NUCLEO:", p["nucleo"], flush=True)
        print("TEMPO:", p["tempo"], flush=True)
        print("CONNETTIVO:", p["connettivo"], flush=True)
        print("PAROLE:", " | ".join(f"{x['i']}:{x['testo']}" for x in p["parole"]), flush=True)
    print("=" * 90 + "\n", flush=True)

    return {"testo": testo, "lingua": lingua, "interrogativa": testo.endswith("?"),
            "esclamativa": testo.endswith("!"), "proposizioni": out}


def _proposizione(parole, h, nucleo, tipo, lessicale, ruolo, padre, connettivo):
    P = _P()
    parole = sorted(parole, key=lambda t: t.i)
    nucleo_ids = {t.i for t in nucleo}
    teste_ids = nucleo_ids | ({h.i} if h is not None else set())
    neg = any(t.lemma_.lower() in P["negazioni"] or t.text.lower() in P["negazioni"] or t.dep_ == "neg"
              for t in parole if t.head.i in teste_ids or t.dep_ == "neg"
              or (t.dep_ == "det" and t.head.head.i in teste_ids))      # tedesco: "keinen Apfel"
    sogg = [t for t in parole if t.dep_ in DEP_SOGGETTO and t.head.i in teste_ids]
    tempo = _tempo(nucleo, lessicale, tipo) if nucleo else None
    persona = _persona(nucleo, tempo) if nucleo else None
    if sogg:
        s = sogg[0]
        ids = {p.i for p in parole}
        soggetto = {"testo": _testo([x for x in s.subtree if x.i in ids and not x.is_punct]).lstrip("-"), "esplicito": True}
    else:
        soggetto = {"testo": P["pronomi"].get(persona), "esplicito": False} if persona else None
    return {
        "_inizio": parole[0].i if parole else (h.i if h is not None else 0),
        "testo": _testo([t for t in parole if not t.is_punct]),
        "ruolo": ruolo,
        "dipende_da": padre,
        "connettivo": " ".join(_testo([c] + [f for f in c.children if f.dep_ == "fixed"]).lower() for c in connettivo) or None,
        "nucleo": {
            "tipo": tipo,
            "forma": _testo(nucleo) if nucleo else None,
            "passiva": any(t.dep_ in ("aux:pass", "auxpass") for t in nucleo) and not _con_essere(lessicale),
            "lessicale": lemma_di(lessicale) if lessicale is not None else None,
            "ausiliari": [lemma_di(t) for t in nucleo if lessicale is not None and t.i != lessicale.i],
        },
        "tempo": tempo,
        "persona": persona,
        "negativa": neg,
        "soggetto": soggetto,
        "parole": [{"i": t.i, "head": t.head.i, "testo": T(t), "lemma": lemma_di(t), "pos": t.pos_, "dep": t.dep_,
                    "morph": str(t.morph), "ent": t.ent_type_,
                    # pronome staccato dal verbo che lo precede (far|mi, decír|telo): non si segna
                    "enclitico": t.i > 0 and not t.whitespace_ is None and not t.doc[t.i - 1].whitespace_
                                 and t.doc[t.i - 1].lower_ in _TRONCHI or
                                 (t.i > 0 and not t.doc[t.i - 1].whitespace_ and t.doc[t.i - 1].lower_.endswith("ndo")
                                  and t.pos_ in ("PRON", "NOUN", "X", "PROPN") and len(t.text) <= 6),
                    "case": [c.lemma_.lower() for c in t.children if c.dep_ in ("case", "prep")],
                    "nel_nucleo": t.i in nucleo_ids,
                    "multiparola": (t._.multiparola["file"] or t._.multiparola["forma"]) if t.has_extension("multiparola") and t._.multiparola else None}
                   for t in parole if not t.is_punct],
    }


# ------------------------------------------------------------------------------------------
# Uso da terminale
# ------------------------------------------------------------------------------------------
def stampa(r):
    print(f"\nFRASE [{r['lingua']}]: {r['testo']}" + ("   [domanda]" if r["interrogativa"] else ""))
    for p in r["proposizioni"]:
        n = p["nucleo"]
        dip = f" → dipende da {p['dipende_da']}" if p["dipende_da"] else ""
        con = f"  connettivo: {p['connettivo']}" if p["connettivo"] else ""
        print(f"  [{p['id']}] {p['testo']}")
        print(f"      ruolo: {p['ruolo']}{dip}{con}")
        if n["tipo"] == "nominale":
            print("      nucleo: nessun verbo (frase nominale)")
        else:
            print(f"      nucleo: {n['forma']}  ({n['tipo']}{', passiva' if n.get('passiva') else ''})"
                  f"  verbo: {str(n['lessicale']).upper()}"
                  + (f"  + {', '.join(n['ausiliari'])}" if n["ausiliari"] else ""))
        sog = p["soggetto"]["testo"] if p["soggetto"] else "-"
        imp = "" if not p["soggetto"] or p["soggetto"]["esplicito"] else " (sottinteso)"
        print(f"      tempo: {p['tempo'] or '-'}   soggetto: {sog}{imp}   negativa: {'sì' if p['negativa'] else 'no'}")


if __name__ == "__main__":
    args = sys.argv[1:]
    come_json = "--json" in args
    args = [a for a in args if a != "--json"]
    lingua = "it"
    if "--lingua" in args:
        k = args.index("--lingua"); lingua = args[k + 1]; args = args[:k] + args[k + 2:]
    if "--dizionario" in args:
        k = args.index("--dizionario")
        imposta_multiparola(args[k + 1], lingua)
        args = args[:k] + args[k + 2:]
    frase = " ".join(args) or "Domani devo andare dal medico perché non sto bene."
    r = dividi(frase, lingua)
    if come_json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        stampa(r)
