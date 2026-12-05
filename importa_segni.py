"""
importa_segni.py  -  Popola il database delle lingue dei segni leggendo i NOMI dei video .mp4.
MULTILINGUE: UN DATABASE PER LINGUA DEI SEGNI (lis, lsf, lse, ...): il nome del database
e' in profili/lingue_segni.json ("database"). Il database si crea prima con crea_database.py
(oppure lo crea questo script con --crea).

Struttura delle cartelle prevista (una sotto-cartella per lingua dei segni, con il suo codice):
    LIBRERIA/
        lis/VIDEO/*.mp4      lsf/VIDEO/*.mp4      lse/VIDEO/*.mp4   ...
(i codici sono quelli di profili/lingue_segni.json; se i video sono direttamente in
 LIBRERIA/lis/*.mp4 senza la cartella VIDEO va bene lo stesso)

Uso:
    python importa_segni.py --libreria LIBRERIA --prova         (tutte le lingue: mostra cosa farebbe)
    python importa_segni.py --libreria LIBRERIA                 (tutte le lingue: scrive nel database)
    python importa_segni.py --lingua lsf --cartella LIBRERIA/lsf/VIDEO
    python importa_segni.py --libreria LIBRERIA --crea          (crea anche i database mancanti)
Si puo' rilanciare: i segni gia' presenti non vengono duplicati.

Come interpreta i nomi dei file (in ogni lingua):
    andare.mp4                  -> "andare"
    rosa_fiore.mp4              -> "rosa", senso "fiore"
    maggiore_aggettivo.mp4      -> "maggiore" (aggettivo)
    a-due-livelli.mp4           -> "a due livelli" (multiparola)
    carico-d-inquinamento.mp4   -> "carico d'inquinamento"  (apostrofi secondo la lingua)
    pomme-de-terre.mp4 (lsf)    -> "pomme de terre"         café.mp4 (lsf) -> "café"
Gli accenti vengono normalizzati (NFC): "café" scritto in due modi diversi diventa uno solo.
Alla fine stampa i NOMI PROBLEMATICI (spazi, doppi trattini, caratteri strani, doppioni).
"""
import argparse
import os
import re
import sys
import unicodedata
from collections import defaultdict

import profili
from multiparola import forma_da_nome, norma, pulisci_nome
import ripara_nomi

SENSO_POS = {"aggettivo": "ADJ", "agg": "ADJ", "sostantivo": "NOUN", "nome": "NOUN", "sost": "NOUN",
             "verbo": "VERB", "avverbio": "ADV", "avv": "ADV", "pronome": "PRON", "numero": "NUM",
             "preposizione": "ADP", "congiunzione": "CCONJ", "interiezione": "INTJ", "nome-proprio": "PROPN",
             # alcune etichette in altre lingue
             "adjectif": "ADJ", "nom": "NOUN", "verbe": "VERB", "adverbe": "ADV",
             "adjetivo": "ADJ", "sustantivo": "NOUN", "adverbio": "ADV",
             "adjective": "ADJ", "noun": "NOUN", "verb": "VERB", "adverb": "ADV",
             "substantivo": "NOUN", "advérbio": "ADV"}
CLASSE_POS = {"NUM": "numero", "PRON": "pronome", "CCONJ": "connettivo", "SCONJ": "connettivo"}
# parole di tempo/domanda/negazione per lingua scritta (servono alla classe del segno)
TEMPO = {"de": "heute morgen gestern übermorgen vorgestern früh spät immer nie vorher nachher",
         "it": "oggi domani ieri dopodomani presto tardi sempre mai prima dopo",
         "fr": "aujourd'hui demain hier tôt tard toujours jamais avant après",
         "es": "hoy mañana ayer pronto tarde siempre nunca antes después",
         "en": "today tomorrow yesterday early late always never before after",
         "pt": "hoje amanhã ontem cedo tarde sempre nunca antes depois",
         "ru": "сегодня завтра вчера рано поздно всегда никогда раньше потом"}
DOMANDA = {"de": "wer|was|wo|wann|warum|wie|wieviel|welche|welcher|wohin|woher", "it": "chi|cosa|dove|quando|perché|come|quanto|quale", "fr": "qui|quoi|où|quand|pourquoi|comment|combien|quel",
           "es": "quién|qué|dónde|cuándo|por qué|cómo|cuánto|cuál", "en": "who|what|where|when|why|how|which",
           "pt": "quem|que|onde|quando|porquê|por que|como|quanto|qual", "ru": "кто|что|где|когда|почему|как|сколько|какой"}
