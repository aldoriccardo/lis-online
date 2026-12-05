"""
traslitterazione.py  -  Dizionari con i nomi dei segni TRASCRITTI in lettere latine (JSL, CSL).

I video della JSL hanno nomi creati dal giapponese con la libreria Unidecode:
    被告 -> bei-gao        (i kanji letti in pinyin cinese)
    法定の規則 -> fa-ding-nogui-ze
    はちみつ -> hatimitu   (i kana in romaji "Kunrei": ti, tu, si; senza vocali lunghe)
La parola giapponese originale non c'e' piu'. Per ritrovare il segno, la frase (tradotta in
giapponese) fa lo STESSO percorso: Unidecode, poi tutto minuscolo e SENZA separatori
("bei-gao", "bei gao" e "beigao" sono la stessa chiave: la divisione in parole del vecchio
trascrittore non e' sempre la stessa: "nogui" = "no" + "gui").

Attivato dal profilo della lingua dei segni (profili/lingue_segni.json):
    "traslitterazione": {"sistema": "unidecode", "modello": "ja_core_news_sm"}

La frase giapponese viene divisa in parole con spaCy (modello giapponese, se installato:
da' anche la forma base dei verbi, 食べました -> 食べる); poi si cerca la sequenza di parole
piu' lunga che e' nel dizionario. Senza modello si lavora carattere per carattere.
L'ordine resta quello della frase: il giapponese e' gia' SOV come la JSL.
"""
import re
import unicodedata

try:
    from unidecode import unidecode
except ImportError:          # pip install Unidecode
    unidecode = None

# parole grammaticali giapponesi senza segno (particelle, ausiliari, punteggiatura)
POS_SENZA_SEGNO = {"ADP", "AUX", "PART", "PUNCT", "SCONJ", "SYM", "SPACE", "DET", "CCONJ"}
PARTICELLE = set("はがをにでとのもへやかねよなぞさわ") | {"から", "まで", "より", "だけ", "など", "って"}
NEGAZIONE = {"ない", "ぬ", "ん", "ず", "ません", "なかった"}
FINE_DOMANDA = ("か", "?", "？", "かな", "の?", "の？")

_modelli = {}


def chiave(testo):
    """Chiave di ricerca: Unidecode, minuscolo, solo lettere e cifre."""
    if testo is None:
        return ""
    t = unicodedata.normalize("NFKC", str(testo))
    if unidecode is not None:
        t = unidecode(t)
    return re.sub(r"[^0-9a-z]", "", t.lower())


def chiave_da_nome(nome_file):
    """Chiave dal nome del file: 'fa-ding-nogui-ze_1' -> ('fadingnoguize', variante 2)."""
    variante = 1
    m = re.match(r"^(.*?)_(\d+)$", nome_file)
    if m:
        nome_file, variante = m.group(1), int(m.group(2)) + 1
    return re.sub(r"[^0-9a-z]", "", nome_file.lower()), nome_file, variante


def _nlp(modello):
    if not modello:
        return None
    if modello not in _modelli:
        try:
            import spacy
            _modelli[modello] = spacy.load(modello)
        except Exception as e:
            print(f"[traslitterazione] modello spaCy '{modello}' non disponibile ({e}): "
                  "divido la frase carattere per carattere")
            _modelli[modello] = None
    return _modelli[modello]


def _parole(frase, modello):
    """Lista di (testo, forma_base, categoria)."""
    nlp = _nlp(modello)
    if nlp is not None:
        return [(t.text, t.lemma_ or t.text, t.pos_) for t in nlp(frase) if not t.is_space]
    # senza modello: pezzi separati da spazi e punteggiatura; il resto lo fa _cerca_nei_caratteri
    return [(p, p, "X") for p in re.split(r"[\s\W_]+", frase) if p]


def _miglior_senso(voci):
    return sorted(voci, key=lambda r: -(r.get("priorita") or 0))[0]


def _nodo(r, parola, categoria="argomento"):
    return {"tipo": "STANDARD", "glossa": r["glossa"], "codice": r["codice"], "parola": parola,
            "categoria": categoria, "proposizione": 1, "espressione": None, "testa": None,
            "velocita": 1.0}


def _mancante(parola, segno_non_trovato):
    return {"tipo": "NON_TROVATO", "glossa": parola.upper(), "codice": segno_non_trovato, "parola": parola,
            "categoria": "argomento", "proposizione": 1, "espressione": None, "testa": None,
            "velocita": 1.0}


# kana della riga "i" -> riga "u" (verbi: 行き(ます) -> 行く, 話し(ます) -> 話す)
I_A_U = dict(zip("きしちにひみりぎびいじ", "くすつぬふむるぐぶうず"))


def _hira(c):
    return "\u3041" <= c <= "\u309f"


def _kanji(c):
    return "\u4e00" <= c <= "\u9fff" or "\u3400" <= c <= "\u4dbf" or c == "々"


