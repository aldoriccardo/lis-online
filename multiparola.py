"""Riconosce le espressioni del dizionario e le fonde prima del chunker.
Conserva il ruolo sintattico dei connettivi multiparola quando verificabile.
"""
import os
import re
import unicodedata

from spacy.tokens import Token

if not Token.has_extension("multiparola"):
    Token.set_extension("multiparola", default=None)

ELISE = {"d", "l", "all", "dell", "nell", "sull", "dall", "coll", "quest", "quell", "c", "s",
         "m", "t", "v", "n", "senz", "tutt", "un"}


def norma(s):
    """NFC, minuscolo, apostrofi/trattini come spazi, spazi singoli."""
    s = unicodedata.normalize("NFC", s).lower().replace("’", "'").replace("'", " ").replace("-", " ")
    s = s.replace("ß", "ss").replace("\u00ad", "")
    return re.sub(r"\s+", " ", s).strip()


def pulisci_nome(nome_file):
    import html
    n = unicodedata.normalize("NFC", html.unescape(nome_file)).replace("’", "'").replace("\u00ad", "").strip()
    n = re.sub(r"\s+", " ", n)
    variante = 1
    m = re.match(r"^(.*?)_(\d*)$", n)
    if m:
        n, variante = m.group(1), (int(m.group(2)) + 1 if m.group(2) else 2)
    n = n.rstrip(" .!?;,") if not re.fullmatch(r"[\d.]+", n) else n
    return n, variante


def forma_da_nome(nome_file, elisioni=None):
    elisioni = ELISE if elisioni is None else set(elisioni)
    nome_file, _ = pulisci_nome(nome_file)
    nome_file = re.sub(r"(?<![\w'])(\w+)_(?=\w)",
                       lambda m: m.group(1) + ("'" if m.group(1).lower() in elisioni else "_"), nome_file)
    senso = ""
    m = re.match(r"^(.*?)\s*\(([^()]+)\)\s*$", nome_file)
    if m:
        nome_file, senso = m.group(1), m.group(2).strip()
    base, _, s2 = nome_file.partition("_")
    senso = senso or s2
    base = base.replace(",", " ")
    parole = [p for p in re.split(r"[-\s]+", base.strip().lower()) if p]
    out = ""
    for k, p in enumerate(parole):
        if k < len(parole) - 1 and p in elisioni and p != "un" and re.match(r"[aeiouyhàâäéèêëîïôöûùüœæ]", parole[k + 1]):
            out += p + "'"
        else:
            out += p + " "
    return out.strip(), senso


def forma_italiana(nome_file):
    return forma_da_nome(nome_file, ELISE)


NUMERI = {}
for _lst in ("zero uno due tre quattro cinque sei sette otto nove dieci",
             "zéro un deux trois quatre cinq six sept huit neuf dix",
             "cero uno dos tres cuatro cinco seis siete ocho nueve diez",
             "zero one two three four five six seven eight nine ten",
             "zero um dois três quatro cinco seis sete oito nove dez"):
    for _i, _w in enumerate(_lst.split()):
        NUMERI.setdefault(_w, str(_i))
NUMERI.update({"una": "1", "un": "1", "une": "1", "uma": "1", "a": None})
NUMERI = {k: v for k, v in NUMERI.items() if v}


def _attributi_fusione(span, voce):
    """Un mark/cc esterno allo span puo dare funzione all'intero connettivo.

    Esempio: even/advmod e though/mark dipendono entrambi dalla stessa
    copula. spaCy puo scegliere even come root dello span: propaghiamo
    mark/SCONJ per non perdere la relazione della congiunzione.

    Non propaghiamo mark/cc se il loro head e interno allo span o se
    le parole dipendono da teste esterne diverse. Non riclassifichiamo
    locuzioni verbali, nominali o aggettivali solo perche contengono "che".
    """
    attrs = {"LEMMA": voce["forma"]}
    ids = {t.i for t in span}
    if any(t.pos_ in ("VERB", "AUX", "NOUN", "PROPN", "ADJ") for t in span):
        return attrs
    candidati = [t for t in span if t.dep_ in ("mark", "cc") and t.head.i not in ids]
    teste_esterne = {t.head.i for t in span if t.head.i not in ids}
    funzioni = {t.dep_ for t in candidati}
    if len(teste_esterne) == 1 and len(funzioni) == 1:
        funzione = next(iter(funzioni))
        attrs.update({"DEP": funzione, "POS": "SCONJ" if funzione == "mark" else "CCONJ"})
    return attrs