# espressioni di tempo di piu' parole: "1 anno fa", "1 settimana tra"
TEMPO_FINALI = {"de": {"her", "später"}, "it": {"fa", "tra"}, "fr": {"passé", "prochain"}, "es": {"pasado", "próximo"},
                "en": {"ago", "later"}, "pt": {"passado", "próximo"}}
NEGAZIONE = {"de": "nicht kein nein", "it": "non no", "fr": "non ne pas", "es": "no", "en": "not no", "pt": "não", "ru": "не нет"}


def stima_pos(forma, lingua_scritta, nlp_cache={}):
    """Categoria grammaticale stimata dalla sola parola (senza frase): da CONTROLLARE a mano."""
    import spacy
    if lingua_scritta not in nlp_cache:
        try:
            nlp_cache[lingua_scritta] = spacy.load(profili.parlata(lingua_scritta)["spacy"])
        except Exception:
            nlp_cache[lingua_scritta] = None
    nlp = nlp_cache[lingua_scritta]
    if nlp is None:
        return "NOUN"
    doc = nlp(forma)
    root = doc[:].root if len(doc) > 1 else doc[0]
    return root.pos_ if root.pos_ in ("NOUN", "VERB", "ADJ", "ADV", "NUM", "PRON", "ADP", "CCONJ", "SCONJ", "INTJ", "PROPN") else "NOUN"


SPECIALI = {"file non trovato", "parola non trovata"}   # video di servizio (non sono parole)


def problemi_nome(stem):
    """Solo i casi da CORREGGERE. Spazi, apostrofi, 'banana_' (variante), '(senso)' vanno bene."""
    p = []
    if stem != unicodedata.normalize("NFC", stem):
        p.append("accenti in forma scomposta (NFD)")
    if re.search(r"&#?\w+;", stem):
        p.append("contiene un codice HTML (es. &#39; al posto dell'apostrofo): rinomina il file")
    if "  " in stem or stem != stem.strip():
        p.append("spazi doppi o ai bordi")
    if "--" in stem:
        p.append("trattini doppi")
    if stem.count("(") != stem.count(")"):
        p.append("parentesi non chiusa")
    if re.search(r"[.!?;,]$", stem) and not re.fullmatch(r"[\d.]+", stem):
        p.append("punteggiatura finale (ignorata)")
    if re.search(r"[^\w\s\-'’().,!?¿¡&#;°]", unicodedata.normalize("NFC", stem)):
        p.append("caratteri insoliti")
    lettere = re.sub(r"[^\w]|\d|_", "", stem)
    # maiuscola iniziale (nomi propri: Австралия, Roma) o tutto maiuscolo (sigle: БМВ) vanno bene
    if stem != stem.lower() and not (lettere[:1].isupper() and lettere[1:] == lettere[1:].lower()) \
            and lettere != lettere.upper():
        p.append("maiuscole")
    return p


# lettere di due caratteri dell'alfabeto manuale, per lingua scritta
DIGRAFI = {"es": {"ch", "ll", "rr"}}


# parole di una sola lettera che sono parole vere (non lettere dell'alfabeto manuale)
PAROLE_UNA_LETTERA = {"ru": set("вкосуяиа")}


def e_lettera(forma, scritta="it"):
    """'a' ... 'z' (anche ñ), le doppie dell'italiano 'bb' ... 'zz', i digrammi spagnoli ch, ll, rr."""
    if not forma.isalpha():
        return False
    if len(forma) == 1:
        return forma not in PAROLE_UNA_LETTERA.get(scritta, ())
    if scritta in DIGRAFI:
        return forma in DIGRAFI[scritta]           # in spagnolo 'pp' e' una sigla, non una lettera
    return len(forma) == 2 and forma[0] == forma[1] and scritta == "it"


