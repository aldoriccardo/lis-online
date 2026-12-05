"""
arabo.py  -  Ricerca dei segni per le lingue dei segni con lingua scritta ARABA (ArSL),
senza modello spaCy (spaCy non ha un modello arabo).

La frase tradotta in arabo viene NORMALIZZATA (via le vocali brevi e il tanwin, أ/إ/آ -> ا,
ى -> ي, ة -> ه, tatwil) e ogni parola viene cercata nel dizionario provando prima la parola
intera e poi togliendo prefissi e suffissi:

    الجبل   -> جبل          (articolo ال)
    والبيت  -> بيت          (و "e" + articolo)
    سأذهب   -> ذهب / يذهب   (س futuro + أ "io")
    غدًا    -> غدا / غد     (tanwin)
    كتابها  -> كتاب         (suffisso "suo/di lei")

Prima si provano le espressioni di piu' parole (fino a 4) che sono nel dizionario.
L'ordine dei segni resta quello della frase.

Attivato dal profilo della lingua dei segni (profili/lingue_segni.json):
    "traslitterazione": {"ricerca": "arabo"}
(l'importazione del dizionario con importa_segni.py resta quella normale)
"""
import re
import unicodedata

_TASHKIL = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")   # vocali brevi, tatwil
_CIFRE = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_SEPARATORI = re.compile(r"[\s,،؛;:.!?؟\"'“”«»()\[\]{}…\-_/]+")
_PARENTESI = re.compile(r"[(（]([^)）]*)[)）]")

PREFISSI = ["وبال", "وكال", "فبال", "وال", "فال", "بال", "كال", "ولل", "لل", "ال",
            "و", "ف", "ب", "ل", "ك"]
FUTURO = ["س"]
PERSONA = ["ا", "ي", "ت", "ن"]          # أ/ي/ت/ن del presente (أ -> ا dopo la normalizzazione)
SUFFISSI = ["كما", "هما", "تما", "تم", "تن", "ها", "هم", "هن", "كم", "كن", "نا", "ني", "وا", "ون",
            "ين", "ات", "ان", "ه", "ك", "ي", "ت", "ا"]

# parole grammaticali: se non hanno un segno nel dizionario non si segnalano come mancanti
FUNZIONALI = {"الي", "في", "علي", "عن", "هل", "ان", "قد", "لقد", "او", "ثم", "الذي", "التي", "الذين",
              "انه", "انها", "كان", "كانت", "يكون", "تكون", "ب", "ل", "و", "ف"}
PRONOMI = {"كما", "هما", "ها", "هم", "هن", "كم", "كن", "نا", "ني", "ه", "ك", "ي"}
NEGAZIONE = {"لا", "لم", "لن", "ليس", "ليست", "لست", "ما", "غير"}
DOMANDA_INIZIO = {"هل", "ماذا", "متى", "اين", "كيف", "لماذا", "من", "كم", "اي", "ما"}


def norma(testo):
    t = unicodedata.normalize("NFKC", str(testo or ""))
    t = _TASHKIL.sub("", t).translate(_CIFRE)
    t = re.sub("[أإآٱ]", "ا", t).replace("ى", "ي").replace("ة", "ه")
    return re.sub(r"\s+", " ", t).strip().lower()


def candidati(parola):
    """Forme da cercare, dalla piu' fedele alla piu' ridotta (radice di almeno 2 lettere)."""
    out = [parola]

    def aggiungi(x):
        if len(x) >= 2 and x not in out:
            out.append(x)

    basi = [parola] + [parola[len(p):] for p in PREFISSI if parola.startswith(p) and len(parola) - len(p) >= 2]
    for b in list(basi):
        aggiungi(b)
    # verbi: futuro (س) + persona (ا ي ت ن) -> radice; si prova anche la forma con ي (يذهب)
    verbi = []
    for b in basi:
        x = b[1:] if b.startswith(tuple(FUTURO)) and len(b) > 3 else b
        if x != b:
            aggiungi(x)                                # سأذهب -> اذهب
        if x.startswith(tuple(PERSONA)) and len(x) >= 3:
            verbi.append(x[1:])
    for v in verbi:
        aggiungi(v)
        aggiungi("ي" + v)
    # suffissi (pronomi, plurali, tanwin)
    for b in basi + verbi:
        for s in SUFFISSI:
            if b.endswith(s) and len(b) - len(s) >= 2:
                radice = b[: -len(s)]
                aggiungi(radice)
                # ة diventa ت davanti ai pronomi: مدرستها -> مدرست -> مدرسه
                if s in PRONOMI and radice.endswith("ت") and len(radice) >= 3:
                    aggiungi(radice[:-1] + "ه")
    return out