def _ausiliare_esterno(doc, idx):
    """Nello span c'e' un ausiliare che regge un verbo FUORI dallo span ('non ho' + capito)."""
    ids = set(range(idx[0], idx[-1] + 1))
    for j in idx:
        t = doc[j]
        if t.dep_ in ("aux", "aux:pass", "aux:tense", "auxpass") and t.head.i not in ids:
            return True
        if not t.dep_ and t.pos_ == "AUX" and j + 1 < len(doc) and j + 1 not in ids \
                and doc[j + 1].pos_ in ("VERB", "AUX"):
            return True
    return False


# parole "vuote" che si possono saltare nel confronto tollerante delle espressioni
FUNZIONALI = {"DET", "ADP"}


class Multiparola:
    def __init__(self, nlp, voci=None, elisioni=None):
        self.nlp = nlp
        self.elisioni = elisioni
        self.per_forma, self.per_lemma = {}, {}
        self.per_contenuto = {}          # solo le parole piene, in forma base: (aprire, bottiglia)
        self.max_len = 1
        self.max_contenuto = 1
        da_fare = []
        for v in voci or []:
            forma, file, senso = v[:3] if isinstance(v, tuple) else (None, v, None)
            sost = v[3] if isinstance(v, tuple) and len(v) > 3 else None
            if forma is None:
                forma, senso = forma_da_nome(file, self.elisioni)
            if len(norma(forma).split()) >= 2:
                da_fare.append((forma, file, senso, sost))
        disattiva = [p for p in ("ner", "parser") if p in nlp.pipe_names]
        with nlp.select_pipes(disable=disattiva):
            for (forma, file, senso, sost), doc in zip(da_fare, nlp.pipe(f for f, _, _, _ in da_fare)):
                self.aggiungi(forma, file, senso, doc, sost)

    # --- copia gia' pronta (versione online: evita di rifare l'analisi spaCy a ogni avvio) ---
    _CAMPI = ("elisioni", "per_forma", "per_lemma", "per_contenuto", "max_len", "max_contenuto")

    def salva(self, percorso):
        import pickle
        os.makedirs(os.path.dirname(percorso), exist_ok=True)
        with open(percorso, "wb") as f:
            pickle.dump({c: getattr(self, c) for c in self._CAMPI}, f, protocol=pickle.HIGHEST_PROTOCOL)

    @classmethod
    def da_file(cls, nlp, percorso):
        import pickle
        with open(percorso, "rb") as f:
            dati = pickle.load(f)
        m = cls.__new__(cls)
        m.nlp = nlp
        for c in cls._CAMPI:
            setattr(m, c, dati[c])
        return m

    def aggiungi(self, forma, file, senso=None, doc=None, sostituto=None):
        if forma is None:
            forma, senso = forma_da_nome(file, self.elisioni)
        chiave_forma = tuple(norma(forma).split())
        if len(chiave_forma) < 2:
            return
        doc = doc if doc is not None else self.nlp(forma)
        chiave_lemma = tuple(norma(t.lemma_).split()[0] if norma(t.lemma_) else norma(t.text)
                             for t in doc if not t.is_punct)
        voce = {"forma": sostituto or forma, "testo": forma, "file": file, "senso": senso or "",
                "equivalenza": bool(sostituto)}
        self.per_forma.setdefault(chiave_forma, voce)
        self.per_lemma.setdefault(chiave_lemma, voce)
        chiave_cont = tuple(norma(t.lemma_).split()[0] if norma(t.lemma_) else norma(t.text)
                            for t in doc if not t.is_punct and t.pos_ not in FUNZIONALI)
        if len(chiave_cont) >= 2:
            self.per_contenuto.setdefault(chiave_cont, voce)
            self.max_contenuto = max(self.max_contenuto, len(chiave_cont))
        self.max_len = max(self.max_len, len(chiave_forma), len(chiave_lemma))

    @classmethod
    def da_cartella(cls, nlp, cartella, estensioni=(".vrma", ".json", ".mp4"), elisioni=None):
        nomi = sorted({os.path.splitext(f)[0] for f in os.listdir(cartella)
                       if f.lower().endswith(estensioni) and ("-" in f or " " in f)})
        return cls(nlp, nomi, elisioni)

    def __len__(self):
        return len(self.per_forma)

    def trova(self, doc, lemma_fn=None):
        lemma_fn = lemma_fn or (lambda t: t.lemma_)
        forme = [norma(t.text) for t in doc]
        lemmi = [(norma(lemma_fn(t)).split() or [norma(t.text)])[0] for t in doc]
        trovate, i = [], 0
        while i < len(doc):
            preso = False
            for n in range(min(self.max_len * 2, len(doc) - i), 1, -1):
                if any(doc[j].is_punct and doc[j].text != "-" for j in range(i, i + n)) or \
                        doc[i].text == "-" or doc[i + n - 1].text == "-":
                    continue
                idx = [j for j in range(i, i + n) if doc[j].text != "-"]
                if len(idx) < 2 or len(idx) > self.max_len:
                    continue
                f_ = tuple(forme[j] for j in idx)
                voce_forma = self.per_forma.get(f_) or self.per_forma.get(tuple(NUMERI.get(f, f) for f in f_))
                voce = voce_forma or self.per_lemma.get(tuple(lemmi[j] for j in idx))
                # trovata solo tramite i lemmi ('non ho' = 'non avere'): non se 'ho' e' l'ausiliare di un altro verbo
                if voce and not voce_forma and _ausiliare_esterno(doc, idx):
                    voce = None
                if voce:
                    trovate.append((i, i + n, voce)); i += n; preso = True
                    break
            if not preso and self.per_contenuto:
                # secondo tentativo: solo le parole piene (articoli/preposizioni saltati, plurali in forma base)
                t0 = doc[i]
                if not t0.is_punct and t0.pos_ not in FUNZIONALI:
                    pieni, j, saltate = [i], i + 1, 0
                    while j < len(doc) and len(pieni) < self.max_contenuto:
                        t = doc[j]
                        if t.is_punct:
                            break
                        if t.pos_ in FUNZIONALI:
                            saltate += 1
                            if saltate > 2:
                                break
                        else:
                            pieni.append(j); saltate = 0
                        j += 1
                    for k in range(len(pieni), 1, -1):
                        voce = self.per_contenuto.get(tuple(lemmi[x] for x in pieni[:k]))
                        if voce and not _ausiliare_esterno(doc, list(range(i, pieni[k - 1] + 1))):
                            fine = pieni[k - 1] + 1
                            trovate.append((i, fine, voce)); i = fine; preso = True
                            break
            if not preso:
                i += 1
        return trovate

    def fondi(self, doc, lemma_fn=None):
        trovate = self.trova(doc, lemma_fn)
        # Calcola gli attributi prima della retokenizzazione: gli indici originali
        # sono validi qui, anche quando la frase contiene piu espressioni.
        fusioni = [(a, b, voce, _attributi_fusione(doc[a:b], voce)) for a, b, voce in trovate]
        with doc.retokenize() as rt:
            for a, b, voce, attrs in fusioni:
                rt.merge(doc[a:b], attrs=attrs)
        tolti = 0
        for a, b, voce, attrs in fusioni:
            doc[a - tolti]._.multiparola = voce
            tolti += (b - a) - 1
        return doc