def separatore_nomi(nomi, impostato="auto"):
    """Come sono separate le parole nei nomi dei file di QUESTA libreria:
    ' ' (zuppa di pesce), '-' (zuppa-di-pesce) oppure '_' (zuppa_de_poisson, libreria LSF).
    'auto': se molti nomi hanno '_' e quasi nessuno ha spazi o trattini, il separatore e' '_'
    (e allora '_' NON indica piu' il senso)."""
    if impostato and impostato != "auto":
        return impostato
    n = max(1, len(nomi))
    # '_' usato solo per numerare le versioni (RSL: 'абат_1', 'авария_2'): le parole non sono separate da '_'
    if all(re.fullmatch(r"[^_]+_\d+", x) for x in nomi if "_" in x):
        return " "
    sotto = sum("_" in x.strip("_") for x in nomi) / n
    spazi = sum((" " in x) or ("-" in x) for x in nomi) / n
    return "_" if sotto > 0.05 and spazi < 0.01 else " "


def leggi_cartella_traslitterata(cartella):
    """Lingue con i nomi dei video TRASCRITTI in lettere latine con Unidecode (JSL: 'bei-gao',
    'fa-ding-nogui-ze', 'hatimitu'): la chiave e' il nome senza separatori, la parola
    originale non c'e'. Vedi traslitterazione.py."""
    import traslitterazione
    righe, problemi = [], []
    for f in sorted(os.listdir(cartella)):
        if not f.lower().endswith(".mp4"):
            continue
        codice = unicodedata.normalize("NFC", os.path.splitext(f)[0])
        chiave, base, variante = traslitterazione.chiave_da_nome(codice)
        if not chiave:
            problemi.append((f, ["nome senza lettere ne' cifre"]))
            continue
        forma = re.sub(r"[-_\s]+", " ", base).strip().lower()
        numero = bool(re.fullmatch(r"[\d\s.,-]+", base))
        righe.append({"alias": [], "variante": variante, "codice": codice, "glossa": "",
                      "classe": "numero" if numero else "lessicale", "file_mp4": f, "forma": forma,
                      "chiave": chiave, "pos": "NUM" if numero else "NOUN", "n": 1, "significato": ""})
    # versioni numerate 1, 2, 3 ... per ogni chiave ('guan-li', 'guan-li_1' -> 1, 2)
    gruppi = defaultdict(list)
    for r in righe:
        gruppi[r["chiave"]].append(r)
    for g in gruppi.values():
        for k, r in enumerate(sorted(g, key=lambda r: (r["variante"], r["codice"])), 1):
            r["variante"] = k
            r["glossa"] = r["forma"].upper().replace(" ", "-") + (f"#{k}" if k > 1 else "")
    print(f"    nomi trascritti (Unidecode): {len(righe)} segni, {len(gruppi)} chiavi diverse")
    return righe, problemi, []


def leggi_cartella_caratteri(cartella):
    """Lingue con i nomi dei video in CARATTERI CINESI (HKSL, TSL):
    '(價格)上升_Price_increase_raise_price_HKG_024_a_1081' -> lemma 上升, senso 價格, anche 價格上升.
    Vedi caratteri_cinesi.py."""
    import caratteri_cinesi as cc
    righe, problemi = [], []
    for f in sorted(os.listdir(cartella)):
        if not f.lower().endswith(".mp4"):
            continue
        codice = unicodedata.normalize("NFC", os.path.splitext(f)[0])
        p = cc.leggi_nome(codice)
        chiave = cc.chiave(p["glossa_zh"])
        if not chiave:
            motivo = ("caratteri cinesi persi nel nome (sostituiti da _): rinomina il file"
                      if re.match(r"^_+", codice) else "nel nome non ci sono caratteri cinesi")
            problemi.append((f, [motivo]))
            continue
        senso = p["senso_zh"]
        alias = []
        if senso and cc.ha_cinese(senso):
            alias.append(cc.chiave(senso) + chiave)        # anche la parola intera: 價格上升
        if not cc.ha_cinese(p["glossa_zh"]) and p["inglese"] and " " not in p["inglese"]:
            alias.append(cc.chiave(p["inglese"]))           # marchi: STARBUCK_B_starbucks -> anche 'starbucks'
        numero = bool(re.fullmatch(r"[\d一二三四五六七八九十百千萬兩〇零]+", p["glossa_zh"]))
        righe.append({"alias": [a for a in alias if a and a != chiave], "variante": p["variante"] or "a",
                      "numero_video": int(p["numero"]) if p["numero"] else 0,
                      "codice": codice, "glossa": "", "inglese": p["inglese"], "regione": p["regione"],
                      "classe": "numero" if numero else "lessicale", "file_mp4": f, "forma": p["glossa_zh"],
                      "chiave": chiave, "pos": "NUM" if numero else "NOUN", "n": 1, "significato": senso})
    # varianti numerate 1, 2, 3 ... per ogni parola e senso (a, b, c ... poi il numero del video)
    gruppi = defaultdict(list)
    for r in righe:
        gruppi[(r["chiave"], r["significato"])].append(r)
    for g in gruppi.values():
        for k, r in enumerate(sorted(g, key=lambda r: (r["variante"], r["numero_video"], r["codice"])), 1):
            r["variante"] = k
            ing = f" – {r['inglese'].lower()}" if r["inglese"] else ""
            r["glossa"] = (r["forma"] + (f"({r['significato']})" if r["significato"] else "")
                           + (f"#{k}" if k > 1 else "")
                           + (f" [{r['regione']}]" if r["regione"] in ("Nord", "Sud") else "") + ing)[:120]
    regioni = defaultdict(int)
    for r in righe:
        regioni[r["regione"] or "-"] += 1
    print(f"    nomi in caratteri cinesi: {len(righe)} segni, {len(gruppi)} parole diverse"
          f"   regioni: {dict(regioni)}   nomi da controllare: {len(problemi)}")
    return righe, problemi, []