# ------------------------------------------------------------------------------------------
_indici = {}


def indice(diz):
    k = id(diz)
    if k in _indici and _indici[k][1] is diz.voci:
        return _indici[k][0]
    ind = {}
    for chiave, righe in diz.voci.items():
        for r in righe:
            testo = r.get("lemma") or chiave
            sensi = [s for s in _PARENTESI.findall(testo) if s.strip()]
            base = _PARENTESI.sub(" ", testo)
            for pos, w in enumerate(x for x in re.split(r"[،,/]+", base) if x.strip()):
                n = norma(w)
                forme = {n}
                if n.startswith("ال") and len(n) > 3:
                    forme.add(n[2:])                       # الجبل nel dizionario trova anche جبل
                for f in forme:
                    ind.setdefault(f, []).append({"riga": r, "posto": pos, "sensi": sensi, "parola": w.strip()})
    _indici[k] = (ind, diz.voci)
    return ind


def _scegli(cand, frase):
    def punteggio(c):
        nel_contesto = any(norma(s) in frase for s in c["sensi"])
        return (nel_contesto, c["posto"] == 0, not c["sensi"], c["riga"].get("priorita") or 0)
    return sorted(cand, key=punteggio, reverse=True)[0]


def _nodo(c, parola, categoria="argomento"):
    r = c["riga"]
    return {"tipo": "STANDARD", "glossa": r.get("glossa") or c["parola"], "codice": r["codice"],
            "parola": parola, "categoria": categoria, "proposizione": 1, "espressione": None,
            "testa": None, "velocita": 1.0}


def _mancante(parola, segno_non_trovato):
    return {"tipo": "NON_TROVATO", "glossa": parola, "codice": segno_non_trovato, "parola": parola,
            "categoria": "argomento", "proposizione": 1, "espressione": None, "testa": None,
            "velocita": 1.0}


def struttura(frase, diz, profilo, segno_non_trovato="parola-non-trovata", max_par=4):
    ind = indice(diz)
    fn = norma(frase)
    originali = [p for p in _SEPARATORI.split(unicodedata.normalize("NFC", frase)) if p and norma(p)]
    parole = [norma(p) for p in originali]           # stessa divisione: parole[i] <-> originali[i]
    nodi, mancanti = [], []
    negativa = any(p in NEGAZIONE for p in parole)
    i = 0
    while i < len(parole):
        preso = False
        for k in range(min(max_par, len(parole) - i), 1, -1):        # espressioni di piu' parole
            gruppo = parole[i:i + k]
            prove = [" ".join(gruppo)] + [" ".join(gruppo[:-1] + [c]) for c in candidati(gruppo[-1])[1:]]
            prove += [" ".join([c] + gruppo[1:]) for c in candidati(gruppo[0])[1:]]
            trovata = next((p for p in prove if p in ind), None)
            if trovata:
                nodi.append(_nodo(_scegli(ind[trovata], fn), " ".join(originali[i:i + k])))
                i += k
                preso = True
                break
        if preso:
            continue
        p = parole[i]
        trovata = next((c for c in candidati(p) if c in ind), None)
        if trovata:
            nodi.append(_nodo(_scegli(ind[trovata], fn), originali[i]))
        elif p not in NEGAZIONE and p not in FUNZIONALI and len(p) > 1:
            mancanti.append(originali[i])
            nodi.append(_mancante(originali[i], segno_non_trovato))
        i += 1

    domanda = frase.strip().endswith(("?", "؟")) or (parole and parole[0] in DOMANDA_INIZIO - {"ما", "من"})
    if domanda:
        for nd in nodi:
            nd["espressione"] = "surprised"
    glosse = " ".join(nd["glossa"] for nd in nodi)
    return {"testo": frase, "tipo_frase": "INTERROGATIVA" if domanda else "AFFERMATIVA",
            "negativa": negativa, "glosse": glosse,
            "proposizioni": [{"id": 1, "testo": frase, "nodi": nodi, "mancanti": mancanti}],
            "playlist": nodi, "mancanti": mancanti}
