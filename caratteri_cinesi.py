"""
caratteri_cinesi.py  -  Dizionari con i nomi dei segni scritti in CARATTERI CINESI
(HKSL - Hong Kong, TSL - Taiwan).

A differenza della JSL (nomi trascritti in lettere latine, vedi traslitterazione.py) qui i nomi
dei video contengono i caratteri cinesi originali (tradizionali), di solito insieme alla
traduzione inglese e a qualche codice:

    (價格)上升_Price_increase_raise_price_HKG_024_a_1081.mp4
       senso (tra parentesi)  價格            -> "in che senso": il prezzo
       glossa                 上升            -> salire, aumentare
       inglese                Price increase raise price
       regione                HKG
       gruppo                 024
       variante               a  (a, b, c ... = varianti dello stesso segno)
       numero                 1081

La chiave di ricerca e' fatta dai soli caratteri (senza spazi ne' punteggiatura): la frase,
tradotta in cinese tradizionale, viene letta da sinistra a destra cercando ogni volta il pezzo
PIU' LUNGO che e' nel dizionario (in cinese le parole non sono separate da spazi).
Se e' installato OpenCC (pip install opencc-python-reimplemented) i caratteri semplificati
vengono portati ai tradizionali, cosi' 价格 trova 價格.

Attivato dal profilo della lingua dei segni (profili/lingue_segni.json):
    "traslitterazione": {"sistema": "caratteri"}

L'ordine dei segni resta quello della frase cinese (da verificare con segnanti sordi).
"""
import re
import unicodedata

try:
    from opencc import OpenCC
    _s2t = OpenCC("s2t").convert
except Exception:          # OpenCC non installato: si lavora con i caratteri cosi' come sono
    _s2t = None

# particelle grammaticali senza segno (se non trovate dentro una parola piu' lunga)
PARTICELLE = set("的了嗎呢吧啊呀哦喔嘛啦")
NEGAZIONE = ("不", "沒", "沒有", "別", "未")
FINE_DOMANDA = ("?", "？", "嗎", "呢", "嗎？", "呢？")
PUNTEGGIATURA = re.compile(r"[\s\W_]+", re.UNICODE)


def cjk(c):
    o = ord(c)
    return (0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0x20000 <= o <= 0x2A6DF
            or 0xF900 <= o <= 0xFAFF or c == "〇")


def ha_cinese(s):
    return any(cjk(c) for c in s)


def chiave(testo):
    """Chiave di ricerca: NFKC, (semplificato -> tradizionale), minuscolo, solo caratteri e cifre."""
    if not testo:
        return ""
    t = unicodedata.normalize("NFKC", str(testo))
    if _s2t is not None:
        t = _s2t(t)
    return PUNTEGGIATURA.sub("", t.lower())


def leggi_nome(stem):
    """Divide il nome di un video in campi. Restituisce un dizionario (vedi docstring del modulo)."""
    r = {"glossa_zh": "", "senso_zh": "", "inglese": "", "regione": "", "gruppo": "",
         "variante": "", "numero": "", "copia": ""}
    s = unicodedata.normalize("NFC", stem)
    # tra parentesi: in CINESE = senso del segno, (價格)上升 ; in INGLESE = fa parte della
    # traduzione, yoghurt(open_bottle) -> "yoghurt (open bottle)"
    sensi = []

    def _par(m):
        dentro = m.group(1)
        if ha_cinese(dentro):
            sensi.append(dentro.replace("_", " ").strip())
            return "_"
        return "_(" + re.sub(r"[_\s]+", "\u00a0", dentro.strip()) + ")_"

    s = re.sub(r"[(（]([^)）]*)[)）]", _par, s)
    r["senso_zh"] = " ".join(x for x in sensi if x)
    parti = [p for p in re.split(r"[_\s]+", s) if p]
    # numero del video, anche con una lettera di copia: '..._HKG_001_b_0008b' (Hong Kong)
    if parti and re.fullmatch(r"\d+[a-z]?", parti[-1]):
        num = parti.pop()
        r["numero"] = re.sub(r"\D", "", num)
        r["copia"] = re.sub(r"\d", "", num)
    # segnali di variante MAIUSCOLI subito dopo la parola (Taiwan), anche due di fila:
    #   '星期天_S_B_sunday', '色_A_S_lusty_sa', '車_B_N_car_b_n'
    segnali = ""
    for i, q in enumerate(parti):
        if ha_cinese(q) or (i == 0 and re.fullmatch(r"[A-Z0-9][A-Z0-9&.\-]*", q)):
            j = i + 1
            while j < len(parti) and re.fullmatch(r"[A-HNS]", parti[j]):
                segnali += parti[j].lower()
                j += 1
    # le stesse lettere ripetute in minuscolo in fondo: '_b_n' oppure '_sa'
    for _ in range(2):
        if parti and (re.fullmatch(r"[a-z]", parti[-1])
                      or (segnali and len(parti[-1]) <= 2 and set(parti[-1]) <= set(segnali))):
            v = parti.pop()
            if not r["variante"]:
                r["variante"] = v
        else:
            break
    if parti and parti[-1].isdigit():
        r["gruppo"] = parti.pop()
    if parti and re.fullmatch(r"[A-Z]{2,4}", parti[-1]):
        r["regione"] = parti.pop()
    # nomi SENZA caratteri cinesi (marchi e sigle, libreria di Taiwan):
    # '7-11_N_seven_eleven_n', 'COSTCO_A_costco_a', 'KFC_B_kentucky_fried_chicken_b', 'IG_ig'
    # -> il primo pezzo (maiuscole/cifre, nessuna minuscola) e' la parola del segno
    latina = ""
    if parti and not any(ha_cinese(p) for p in parti) and len(parti) > 1 \
            and re.fullmatch(r"[A-Z0-9][A-Z0-9&.\-]*", parti[0]):
        latina = parti.pop(0)
    zh, en = [], []
    prima = bool(latina)        # il pezzo precedente era la parola del segno
    for p in parti:
        if ha_cinese(p):
            zh.append(p)
            prima = True
            continue
        # una sola lettera MAIUSCOLA subito dopo la parola = segnale della variante (Taiwan):
        #   N / S = variante del Nord / del Sud      A / B / C ... H = varianti numerate
        if prima and re.fullmatch(r"[A-HNS]", p):          # non "I" (= io, in inglese)
            if p in "NS" and not r["regione"]:
                r["regione"] = "Nord" if p == "N" else "Sud"
            if not r["variante"] or r["variante"] in "ns":
                r["variante"] = p.lower() if p not in "NS" or not r["variante"] else r["variante"]
            continue                                       # ne puo' seguire un altro (S_B)
        prima = False
        en.append(p)
    r["glossa_zh"] = "".join(zh) or latina
    r["inglese"] = " ".join(en).replace("\u00a0", " ").strip()
    return r