def leggi_cartella(lingua_segni, cartella):
    prof = profili.segni(lingua_segni)
    if prof.get("traslitterazione", {}).get("sistema") == "unidecode":
        return leggi_cartella_traslitterata(cartella)
    if prof.get("traslitterazione", {}).get("sistema") == "caratteri":
        return leggi_cartella_caratteri(cartella)
    scritta = prof["lingua_scritta"]
    elisioni = profili.parlata(scritta).get("elisioni", [])
    tempo, domanda, neg = (set(TEMPO.get(scritta, "").split()), set(DOMANDA.get(scritta, "").split("|")),
                           set(NEGAZIONE.get(scritta, "").split()))
    opz = prof.get("nomi_file", {})
    stems = [os.path.splitext(f)[0] for f in os.listdir(cartella) if f.lower().endswith(".mp4")]
    stems_set = {unicodedata.normalize("NFC", x) for x in stems}
    sep = separatore_nomi(stems, opz.get("separatore", "auto"))
    # separatore del senso: con '_' tra le parole, il senso puo' essere dopo '-' (libreria LSE)
    sep_senso = opz.get("senso")
    if sep_senso is None and sep == "_":
        sep_senso = "-" if sum("-" in x for x in stems) > 0.01 * max(1, len(stems)) else ""
    # nomi tutti in MAIUSCOLO (glosse, es. DGS): e' una convenzione, non un errore
    maiuscole = opz.get("maiuscole", sum(x == x.upper() and any(c.isalpha() for c in x) for x in stems)
                        > 0.9 * max(1, len(stems)))
    # parole composte tedesche scritte con '_' (ABFALL_WIRTSCHAFT = Abfallwirtschaft)
    composti = opz.get("composti", scritta == "de")
    # la riparazione serve alle librerie con '_' (lettere accentate diventate '_'); altrove solo se richiesta
    ripara = opz.get("ripara", sep == "_")
    print(f"    parole separate da: {'spazio/trattino' if sep == ' ' else repr(sep)}"
          f"{'  - senso dopo ' + repr(sep_senso) if sep == '_' and sep_senso else ''}"
          f"{'  - riparazione dei nomi rovinati: attiva' if ripara else ''}")
    righe, problemi, visti = [], [], defaultdict(list)
    for f in sorted(os.listdir(cartella)):
        if not f.lower().endswith(".mp4"):
            continue
        stem = os.path.splitext(f)[0]
        codice = unicodedata.normalize("NFC", stem)      # = nome reale del file (senza .mp4)
        # schema 'CH_TEAU_SENSO_1_SEGNO_2': senso e segno numerati
        base, n_senso, n_segno = ripara_nomi.schema_senso_segno(codice)
        pr = problemi_nome(stem if n_senso is None else base)
        if maiuscole:
            base = base.lower()
            pr = [x for x in pr if x != "maiuscole"]
        if "\u00ad" in stem:
            pr = pr + ["trattino invisibile (U+00AD) nel nome"]
        riparato, sospetti = "", []
        if sep == "_":
            if ripara:
                base, riparato = ripara_nomi.ripara(base, scritta, elisioni, "_")
                sospetti = ripara_nomi.sospetto(base, scritta, elisioni, "_")
            # '_' e' il separatore delle parole: il senso, se c'e', e' dopo il separatore del senso
            # (LSE: 'abono-fertilizante', 'accidente-de_tráfico') oppure tra parentesi o in SENSO_n
            variante = 1
            alias = []
            # copie fatte da Windows: 'eight_(8)_-_Copia' -> doppione
            m = re.match(r"^(.*?)_*-_*copia(?:_\(\d+\))?$", base, re.IGNORECASE)
            if m:
                base, variante = m.group(1).lower(), 2
                pr = pr + ["copia di Windows ('- Copia'): probabilmente un doppione da cancellare"]
            # 'bell_1', 'eggplant_': seconda versione SE esiste anche 'bell' / 'eggplant'; altrimenti
            # e' parte del nome ('generación_del_27') o un prefisso ('kilo_', 'con_')
            m = re.match(r"^(.*?)_(\d?)$", base)
            if m and m.group(1) in stems_set and (m.group(2) == "" or len(m.group(2)) == 1):
                base, variante = m.group(1), max(variante, 2)
            base = base.strip("_").replace("_-_", ",")    # 'asl_-_american_sign_language' = sinonimi
            # sinonimi con la virgola: 'beautify,_prettify' -> un segno, due parole
            testa_nome = base.split(sep_senso)[0] if sep_senso else base
            if "," in testa_nome:
                testa, _, coda = base.partition(sep_senso) if sep_senso else (base, "", "")
                pezzi = [x.strip("_ ") for x in testa.split(",") if x.strip("_ ")]
                base = pezzi[0] + ((sep_senso + coda) if coda else "")
                alias = pezzi[1:]
            senso_txt = ""
            if sep_senso and sep_senso in base:
                base, senso_txt = base.split(sep_senso, 1)
                senso_txt = re.sub(r"[_\s]+", " ", senso_txt).strip()
                senso_txt = re.sub(r"^(la|el|los|las|le|il|lo) \(", "(", senso_txt)   # 'la_(economía)'
                if re.fullmatch(r"\(([^()]+)\)", senso_txt):
                    senso_txt = senso_txt[1:-1]
                if re.match(r"(de|del|de la)( |$)", senso_txt):   # agencia-de_viajes = agencia de viajes
                    base, senso_txt = base + "_" + senso_txt.replace(" ", "_"), ""
            forma, senso = forma_da_nome(re.sub(r"_+", " ", base), elisioni)
            senso = senso_txt or senso
            if re.fullmatch(r"\d+", senso):             # 'eight_(8)': (8) e' un altro modo di scriverlo
                alias, senso = alias + [senso], ""
            testa_nome = base.split(sep_senso)[0] if sep_senso else base
            if composti and "_" in testa_nome:
                alias.append(re.sub(r"_+", "", testa_nome))  # ABFALL_WIRTSCHAFT -> anche "abfallwirtschaft"
            alias = [forma_da_nome(re.sub(r"_+", " ", x), elisioni)[0] for x in alias]
        else:
            alias = []
            if ripara and n_senso is None and " " not in base and "_" not in base and "-" not in base:
                base, riparato = ripara_nomi.ripara(base, scritta, elisioni, " ")
            forma, senso = forma_da_nome(base, elisioni)
            variante = pulisci_nome(base)[1]             # banana_ -> 2
        if n_senso is not None:
            senso, variante = (f"senso {n_senso}" if n_senso > 1 else senso), n_segno
        if riparato:
            pr = pr + [f"riparato: {riparato}"]
        if sospetti:
            pr = pr + ["lettere perse? " + ", ".join(sospetti)]
        if pr:
            problemi.append((f, pr))
        chiave = norma(forma)
        visti[(chiave, senso.lower(), variante)].append(f)
        if e_lettera(forma, scritta):
            pos = "X"                                   # lettera dell'alfabeto manuale (anche doppia: nn)
        else:
            pos = SENSO_POS.get(senso.lower()) or stima_pos(forma, scritta)
            if pos == "PROPN" and (codice == codice.lower() or n_senso is not None or maiuscole):
                pos = "NOUN"     # parola scritta minuscola: non e' un nome proprio
        significato = "" if senso.lower() in SENSO_POS else senso.replace("-", " ")
        if pos == "X":
            classe = "lettera"
        elif chiave in SPECIALI:
            classe = "altro"
        elif forma in tempo or (" " in chiave and chiave.split()[-1] in TEMPO_FINALI.get(scritta, ())):
            classe = "tempo"
        elif forma in domanda:
            classe = "domanda"
        elif forma in neg:
            classe = "negazione"
        elif " " in chiave and not re.fullmatch(r"[\d. ]+", chiave):
            classe = "lessicale"          # espressione di piu' parole: "1 ora" non e' un numero
        else:
            classe = CLASSE_POS.get(pos, "lessicale")
        glossa = forma.upper().replace(" ", "-") + (f"({significato})" if significato else "") \
            + (f"#{variante}" if variante > 1 else "")
        righe.append({"alias": [a for a in alias if norma(a) and norma(a) != chiave], "variante": variante, "codice": codice, "glossa": glossa,
                      "classe": classe, "file_mp4": f, "forma": forma, "chiave": chiave, "pos": pos,
                      "n": len(chiave.split()), "significato": significato})
    # versioni numerate: si rinumerano 1, 2, 3... per ogni parola (авария, авария_2 -> 1, 2;
    # Австралия_1 da solo -> 1), cosi' la prima versione esistente e' sempre la preferita
    gruppi = defaultdict(list)
    for r in righe:
        gruppi[(r["chiave"], r["significato"])].append(r)
    for g in gruppi.values():
        for k, r in enumerate(sorted(g, key=lambda r: (r["variante"], r["codice"])), 1):
            if r["variante"] != k:
                r["variante"] = k
                r["glossa"] = re.sub(r"#\d+$", "", r["glossa"]) + (f"#{k}" if k > 1 else "")
    visti = defaultdict(list)
    for r in righe:
        visti[(r["chiave"], r["significato"], r["variante"])].append(r["file_mp4"])
    doppi = [(k, v) for k, v in visti.items() if len(v) > 1]
    return righe, problemi, doppi