def _forme_base(testo, i, voci):
    """Kanji seguiti da kana: prova la forma del dizionario del verbo/aggettivo coniugato.
    Restituisce (lunghezza consumata, senso) oppure None."""
    j = i
    while j < len(testo) and _kanji(testo[j]):
        j += 1
    if j == i:
        return None
    h = j
    while h < len(testo) and _hira(testo[h]):
        h += 1
    K, H = testo[i:j], testo[j:h]
    for taglio in range(len(H), -1, -1):
        radice = K + H[:taglio]
        prove = [radice + "る", radice + "い", radice + "する"]
        if taglio and H[taglio - 1] in I_A_U:
            prove.insert(0, K + H[:taglio - 1] + I_A_U[H[taglio - 1]])
        for pr in prove:
            ch = chiave(pr)
            if ch in voci:
                return h - i, voci[ch]          # consuma anche le desinenze (ます, ました, ない ...)
    return None


def _mancante(parola, segno_non_trovato):
    return {"tipo": "NON_TROVATO", "glossa": parola.upper(), "codice": segno_non_trovato, "parola": parola,
            "categoria": "argomento", "proposizione": 1, "espressione": None, "testa": None,
            "velocita": 1.0}


def _cerca_nei_caratteri(testo, voci, nodi, mancanti, segno_non_trovato, max_car=8):
    """Parola (o pezzo di frase) non trovata intera: si cercano i pezzi piu' lunghi che sono nel
    dizionario; per i verbi e gli aggettivi coniugati si prova la forma del dizionario.
    I kana rimasti da soli sono desinenze o particelle: niente segno."""
    i, n = 0, len(testo)
    resto = ""

    def chiudi():
        nonlocal resto
        if resto and not all(_hira(c) for c in resto):
            mancanti.append(resto)
            nodi.append(_mancante(resto, segno_non_trovato))
        resto = ""
    while i < n:
        preso = False
        for k in range(min(max_car, n - i), 0, -1):
            pezzo = testo[i:i + k]
            ch = chiave(pezzo)
            if ch and ch in voci and not (k == 1 and _hira(pezzo)):
                if k == 1 or not all(_hira(c) for c in pezzo) or k >= 3:
                    chiudi()
                    nodi.append(_nodo(_miglior_senso(voci[ch]), pezzo))
                    i += k
                    preso = True
                    break
        if not preso:
            fb = _forme_base(testo, i, voci)
            if fb:
                chiudi()
                nodi.append(_nodo(_miglior_senso(fb[1]), testo[i:i + fb[0]]))
                i += fb[0]
                continue
            if _hira(testo[i]) and resto and not _hira(resto[-1]):
                chiudi()                     # kanji non trovati, poi kana: separa
            resto += testo[i]
            if _hira(testo[i]) and (i + 1 >= n or not _hira(testo[i + 1])):
                resto = "" if all(_hira(c) for c in resto) else resto
            i += 1
    chiudi()


def struttura(frase, diz, profilo, segno_non_trovato="parola-non-trovata"):
    """Stessa uscita di strutturatore.struttura (playlist, glosse, mancanti ...)."""
    if unidecode is None:
        raise RuntimeError("manca la libreria Unidecode: pip install Unidecode")
    tr = profilo.get("traslitterazione", {})
    parole = _parole(frase, tr.get("modello"))
    voci = diz.voci
    nodi, mancanti = [], []
    max_par = 6
    i = 0
    negativa = any(b in NEGAZIONE for _, b, _ in parole) or "ません" in frase
    while i < len(parole):
        preso = False
        for k in range(min(max_par, len(parole) - i), 0, -1):
            gruppo = parole[i:i + k]
            if k == 1 and gruppo[0][2] in POS_SENZA_SEGNO:
                continue
            testi = "".join(t for t, _, _ in gruppo)
            con_base = "".join(t for t, _, _ in gruppo[:-1]) + gruppo[-1][1]   # ultima parola in forma base
            for prova in (testi, con_base):
                ch = chiave(prova)
                if ch and ch in voci:
                    nodi.append(_nodo(_miglior_senso(voci[ch]), testi))
                    i += k
                    preso = True
                    break
            if preso:
                break
        if preso:
            continue
        testo, base, cat = parole[i]
        if cat not in POS_SENZA_SEGNO and testo not in PARTICELLE and chiave(testo):
            _cerca_nei_caratteri(base if chiave(base) in voci else testo, voci, nodi, mancanti,
                                 segno_non_trovato)
        i += 1
    # negazione: segno "nai" in fondo, se il dizionario lo ha
    if negativa:
        for ch in ("nai", "naidesu", "nashi"):
            if ch in voci:
                nodi.append(dict(_nodo(_miglior_senso(voci[ch]), "(negazione)", "negazione"), testa="no"))
                break
    domanda = frase.strip().endswith(FINE_DOMANDA)
    if domanda:
        for n in nodi:
            n["espressione"] = "surprised"     # sopracciglia alzate, come nelle altre lingue
    glosse = " ".join(n["glossa"] for n in nodi)
    return {"testo": frase, "tipo_frase": "INTERROGATIVA" if domanda else "AFFERMATIVA",
            "negativa": negativa, "glosse": glosse,
            "proposizioni": [{"id": 1, "testo": frase, "nodi": nodi, "mancanti": mancanti}],
            "playlist": nodi, "mancanti": mancanti}
