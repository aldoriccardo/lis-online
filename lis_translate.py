"""
Traduzione  italiano -> sequenza di segni LIS (glosse)  a regole, basata sul tuo dizionario.

Cosa fa, in ordine:
 1. analizza la frase con spaCy (parole, lemmi, categoria grammaticale)c
 2. cerca nel dizionario prima le espressioni di piu' parole ("a due livelli"), poi le singole
    parole, provando forma scritta e lemma ("vado" -> "andare")
 3. tralascia le parole che in LIS di solito non si segnano (articoli, preposizioni, ausiliari)
 4. se una parola ha piu' segni (es. "maggiore_aggettivo" / "maggiore_sostantivo") sceglie
    quello che corrisponde alla categoria grammaticale nella frase
 5. le parole non trovate (nomi propri, ecc.) vengono fatte in dattilologia, lettera per lettera
 6. riordina in stile LIS: TEMPO ... oggetti/luoghi ... VERBO  NEGAZIONE  DOMANDA

E' una traduzione semplificata: la LIS ha una grammatica propria (spazio, classificatori,
componenti non manuali) che le regole non possono coprire. E' pensata come base da migliorare.
"""
import os
import re
import unicodedata

import config

try:
    import spacy
    _NLP = spacy.load("it_core_news_sm")
except Exception as e:  # spaCy non installato: si usa un analizzatore minimo
    print("ATTENZIONE: spaCy non disponibile, traduzione semplificata:", e)
    _NLP = None

# Forme irregolari frequenti che il modello piccolo di spaCy non riconduce al lemma.
# Puoi aggiungerne liberamente: forma -> lemma
FORME_IRREGOLARI = {}
_IRR = {
    "andare": "vado vai va andiamo andate vanno andavo andava andavamo andavano andrò andrai andrà andremo andranno vada vadano andato andata andati andate andando andassi",
    "essere": "sono sei è siamo siete ero eri era eravamo erano sarò sarai sarà saremo saranno sia siano stato stata stati state fui fu",
    "avere": "ho hai ha abbiamo avete hanno avevo aveva avevano avrò avrà abbia abbiano avuto",
    "fare": "faccio fai fa facciamo fate fanno facevo faceva farò farà faccia fatto fatta fatti",
    "dire": "dico dici dice diciamo dite dicono dicevo diceva dirò detto detta",
    "venire": "vengo vieni viene veniamo venite vengono venivo veniva verrò verrà venga venuto venuta venuti",
    "stare": "sto stai sta stiamo state stanno stavo stava starò starà stia stato",
    "dare": "do dai dà diamo date danno davo dava darò darà dia dato",
    "potere": "posso puoi può possiamo potete possono potevo poteva potrò potrà possa potuto",
    "volere": "voglio vuoi vuole vogliamo volete vogliono volevo voleva vorrò vorrei vorrebbe voglia voluto",
    "dovere": "devo devi deve dobbiamo dovete devono dovevo doveva dovrò dovrà debba dovuto",
    "sapere": "so sai sa sappiamo sapete sanno sapevo sapeva saprò saprà sappia saputo",
    "uscire": "esco esci esce usciamo uscite escono uscivo usciva uscirò esca uscito",
    "bere": "bevo bevi beve beviamo bevete bevono bevevo beveva berrò bevuto",
    "vedere": "vedo vedi vede vediamo vedete vedono vedrò vedrà visto vista",
    "tenere": "tengo tieni tiene teniamo tenete tengono terrò tenga",
    "rimanere": "rimango rimani rimane rimaniamo rimangono rimarrò rimasto",
    "morire": "muoio muori muore moriamo muoiono morto morta",
    "mettere": "metto metti mette mettiamo mettono messo messa",
    "prendere": "prendo prendi prende prendiamo prendono preso presa",
    "leggere": "leggo leggi legge letto letta",
    "scrivere": "scrivo scrivi scrive scritto scritta",
    "nascere": "nasco nasci nasce nato nata nati",
    "vivere": "vivo vivi vive vissuto",
}
for _lemma, _forme in _IRR.items():
    for _f in _forme.split():
        FORME_IRREGOLARI.setdefault(_f, _lemma)