def scrivi(righe, db):
    """db: parametri di connessione GIA' con il database della lingua (es. database='lsf')."""
    import pymysql
    con = pymysql.connect(**db, charset="utf8mb4")
    with con.cursor() as cur:
        for r in righe:
            cur.execute("""INSERT INTO segni (codice, glossa, classe, file_mp4, file_json, file_vrma)
                           VALUES (%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE id=LAST_INSERT_ID(id)""",
                        (r["codice"], r["glossa"], r["classe"], r["file_mp4"],
                         r["codice"] + ".json", r["codice"] + ".vrma"))
            segno_id = cur.lastrowid
            # la parola del nome + gli eventuali sinonimi ('beautify,_prettify', 'eight_(8)')
            for forma in [r["forma"]] + r.get("alias", []):
                chiave = r["chiave"] if forma == r["forma"] else norma(forma)
                pos = r["pos"] if forma == r["forma"] else ("NUM" if re.fullmatch(r"\d+", forma) else r["pos"])
                cur.execute("""INSERT INTO lemmi (lemma, chiave, pos, n_parole) VALUES (%s,%s,%s,%s)
                               ON DUPLICATE KEY UPDATE id=LAST_INSERT_ID(id)""",
                            (forma, chiave, pos, len(chiave.split())))
                lemma_id = cur.lastrowid
                cur.execute("""INSERT IGNORE INTO sensi (lemma_id, segno_id, significato, priorita)
                               VALUES (%s,%s,%s,%s)""", (lemma_id, segno_id, r["significato"],
                            # senza senso specifico = piu' comune; la variante 2 (banana_) passa dopo la 1
                            (10 if not r["significato"] else 0) - (r["variante"] - 1)))
    con.commit(); con.close()


