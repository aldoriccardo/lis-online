"""
coreano.py  -  Dizionario KSL (lingua dei segni coreana) con i nomi dei segni in HANGUL.

I nomi dei video della KSL contengono la parola coreana in forma di dizionario, spesso con
dei SINONIMI separati da virgola e un "senso" tra parentesi:

    바다,해양_bada-haeyang.mp4             -> segno valido per 바다 e per 해양
    (과일)배_bae.mp4                        -> 배 nel senso di "frutto" (pera), non "nave"
    (공간이)좁다,비좁다_jopda-bijopda.mp4   -> 좁다 e 비좁다, detto di uno spazio

Nel database la chiave e' "바다 해양" (sinonimi uniti): qui si costruisce un indice con una
voce per OGNI sinonimo, cosi' "바다" trova il segno anche da solo.

La frase coreana viene divisa in morfemi con Kiwi (pip install kiwipiepy), che da' la forma
base delle parole: 가요 -> 가/VV + 아요 -> 가다,  공부했어요 -> 공부하다,  바다에 -> 바다.
Senza Kiwi si usa un metodo semplice: si tolgono le particelle (에, 를, 에서...) e per i verbi
si prova "inizio della parola + 다" (funziona coi verbi regolari, non con 갔다, 들어요...).

Attivato dal profilo della lingua dei segni (profili/lingue_segni.json):
    "traslitterazione": {"sistema": "hangul"}

L'ordine dei segni resta quello della frase coreana: il coreano e' SOV come la KSL.
"""
import re
import unicodedata

try:
    from kiwipiepy import Kiwi
    _kiwi = None
except ImportError:          # pip install kiwipiepy
    Kiwi = None
    _kiwi = None

# particelle e terminazioni da togliere in fondo alla parola (metodo semplice, senza Kiwi)
PARTICELLE = sorted([
    "에서부터", "으로부터", "에게서", "한테서", "께서는", "에서는", "에서도", "으로는", "이라고",
    "에서", "에게", "한테", "으로", "부터", "까지", "처럼", "보다", "하고", "이나", "이랑", "께서",
    "라고", "마다", "조차", "밖에", "은", "는", "이", "가", "을", "를", "에", "의", "로", "와", "과",
    "도", "만", "께", "랑", "나", "요",
], key=len, reverse=True)

NEGAZIONE_PAROLE = ("안", "못", "않", "없", "아니")
DOMANDA_FINALI = ("까", "니", "냐", "나요", "가요?", "까요")

_SEPARATORI = re.compile(r"[\s,，.。!?？！;:：\"'“”‘’()（）\[\]{}~…·]+")
_PARENTESI = re.compile(r"[(（]([^)）]*)[)）]")
_HANGUL_O_ALFANUM = re.compile(r"[0-9A-Za-z가-힣ㄱ-ㆎ]")


def _n(s):
    return unicodedata.normalize("NFC", str(s or "")).strip()


def _togli_particella(parola):
    """'바다에' -> '바다'. Restituisce [] se non c'e' nessuna particella da togliere."""
    out = []
    for p in PARTICELLE:
        if parola.endswith(p) and len(parola) > len(p):
            out.append(parola[: -len(p)])
    return out


# ------------------------------------------------------------------------------------------
# indice: sinonimo -> sensi
# ------------------------------------------------------------------------------------------
_indici = {}     # id(dizionario) -> (numero voci, indice)


def indice(diz):
    """Indice con una voce per ogni sinonimo. Si ricostruisce se il dizionario e' stato ricaricato."""
    chiave_cache = id(diz)
    n = len(diz.voci)
    if chiave_cache in _indici and _indici[chiave_cache][0] == n and _indici[chiave_cache][2] is diz.voci:
        return _indici[chiave_cache][1]
    ind = {}
    for chiave, righe in diz.voci.items():
        testo = _n(chiave)
        sensi = [s.strip() for s in _PARENTESI.findall(testo) if s.strip()]
        base = _PARENTESI.sub(" ", testo)
        parole = [w.strip("-–—_ ") for w in _SEPARATORI.split(base)]
        parole = [w for w in parole if w and _HANGUL_O_ALFANUM.search(w)]
        for pos, w in enumerate(parole):
            for r in righe:
                ind.setdefault(w, []).append({"riga": r, "posto": pos, "sensi": sensi})
    _indici[chiave_cache] = (n, ind, diz.voci)
    return ind


def _scegli(cand, frase):
    """Il senso migliore: contesto tra parentesi presente nella frase, poi parola principale
    (primo sinonimo), poi senza contesto, poi priorita'."""
    def punteggio(c):
        nel_contesto = 0
        for s in c["sensi"]:
            for w in _SEPARATORI.split(s):
                nuclei = [w] + _togli_particella(w)
                if any(len(x) >= 1 and x in frase for x in nuclei if x):
                    nel_contesto = 1
        return (nel_contesto, c["posto"] == 0, not c["sensi"], c["riga"].get("priorita") or 0)
    return sorted(cand, key=punteggio, reverse=True)[0]


# ------------------------------------------------------------------------------------------
# forme base delle parole della frase
# ------------------------------------------------------------------------------------------
def _kiwi_pronto():
    global _kiwi
    if Kiwi is None:
        return None
    if _kiwi is None:
        try:
            _kiwi = Kiwi()
        except Exception as e:
            print(f"[coreano] Kiwi non disponibile ({e}): uso il metodo semplice")
            return None
    return _kiwi


_CONTENUTO = ("NN", "NP", "NR", "XR", "MAG", "MAJ", "MM", "IC", "SL", "SN", "SH", "XPN")
_VERBALE = ("VV", "VA", "VX", "XSV", "XSA")