# Parole di tempo: in LIS vanno all'inizio della frase
TEMPO = {"oggi", "domani", "ieri", "dopodomani", "stamattina", "stasera", "stanotte", "adesso",
         "ora", "prima", "dopo", "poi", "presto", "tardi", "sempre", "mai", "già", "ancora",
         "lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica",
         "mattina", "pomeriggio", "sera", "notte", "settimana", "mese", "anno", "futuro", "passato"}
DOMANDA = {"chi", "cosa", "che cosa", "dove", "quando", "perché", "perche", "come", "quanto",
           "quanta", "quanti", "quante", "quale", "quali"}
NEGAZIONE = {"non", "no", "niente", "nessuno", "mai"}
# categorie grammaticali che di norma non si segnano
SALTA_POS = {"DET", "ADP", "AUX", "CCONJ", "SCONJ", "PUNCT", "SPACE", "PART"}
# ...a meno che la parola sia una di queste
TIENI_SEMPRE = {"non", "perché", "se", "ma", "anche", "con", "senza", "per"}
# corrispondenza senso del dizionario -> categoria spaCy
SENSO_POS = {"aggettivo": "ADJ", "agg": "ADJ", "sostantivo": "NOUN", "nome": "NOUN", "sost": "NOUN",
             "verbo": "VERB", "avverbio": "ADV", "avv": "ADV", "pronome": "PRON",
             "preposizione": "ADP", "congiunzione": "CCONJ", "interiezione": "INTJ"}


def norm(s):
    """minuscole, senza spazi doppi; gli accenti restano (perché != perche)."""
    s = unicodedata.normalize("NFC", s.lower().strip())
    s = s.replace("’", "'")
    return re.sub(r"\s+", " ", s)


# ------------------------------------------------------------------------------------------
# Dizionario
# ------------------------------------------------------------------------------------------
class Dizionario:
    def __init__(self):
        self.voci = {}      # parola/espressione normalizzata -> lista di {file, senso}
        self.lettere = {}   # "a" -> "a" (file della lettera per la dattilologia)
        self.max_parole = 1
        self.carica()

    def _aggiungi(self, parola, file, senso=""):
        if not os.path.exists(os.path.join(config.VRMA_DIR, file + ".vrma")):
            return  # segno nel DB ma animazione non ancora generata
        p = norm(parola)
        self.voci.setdefault(p, []).append({"file": file, "senso": norm(senso or "")})
        self.max_parole = max(self.max_parole, len(p.split()))
        if len(p) == 1 and p.isalpha():
            self.lettere[p] = file

    def carica(self):
        self.voci, self.lettere, self.max_parole = {}, {}, 1
        if config.DIZIONARIO_SORGENTE == "mysql":
            import pymysql
            con = pymysql.connect(**config.MYSQL, charset="utf8mb4",
                                  cursorclass=pymysql.cursors.DictCursor)
            with con.cursor() as cur:
                cur.execute(config.MYSQL_QUERY)
                for r in cur.fetchall():
                    self._aggiungi(r["parola"], r["file"], r.get("senso") or "")
            con.close()
        else:
            for f in os.listdir(config.VRMA_DIR):
                if not f.endswith(".vrma"):
                    continue
                stem = f[:-5]
                parola, _, senso = stem.partition("_")
                self._aggiungi(parola.replace("-", " "), stem, senso)
        print(f"Dizionario: {len(self.voci)} voci, {len(self.lettere)} lettere")

    def cerca(self, chiave, pos=None):
        cand = self.voci.get(norm(chiave))
        if not cand:
            return None
        if pos and len(cand) > 1:
            for c in cand:
                if SENSO_POS.get(c["senso"]) == pos:
                    return c
        return cand[0]


DIZ = Dizionario()


# ------------------------------------------------------------------------------------------
# Analisi della frase
# ------------------------------------------------------------------------------------------
def analizza(testo):
    """Lista di token: {testo, lemma, pos, fine_frase}"""
    out = []
    if _NLP is not None:
        for t in _NLP(testo):
            if t.is_space:
                continue
            low = norm(t.text)
            lemma = FORME_IRREGOLARI.get(low, norm(t.lemma_))
            out.append({"testo": t.text, "low": low, "lemma": lemma, "pos": t.pos_})
    else:
        for w in re.findall(r"\w+|[^\w\s]", testo):
            low = norm(w)
            out.append({"testo": w, "low": low, "lemma": FORME_IRREGOLARI.get(low, low),
                        "pos": "PUNCT" if not w[0].isalnum() else "X"})
    return out