def scrivi_rapporto(percorso, lingua, righe, problemi, doppi):
    """CSV con ; (Excel italiano) e BOM UTF-8, cosi' gli accenti si vedono bene."""
    import csv
    base, est = os.path.splitext(percorso)
    os.makedirs(os.path.dirname(os.path.abspath(percorso)), exist_ok=True)   # es. rapporti\
    if os.path.isdir(os.path.dirname(os.path.abspath(percorso))) and not percorso.endswith(f"_{lingua}{est}"):
        percorso = f"{base}_{lingua}{est or '.csv'}"
    prob = {f: "; ".join(p) for f, p in problemi}
    dop = {f: "doppione" for _, files in doppi for f in files}
    with open(percorso, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["file", "lemma", "chiave", "parole", "senso", "variante", "pos (da controllare)", "classe",
                    "glossa", "problemi", "sinonimi", "inglese", "regione"])
        for r in righe:
            w.writerow([r["file_mp4"], r["forma"], r["chiave"], r["n"], r["significato"], r["variante"], r["pos"],
                        r["classe"], r["glossa"], " ".join(x for x in (prob.get(r["file_mp4"]), dop.get(r["file_mp4"])) if x),
                        ", ".join(r.get("alias", [])), r.get("inglese", ""), r.get("regione", "")])
    print(f"    rapporto: {percorso}")