def _candidati_kiwi(eojeol, kiwi):
    """Forme da cercare nel dizionario per una parola (eojeol), dalla piu' lunga alla piu' corta."""
    morfemi = [(t.form, t.tag.split("-")[0]) for t in kiwi.tokenize(eojeol)]
    utili = [(f, t) for f, t in morfemi
             if t.startswith(_CONTENUTO) or t.startswith(_VERBALE)]
    if not utili:
        return [], morfemi
    cand = []
    # 1) tutta la parola senza particelle/desinenze: 공부/NNG 하/XSV -> 공부하다
    unita = "".join(f for f, _ in utili)
    if utili[-1][1].startswith(_VERBALE):
        cand.append(unita + "다")
    cand.append(unita)
    # 2) ogni pezzo da solo: nomi cosi' come sono, verbi/aggettivi + 다
    for f, t in utili:
        if t.startswith(("VV", "VA", "VX")):
            cand.append(f + "다")
        elif t.startswith(_CONTENUTO):
            cand.append(f)
    return list(dict.fromkeys(cand)), morfemi


FINALI_VERBALI = ("요", "다", "니다", "어", "아", "고", "지", "서", "면", "죠", "네", "까", "니", "냐", "자")


def _candidati_semplici(eojeol):
    cand = []
    if eojeol.endswith(FINALI_VERBALI):              # verbo: 가요 -> 가다, 먹어요 -> 먹다, 켜다
        if eojeol.endswith("다"):
            cand.append(eojeol)
        cand += [eojeol[:k] + "다" for k in range(len(eojeol) - 1, 0, -1)]
    cand += _togli_particella(eojeol)                # nome + particella: 바다에 -> 바다
    cand.append(eojeol)
    cand += [eojeol[:k] for k in range(len(eojeol) - 1, 1, -1)]   # 학생이에요 -> 학생
    return list(dict.fromkeys(cand))


# ------------------------------------------------------------------------------------------
# traduzione della frase in segni (stessa uscita di strutturatore.struttura)
# ------------------------------------------------------------------------------------------
_TRASCRIZIONE = re.compile(r"\(([^()]*)\)\s*$")


def glossa_breve(c, parola):
    """Solo il sinonimo trovato, con la sua trascrizione: '자신-나-저-내(jasin na jeo nae)' -> '저(jeo)'.
    Se la trascrizione non si riesce ad allineare ai sinonimi resta solo la parola coreana."""
    g = re.sub(r"#\d+$", "", _n(c["riga"].get("glossa")))     # '관(gwan)#2' = variante 2
    m = _TRASCRIZIONE.search(g)
    if m:
        lat = m.group(1).split()
        nomi = g[: m.start()]
        n_sin = len([w for w in _SEPARATORI.split(_PARENTESI.sub(" ", nomi).replace("-", " "))
                     if w and _HANGUL_O_ALFANUM.search(w)])
        if len(lat) == n_sin and c["posto"] < len(lat):
            return f"{parola}({lat[c['posto']]})"
    return parola


def _nodo(c, parola, chiave, categoria="argomento"):
    r = c["riga"]
    return {"tipo": "STANDARD", "glossa": glossa_breve(c, chiave), "glossa_completa": r["glossa"],
            "codice": r["codice"], "parola": parola,
            "categoria": categoria, "proposizione": 1, "espressione": None, "testa": None,
            "velocita": 1.0}


def _mancante(parola, segno_non_trovato):
    return {"tipo": "NON_TROVATO", "glossa": parola, "codice": segno_non_trovato, "parola": parola,
            "categoria": "argomento", "proposizione": 1, "espressione": None, "testa": None,
            "velocita": 1.0}


def struttura(frase, diz, profilo, segno_non_trovato="parola-non-trovata"):
    frase = _n(frase)
    ind = indice(diz)
    kiwi = _kiwi_pronto()
    nodi, mancanti = [], []
    negativa = False

    for eojeol in _SEPARATORI.split(frase):
        if not eojeol or not _HANGUL_O_ALFANUM.search(eojeol):
            continue
        if kiwi is not None:
            cand, morfemi = _candidati_kiwi(eojeol, kiwi)
            if any(f in NEGAZIONE_PAROLE and (t.startswith(("MAG", "VX", "VA", "VCN"))) for f, t in morfemi):
                negativa = True
            if not cand:          # solo particelle/desinenze: niente segno
                continue
        else:
            cand = _candidati_semplici(eojeol)
            if eojeol in ("안", "못") or eojeol.startswith(("않", "없", "아니")):
                negativa = True

        trovata = next((c for c in cand if c in ind), None)
        if trovata is not None:
            nodi.append(_nodo(_scegli(ind[trovata], frase), eojeol, trovata))
        else:
            mancanti.append(eojeol)
            nodi.append(_mancante(eojeol, segno_non_trovato))

    domanda = frase.rstrip().endswith(("?", "？")) or frase.rstrip(" .").endswith(DOMANDA_FINALI[:3])
    if domanda:
        for nd in nodi:
            nd["espressione"] = "surprised"     # sopracciglia alzate, come nelle altre lingue
    glosse = " ".join(nd["glossa"] for nd in nodi)
    return {"testo": frase, "tipo_frase": "INTERROGATIVA" if domanda else "AFFERMATIVA",
            "negativa": negativa, "glosse": glosse,
            "proposizioni": [{"id": 1, "testo": frase, "nodi": nodi, "mancanti": mancanti}],
            "playlist": nodi, "mancanti": mancanti}
