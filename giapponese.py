"""
giapponese.py  -  Dizionario JSL con i nomi dei segni in GIAPPONESE + romaji.

I nomi dei video della JSL ora contengono la parola giapponese, la lettura in romaji
(Hepburn) e a volte un numero:

    私_watashi_1293_0.mp4                 -> 私        (watashi)
    食べる_tabe-ru_880_0.mp4               -> 食べる     (taberu)
    (大きな)エビ_ooki-na-ebi.mp4           -> エビ       senso tra parentesi: "grande"
    アクセント、発音_akusento-hatsuon.mp4  -> アクセント e 発音 (sinonimi)

Nel database la chiave e' il romaji con il numero ("watashi1293"), che la frase giapponese
non puo' trovare (Unidecode trasforma 私 in "si", non in "watashi"). Qui si costruisce un
indice con la PAROLA GIAPPONESE (campo "lemma" del database, prima del romaji): la frase,
tradotta in giapponese, si cerca cosi' com'e'.

La frase viene divisa in parole con spaCy (ja_core_news_sm: da' anche la forma base dei verbi,
行くんだ -> 行く); senza modello si cercano i pezzi piu' lunghi carattere per carattere.

Attivato dal profilo della lingua dei segni (profili/lingue_segni.json):
    "traslitterazione": {"sistema": "giapponese", "modello": "ja_core_news_sm"}
"""
import re
import unicodedata

from traslitterazione import (FINE_DOMANDA, I_A_U, NEGAZIONE, PARTICELLE, POS_SENZA_SEGNO,
                              _hira, _kanji, _parole)

_NON_ASCII = re.compile(r"[^\x00-\x7f]")
_PARENTESI = re.compile(r"[(（]([^)）]*)[)）]")
_SINONIMI = re.compile(r"[、,，/／・]")
_PUNT = re.compile(r"[\s\W_]+", re.UNICODE)
_PREFISSI = ("を", "に", "が", "で", "と")      # 'を見る' -> anche '見る'


def chiave(testo):
    """Chiave di ricerca: NFKC, minuscolo, senza spazi ne' punteggiatura (i caratteri restano)."""
    if not testo:
        return ""
    return _PUNT.sub("", unicodedata.normalize("NFKC", str(testo)).lower())


def _giapponese_e_romaji(lemma):
    """'私 watashi 1293' -> ('私', ['watashi']);  '(大きな)エビ ooki na ebi' -> ('(大きな)エビ', [...])."""
    pezzi = unicodedata.normalize("NFC", str(lemma or "")).split()
    jp, lat = [], []
    for p in pezzi:
        if not lat and (_NON_ASCII.search(p) or not jp):
            jp.append(p)
        else:
            lat.append(p)
    while lat and lat[-1].isdigit():            # numero del video
        lat.pop()
    if jp and not _NON_ASCII.search(jp[0]) and lat == [] and len(jp) == 1:
        return jp[0], []                        # solo cifre: '100'
    return "".join(jp), lat


# ------------------------------------------------------------------------------------------
# indice: parola giapponese -> sensi
# ------------------------------------------------------------------------------------------
_indici = {}


def indice(diz):
    k = id(diz)
    if k in _indici and _indici[k][1] is diz.voci:
        return _indici[k][0]
    ind = {}
    for righe in diz.voci.values():
        for r in righe:
            lemma = r.get("lemma") or ""
            if not _NON_ASCII.search(lemma) and _NON_ASCII.search(r.get("glossa") or ""):
                lemma = (r.get("glossa") or "").replace("-", " ")   # '私-WATASHI-1293'
            jp, lat = _giapponese_e_romaji(lemma)
            if not jp:
                continue
            sensi = [s for s in _PARENTESI.findall(jp) if s.strip()]
            base = _PARENTESI.sub("", jp).lstrip("~～〜")
            parole = [w for w in _SINONIMI.split(base) if w.strip()]
            for pos, w in enumerate(parole):
                forme = [w]
                if len(w) > 2 and w.startswith(_PREFISSI):
                    forme.append(w[1:])
                for f in forme:
                    ch = chiave(f)
                    if ch:
                        ind.setdefault(ch, []).append(
                            {"riga": r, "posto": pos, "sensi": sensi, "parola": w, "romaji": lat,
                             "n_sinonimi": len(parole)})
    _indici[k] = (ind, diz.voci)
    return ind


def _scegli(cand, frase):
    def punteggio(c):
        nel_contesto = any(s and s in frase for sv in c["sensi"] for s in _SINONIMI.split(sv))
        return (nel_contesto, c["posto"] == 0, not c["sensi"], c["n_sinonimi"] == 1,
                c["riga"].get("priorita") or 0)
    return sorted(cand, key=punteggio, reverse=True)[0]


def glossa_breve(c, parola):
    """'私-WATASHI-1293' -> '私(watashi)'. Romaji solo per le voci di una parola (non per le frasi)."""
    lat = c["romaji"]
    if c["n_sinonimi"] == 1 and not c["sensi"] and 0 < len(lat) <= 3:
        return f"{parola}({''.join(lat).lower()})"
    return parola