# ------------------------------------------------------------------------------------------
# traduzione della frase in segni
# ------------------------------------------------------------------------------------------
def _miglior_senso(voci):
    return sorted(voci, key=lambda r: -(r.get("priorita") or 0))[0]


def _nodo(r, parola, categoria="argomento"):
    return {"tipo": "STANDARD", "glossa": r["glossa"], "codice": r["codice"], "parola": parola,
            "categoria": categoria, "proposizione": 1, "espressione": None, "testa": None,
            "velocita": 1.0}


def _mancante(parola, segno_non_trovato):
    return {"tipo": "NON_TROVATO", "glossa": parola, "codice": segno_non_trovato, "parola": parola,
            "categoria": "argomento", "proposizione": 1, "espressione": None, "testa": None,
            "velocita": 1.0}


_LAT = re.compile(r"[A-Za-z0-9]")


def _confini_ok(t, i, k):
    """Un segno scritto in lettere latine (OK, KFC, 7-11, facebook) vale solo come parola intera."""
    if _LAT.match(t[i]) and i > 0 and _LAT.match(t[i - 1]):
        return False
    j = i + k - 1
    if _LAT.match(t[j]) and j + 1 < len(t) and _LAT.match(t[j + 1]):
        return False
    return True


def struttura(frase, diz, profilo, segno_non_trovato="parola-non-trovata", max_car=12):
    """Stessa uscita di strutturatore.struttura (playlist, glosse, mancanti ...)."""
    voci = diz.voci
    lungh = max((len(k) for k in voci), default=1)
    max_car = max(1, min(max_car, lungh))
    nodi, mancanti = [], []
    resto = ""

    def chiudi():
        nonlocal resto
        if resto:
            mancanti.append(resto)
            nodi.append(_mancante(resto, segno_non_trovato))
        resto = ""

    # pezzi della frase separati dalla punteggiatura
    for pezzo in re.split(r"[\s,，。、；;:：!！?？「」『』“”\"'()（）]+", frase):
        t = unicodedata.normalize("NFKC", pezzo)
        if _s2t is not None:
            t = _s2t(t)
        i, n = 0, len(t)
        while i < n:
            preso = False
            for k in range(min(max_car, n - i), 0, -1):
                pz = t[i:i + k]
                ch = chiave(pz)
                if not ch:
                    break
                if k == 1 and pz in PARTICELLE:
                    break                               # particella da sola: niente segno
                if ch in voci and _confini_ok(t, i, k):
                    chiudi()
                    nodi.append(_nodo(_miglior_senso(voci[ch]), pz))
                    i += k
                    preso = True
                    break
            if preso:
                continue
            c = t[i]
            if c in PARTICELLE or not chiave(c):
                chiudi()
            else:
                resto += c
            i += 1
        chiudi()

    negativa = any(x in frase for x in NEGAZIONE)
    domanda = frase.strip().endswith(FINE_DOMANDA)
    if domanda:
        for nd in nodi:
            nd["espressione"] = "surprised"     # sopracciglia alzate, come nelle altre lingue
    glosse = " ".join(nd["glossa"] for nd in nodi)
    return {"testo": frase, "tipo_frase": "INTERROGATIVA" if domanda else "AFFERMATIVA",
            "negativa": negativa, "glosse": glosse,
            "proposizioni": [{"id": 1, "testo": frase, "nodi": nodi, "mancanti": mancanti}],
            "playlist": nodi, "mancanti": mancanti}