def cartelle_libreria(libreria):
    for nome in sorted(os.listdir(libreria)):
        base = os.path.join(libreria, nome)
        if not os.path.isdir(base):
            continue
        if nome not in profili.LINGUE_SEGNI:
            print(f"  (cartella '{nome}' ignorata: non e' un codice di profili/lingue_segni.json)")
            continue
        video = os.path.join(base, "VIDEO")
        yield nome, video if os.path.isdir(video) else base


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--libreria", help="cartella con una sotto-cartella per lingua (lis, lsf, ...)")
    ap.add_argument("--lingua", help="codice lingua dei segni (con --cartella)")
    ap.add_argument("--cartella", help="cartella dei video .mp4 di quella lingua")
    ap.add_argument("--prova", action="store_true", help="non scrive: mostra cosa farebbe")
    ap.add_argument("--rapporto", help="scrive un file .csv (si apre con Excel) con tutti i segni e i problemi; "
                                       "con piu' lingue aggiunge _<lingua> al nome")
    ap.add_argument("--crea", action="store_true", help="crea il database della lingua se non esiste")
    a = ap.parse_args()
    if a.libreria:
        lavori = list(cartelle_libreria(a.libreria))
    elif a.lingua and a.cartella:
        lavori = [(a.lingua, a.cartella)]
    else:
        ap.error("usa --libreria CARTELLA oppure --lingua CODICE --cartella CARTELLA")

    from dizionario import DB
    import crea_database
    for lingua, cartella in lavori:
        db = dict(DB, database=profili.segni(lingua).get("database", lingua))
        righe, problemi, doppi = leggi_cartella(lingua, cartella)
        multi = sum(r["n"] > 1 for r in righe)
        print(f"\n=== {lingua.upper()} ({profili.segni(lingua)['nome']}) - {cartella}  ->  database '{db['database']}'")
        n_rip = sum(any(x.startswith("riparato") for x in p) for _, p in problemi)
        n_sos = sum(any(x.startswith("lettere perse") for x in p) for _, p in problemi)
        problemi_veri = [(f, q) for f, q in ((f, [x for x in p if not x.startswith("riparato")])
                                             for f, p in problemi) if q]
        print(f"    {len(righe)} video, {multi} multiparola, {sum(r['classe'] == 'lettera' for r in righe)} lettere, "
              f"{len(doppi)} doppioni")
        print(f"    nomi riparati in automatico: {n_rip}   nomi da controllare: {len(problemi_veri)}"
              f" (di cui {n_sos} con lettere perse)")
        if a.prova:
            for r in righe[:15]:
                print(f"    {r['file_mp4']:<34} -> {r['forma']:<28} {r['pos']:<5} {r['classe']:<9} {r['glossa']}")
            if len(righe) > 15:
                print(f"    ... altri {len(righe) - 15}")
        else:
            if a.crea:
                crea_database.crea(lingua)
            elif not crea_database.esiste(db["database"]):
                print(f"    ! il database '{db['database']}' non esiste: lancia  python crea_database.py --lingua {lingua}"
                      f"   (oppure ripeti con --crea)")
                continue
            scrivi(righe, db)
            print(f"    scritti nel database '{db['database']}' ({len(righe)} segni)")
        for f, pr in problemi_veri[:30]:
            print(f"    ! {f}: {', '.join(pr)}")
        for (chiave, senso, var), files in doppi[:30]:
            print(f"    ! doppione '{chiave}{' (' + senso + ')' if senso else ''}': {', '.join(files)}")
        if a.rapporto:
            scrivi_rapporto(a.rapporto, lingua, righe, problemi, doppi)
    if not a.prova:
        print("\nOra controlla in phpMyAdmin le categorie (lemmi.pos), gli indizi e le priorita' "
              "delle parole ambigue (tabella sensi) di OGNI database. Riepilogo: SELECT * FROM v_riepilogo;")


if __name__ == "__main__":
    main()