def _nodo(c, parola, categoria="argomento"):
    r = c["riga"]
    return {"tipo": "STANDARD", "glossa": glossa_breve(c, c["parola"]), "glossa_completa": r["glossa"],
            "codice": r["codice"], "parola": parola, "categoria": categoria, "proposizione": 1,
            "espressione": None, "testa": None, "velocita": 1.0}


def _mancante(parola, segno_non_trovato):
    return {"tipo": "NON_TROVATO", "glossa": parola, "codice": segno_non_trovato, "parola": parola,
            "categoria": "argomento", "proposizione": 1, "espressione": None, "testa": None,
            "velocita": 1.0}


# ------------------------------------------------------------------------------------------
# ricerca nei caratteri (parole non trovate intere, o senza modello spaCy)
# ------------------------------------------------------------------------------------------
def _forme_base(testo, i, ind):
    """Kanji + kana coniugati -> forma del dizionario (行きます -> 行く, 食べた -> 食べる)."""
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
            if ch in ind:
                return h - i, ind[ch], pr
    return None


def _cerca_nei_caratteri(testo, ind, frase, nodi, mancanti, segno_non_trovato, max_car=10):
    i, n = 0, len(testo)
    resto = ""

    def chiudi():
        nonlocal resto
        if resto and not all(_hira(c) for c in resto):
            mancanti.append(resto)
            nodi.append(_mancante(resto, segno_non_trovato))
        resto = ""

    while i < n:
        trovato = None
        for k in range(min(max_car, n - i), 0, -1):
            pezzo = testo[i:i + k]
            if (k == 1 and _hira(pezzo)) or (k <= 2 and all(_hira(c) for c in pezzo)):
                continue                             # particelle e desinenze in kana: niente segno
            ch = chiave(pezzo)
            if ch and ch in ind:
                trovato = (k, ch)
                break
        fb = _forme_base(testo, i, ind)
        # vince il pezzo che consuma piu' caratteri: 行きます -> 行く (non il kanji 行 da solo)
        if trovato and not (fb and fb[0] > trovato[0]):
            k, ch = trovato
            chiudi()
            nodi.append(_nodo(_scegli(ind[ch], frase), testo[i:i + k]))
            i += k
            continue
        if fb:
            chiudi()
            nodi.append(_nodo(_scegli(fb[1], frase), testo[i:i + fb[0]]))
            i += fb[0]
            continue
        c = testo[i]
        if not chiave(c):
            chiudi()
        elif _hira(c):
            if resto and not _hira(resto[-1]):
                chiudi()                             # kanji non trovati, poi kana: separa
        else:
            resto += c
        i += 1
    chiudi()


# ------------------------------------------------------------------------------------------
def struttura(frase, diz, profilo, segno_non_trovato="parola-non-trovata"):
    """Stessa uscita di strutturatore.struttura (playlist, glosse, mancanti ...)."""
    tr = profilo.get("traslitterazione", {})
    frase = unicodedata.normalize("NFKC", frase)
    ind = indice(diz)
    parole = _parole(frase, tr.get("modello"))
    nodi, mancanti = [], []
    negativa = any(b in NEGAZIONE for _, b, _ in parole) or "ません" in frase
    max_par, i = 6, 0
    while i < len(parole):
        preso = False
        for k in range(min(max_par, len(parole) - i), 0, -1):
            gruppo = parole[i:i + k]
            if k == 1 and gruppo[0][2] in POS_SENZA_SEGNO:
                continue
            testi = "".join(t for t, _, _ in gruppo)
            con_base = "".join(t for t, _, _ in gruppo[:-1]) + gruppo[-1][1]
            for prova in (testi, con_base):
                ch = chiave(prova)
                if ch and ch in ind and not (len(prova) <= 2 and all(_hira(c) for c in prova)):
                    nodi.append(_nodo(_scegli(ind[ch], frase), testi))
                    i += k
                    preso = True
                    break
            if preso:
                break
        if preso:
            continue
        testo, base, cat = parole[i]
        if cat not in POS_SENZA_SEGNO and testo not in PARTICELLE and chiave(testo):
            _cerca_nei_caratteri(base if chiave(base) in ind else testo, ind, frase, nodi, mancanti,
                                 segno_non_trovato)
        i += 1

    if negativa:          # segno della negazione in fondo, se il dizionario lo ha
        for ch in ("ない", "無い", "否定", "いいえ"):
            if chiave(ch) in ind:
                nd = _nodo(_scegli(ind[chiave(ch)], frase), "(negazione)", "negazione")
                nd["testa"] = "no"
                nodi.append(nd)
                break
    domanda = frase.strip().endswith(FINE_DOMANDA)
    if domanda:
        for nd in nodi:
            nd["espressione"] = "surprised"
    glosse = " ".join(nd["glossa"] for nd in nodi)
    return {"testo": frase, "tipo_frase": "INTERROGATIVA" if domanda else "AFFERMATIVA",
            "negativa": negativa, "glosse": glosse,
            "proposizioni": [{"id": 1, "testo": frase, "nodi": nodi, "mancanti": mancanti}],
            "playlist": nodi, "mancanti": mancanti}