def _voce(glossa, file, parola, tipo, ruolo="altro", velocita=1.0):
    return {"glossa": glossa, "file": file, "parola": parola, "tipo": tipo, "ruolo": ruolo,
            "velocita": velocita}


def traduci(testo):
    toks = analizza(testo)
    frasi, corrente = [], []
    mancanti = []
    i = 0
    while i < len(toks):
        t = toks[i]
        if t["pos"] == "PUNCT":
            if t["low"] in {".", "?", "!", ";"} and corrente:
                frasi.append((corrente, t["low"] == "?")); corrente = []
            i += 1
            continue
        # 1) espressioni di piu' parole (la piu' lunga possibile), su forme e lemmi
        trovato = False
        for n in range(min(DIZ.max_parole, len(toks) - i), 1, -1):
            seg = toks[i:i + n]
            if any(s["pos"] == "PUNCT" for s in seg):
                continue
            for chiave in (" ".join(s["low"] for s in seg), " ".join(s["lemma"] for s in seg)):
                v = DIZ.cerca(chiave)
                if v:
                    testo_seg = " ".join(s["testo"] for s in seg)
                    corrente.append(_voce(chiave.upper(), v["file"], testo_seg, "segno"))
                    i += n; trovato = True
                    break
            if trovato:
                break
        if trovato:
            continue
        # 2) parola singola
        low, lemma, pos = t["low"], t["lemma"], t["pos"]
        ruolo = ("tempo" if (low in TEMPO or lemma in TEMPO) else
                 "domanda" if low in DOMANDA else
                 "negazione" if low in NEGAZIONE else
                 "verbo" if pos == "VERB" else "altro")
        v = DIZ.cerca(lemma, pos) or DIZ.cerca(low, pos)
        if v:
            corrente.append(_voce(lemma.upper(), v["file"], t["testo"], "segno", ruolo))
        elif pos in SALTA_POS and low not in TIENI_SEMPRE:
            pass  # articoli, preposizioni, ausiliari: non si segnano
        elif config.DATTILOLOGIA and low.isalpha() and all(c in DIZ.lettere for c in low):
            for c in low:
                corrente.append(_voce(c.upper(), DIZ.lettere[c], t["testo"], "dattilologia", ruolo,
                                      config.VELOCITA_LETTERE))
        else:
            mancanti.append(t["testo"])
            corrente.append(_voce(f"[{t['testo']}]", None, t["testo"], "mancante", ruolo))
        i += 1
    if corrente:
        frasi.append((corrente, False))

    # 3) ordine LIS
    sequenza = []
    for voci, domanda in frasi:
        if config.ORDINE_LIS:
            tempo = [v for v in voci if v["ruolo"] == "tempo"]
            verbi = [v for v in voci if v["ruolo"] == "verbo"]
            neg = [v for v in voci if v["ruolo"] == "negazione"]
            dom = [v for v in voci if v["ruolo"] == "domanda"]
            resto = [v for v in voci if v["ruolo"] == "altro"]
            voci = tempo + resto + verbi + neg + dom
        if domanda and voci:
            voci[-1] = dict(voci[-1], domanda=True)  # per l'espressione interrogativa
        sequenza += voci

    glosse = []
    for v in sequenza:  # le lettere consecutive della stessa parola si scrivono unite: M-A-R-C-O
        if v["tipo"] == "dattilologia" and glosse and glosse[-1].startswith("dl:") and \
                glosse[-1].split(":", 2)[1] == v["parola"]:
            glosse[-1] += "-" + v["glossa"]
        else:
            glosse.append(f"dl:{v['parola']}:{v['glossa']}" if v["tipo"] == "dattilologia" else v["glossa"])
    glosse = [g.split(":", 2)[2] if g.startswith("dl:") else g for g in glosse]
    return {"testo": testo, "glosse": " ".join(glosse), "sequenza": sequenza, "mancanti": mancanti}


if __name__ == "__main__":
    import json, sys
    frase = " ".join(sys.argv[1:]) or "Domani vado in montagna."
    print(json.dumps(traduci(frase), ensure_ascii=False, indent=1))
