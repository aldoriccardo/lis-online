"""
tokenizer.py  -  Per ogni PROPOSIZIONE (dal chunker) produce la sequenza di SEGNI da eseguire:

  - tiene le parole che si segnano, ricondotte al lemma          vado -> ANDARE, amici -> AMICO
  - scarta articoli, preposizioni, ausiliari, copula, clitici     il, di, ho, è, mi, lo ...
    (le preposizioni dentro una multiparola restano: "a due livelli" e' un unico segno)
  - tiene i MODALI come segni a se'                               devo andare -> DOVERE ANDARE
  - nomi propri e parole senza segno -> DATTILOLOGIA              Marco -> M-A-R-C-O
  - numeri in cifre -> segni dei numeri, se esistono              25 -> DUE CINQUE (oppure dattilologia)

L'ORDINE resta quello della frase italiana: il riordino LIS e' il passo successivo.

Uso:  python tokenizer.py "Domani Marco va a Roma con sua sorella."
"""
import re
import sys
import unicodedata

import chunker
from dizionario import Dizionario
from multiparola import norma

# --- cosa scartare ----------------------------------------------------------------------
SCARTA_POS = {"DET", "ADP", "PUNCT", "SPACE", "PART", "SYM"}
SCARTA_DEP = {"det", "case", "cop", "expl", "expl:impers", "expl:pass", "expl:subj", "punct"}
# prima parte della negazione doppia: si segna solo la seconda (ne ... pas -> PAS)
NEG_SCARTATE = {"fr": {"ne", "n'"}}
# Parole per lingua scritta (la lingua dei testi: italiano per la LIS, francese per la LSF, ...)
# congiunzioni che non si segnano (le altre - ma, perché, se, quando... - si segnano)
CONG_SCARTATE = {"de": {"und", "oder", "dass"}, "it": {"e", "ed", "o", "che"}, "fr": {"et", "ou", "que"}, "es": {"y", "e", "o", "u", "que"},
                 "en": {"and", "or", "that"}, "pt": {"e", "ou", "que"}, "ru": {"и", "или", "что"}}
# possessivi: hanno un segno (MIO, TUO...), anche se grammaticalmente sono determinanti
POSSESSIVI = {"de": {"mein", "dein", "sein", "ihr", "unser", "euer"},
              "it": {"mio", "tuo", "suo", "nostro", "vostro", "loro"},
              "fr": {"mon", "ton", "son", "notre", "votre", "leur", "ma", "ta", "sa", "mes", "tes", "ses",
                     "nos", "vos", "leurs"},
              "es": {"mi", "tu", "su", "nuestro", "vuestro", "mío", "tuyo", "suyo"},
              "en": {"my", "your", "his", "her", "its", "our", "their"},
              "pt": {"meu", "teu", "seu", "nosso", "vosso"},
              "ru": {"мой", "твой", "его", "её", "наш", "ваш", "их", "свой"}}
# copula (essere): non si segna
COPULA = {"de": {"sein"}, "it": {"essere"}, "fr": {"être"}, "es": {"ser", "estar"}, "en": {"be"}, "pt": {"ser", "estar"},
          "ru": {"быть"}}
# pronomi clitici (complemento attaccato al verbo): non si segnano
CLITICI = {"it": {"mi", "ti", "si", "ci", "vi", "lo", "la", "li", "le", "gli", "ne"} |
                 {a + b for a in ("me", "te", "se", "ce", "ve", "glie") for b in ("lo", "la", "li", "le", "ne")},
           "fr": {"me", "te", "se", "le", "la", "les", "lui", "leur", "y", "en", "m'", "t'", "s'", "l'"},
           "es": {"me", "te", "se", "lo", "la", "los", "las", "le", "les", "nos", "os"} |
                 {a + b for a in ("me", "te", "se", "nos", "os") for b in ("lo", "la", "los", "las")},
           "pt": {"me", "te", "se", "o", "a", "os", "as", "lhe", "lhes", "nos", "vos"},
           "en": set(), "ru": set(), "de": set()}


# russo: verbo perfettivo con prefisso (поехать) -> stesso segno dell'imperfettivo (ехать), se manca
PREFISSI_ASPETTO = {"ru": ["пере", "при", "про", "по", "за", "вы", "до", "на", "с", "у"]}

# parole che nel testo hanno un'altra forma rispetto al segno: in ASL "I" si segna come ME
SEGNO_DI = {"en": {"i": "me"}}


def _l(tab):
    """la voce della tabella per la lingua della frase in corso"""
    return tab.get(chunker.lingua_corrente(), tab["it"])


def MODALI():
    """modali: si segnano (DOVERE, POTERE, VOLERE) - dal profilo della lingua"""
    import profili
    return set(profili.parlata(chunker.lingua_corrente()).get("modali", [])) - {"sapere", "savoir", "saber"}
CIFRE = {"0": "zero", "1": "uno", "2": "due", "3": "tre", "4": "quattro", "5": "cinque",
         "6": "sei", "7": "sette", "8": "otto", "9": "nove"}

# --- cosa fare con le parole senza segno -------------------------------------------------
DATTILOLOGIA_NOMI_PROPRI = True       # Marco, Roma, Giulia -> lettera per lettera
DATTILOLOGIA_PAROLE_MANCANTI = False  # parole comuni senza segno: True = lettera per lettera,
                                      #                             False = segnalate come mancanti


def senza_accenti(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _segno(voce, parola, tipo="segno", motivo=""):
    return {"tipo": tipo, "parola": parola, "glossa": voce["glossa"], "codice": voce["codice"],
            "classe": voce["classe"], "motivo": motivo}


def dattilologia(parola, diz):
    """Lettere della parola -> segni delle lettere. None se manca qualche lettera."""
    # senza accenti, ma la ñ resta ñ (e' una lettera dell'alfabeto spagnolo)
    lettere = [c for c in senza_accenti(parola.lower().replace("ñ", "\0")).replace("\0", "ñ") if c.isalpha()]
    if not lettere or any(c not in diz.lettere for c in lettere):
        return None
    # lettere di due caratteri se nel dizionario c'e' il loro segno: doppie italiane (anna -> A-NN-A)
    # e digrammi spagnoli (chema -> CH-E-M-A, llave -> LL-A-V-E)
    unita, i = [], 0
    while i < len(lettere):
        if i + 1 < len(lettere) and (lettere[i] + lettere[i + 1]) in diz.lettere:
            unita.append(lettere[i] + lettere[i + 1]); i += 2
        else:
            unita.append(lettere[i]); i += 1
    return [{"tipo": "dattilologia", "parola": parola, "glossa": c.upper(),
             "codice": diz.lettere[c]["codice"], "classe": "lettera", "motivo": "nome proprio / senza segno"}
            for c in unita]


def _scartare(p, nucleo):
    """Restituisce il motivo per cui la parola non si segna, oppure None."""
    lemma, pos, dep = p["lemma"], p["pos"], p["dep"]
    if p.get("multiparola"):
        return None
    if p.get("enclitico"):
        return "pronome attaccato al verbo"
    if pos in ("DET", "PRON", "ADJ") and (lemma in _l(POSSESSIVI) or p["testo"].lower() in _l(POSSESSIVI)):
        return None
    import profili
    if lemma in profili.parlata(chunker.lingua_corrente()).get("negazioni", []) \
            and p["testo"].lower() not in NEG_SCARTATE.get(chunker.lingua_corrente(), ()):
        return None      # la negazione si segna anche se e' un determinante (tedesco "kein")
    if p.get("nel_nucleo") and lemma == nucleo.get("lessicale"):
        return None  # il verbo che porta il significato si segna sempre
    if dep == "cop" or (lemma in _l(COPULA) and pos in ("AUX", "VERB")):
        return "copula (essere)"
    if pos == "AUX" or dep in ("aux", "aux:pass", "aux:tense"):
        return None if lemma in MODALI() else "ausiliare"
    if pos == "PRON" and p["testo"].lower() in _l(CLITICI):    # (mai soggetto, anche se spaCy sbaglia)
        return "pronome clitico"
    if p["testo"].lower() in NEG_SCARTATE.get(chunker.lingua_corrente(), ()):
        return "negazione (prima parte)"
    if pos == "CCONJ" and lemma in _l(CONG_SCARTATE):
        return "congiunzione"
    if pos == "SCONJ" and lemma in ("che", "que", "that", "что", "dass"):
        return "congiunzione"
    if pos in SCARTA_POS or dep in SCARTA_DEP:
        return {"DET": "articolo/determinante", "ADP": "preposizione"}.get(pos, "punteggiatura/altro")
    return None


# Lingue in cui la maiuscola in mezzo alla frase indica un nome proprio (non il tedesco)
_MAIUSCOLA_NOMI = {"it", "fr", "es", "en", "pt", "pt-BR", "ru"}
_LUOGHI = {"LOC", "GPE", "ORG", "FAC", "NORP"}


def _maiuscola_in_mezzo(p, indici_parole):
    """Parola con la maiuscola NON a inizio frase: la parola prima e' una parola, non un punto."""
    return (p["testo"][:1].isupper() and not p["testo"].isupper()
            and (p.get("i", 0) - 1) in indici_parole)


def _nome_di_persona(p, voce):
    """Il segno trovato e' quello della parola comune (stella, rosa) e il nome non e' un luogo."""
    return voce.get("pos") != "PROPN" and p.get("ent") not in _LUOGHI


def tokenizza(frase, diz):
    r = chunker.dividi(frase, getattr(diz, "lingua", "it"))
    lemmi_frase = [p["lemma"] for q in r["proposizioni"] for p in q["parole"]]
    indici_parole = {p.get("i") for q in r["proposizioni"] for p in q["parole"]}
    maiuscole = chunker.lingua_corrente() in _MAIUSCOLA_NOMI
    for q in r["proposizioni"]:
        segni, scartati, mancanti = [], [], []
        for p in q["parole"]:
            inizio = len(segni)
            try:
                motivo = _scartare(p, q["nucleo"])
                if motivo:
                    scartati.append({"parola": p["testo"], "motivo": motivo})
                    continue
                parola, lemma, pos = p["testo"], p["lemma"], p["pos"]
                # numeri scritti in cifre
                if re.fullmatch(r"\d+", parola):
                    cifre = [diz.scegli(CIFRE[c], "NUM")[0] for c in parola]
                    if all(cifre):
                        segni += [_segno(v, parola, "segno", "cifra") for v in cifre]
                        continue
                contesto = [l for l in lemmi_frase if l != lemma]
                # nomi propri: prima si cerca un segno (es. ROMA), altrimenti dattilologia.
                # E' un nome proprio se spaCy lo dice (PROPN) oppure se e' scritto con la maiuscola
                # ed e' riconosciuto come persona/luogo/organizzazione ("Marco" a inizio frase).
                in_mezzo = maiuscole and _maiuscola_in_mezzo(p, indici_parole)
                nome_proprio = pos == "PROPN" or in_mezzo or (parola[:1].isupper() and p.get("ent") in ("PER", "LOC", "ORG", "MISC")
                                                  and not diz.scegli(lemma, pos, [])[0])
                if nome_proprio:
                    voce, mot, _ = diz.scegli(lemma, pos, contesto)
                    if voce is None:
                        voce, mot, _ = diz.scegli(parola, pos, contesto)
                    # "Stella", "Rosa", "Sole" come nomi di persona: il segno STELLA (astro) e' sbagliato
                    if voce is not None and (pos == "PROPN" or in_mezzo) and _nome_di_persona(p, voce):
                        dl = dattilologia(parola, diz)
                        if dl:
                            for s in dl:
                                s["motivo"] = "nome di persona: dattilologia (il segno trovato e' della parola comune)"
                            segni += dl; continue
                    if voce is not None:
                        segni.append(_segno(voce, parola, motivo=mot)); continue
                    dl = dattilologia(parola, diz) if DATTILOLOGIA_NOMI_PROPRI else None
                    if dl:
                        segni += dl; continue
                    mancanti.append(parola)
                    segni.append({"tipo": "mancante", "parola": parola, "glossa": f"[{parola}]",
                                  "codice": None, "classe": None, "motivo": "nome proprio senza segno"})
                    continue
                # equivalenza con piu' segni: 'pasado mañana' -> 'mañana + después'
                sost = lemma if "+" in lemma else getattr(diz, "equivalenze", {}).get(norma(lemma), "")
                if "+" in sost and not diz.voci.get(norma(lemma)):
                    pezzi = [diz.scegli(x.strip(), "NOUN", contesto)[0] for x in sost.split("+")]
                    if all(pezzi):
                        segni += [_segno(v, parola, "segno", f"equivalenza: {parola} = {sost}") for v in pezzi]
                        continue
                voce, mot, alt = diz.scegli(lemma, pos, contesto)
                if voce is None and lemma != parola.lower():
                    voce, mot, alt = diz.scegli(parola.lower(), pos, contesto)
                altro = SEGNO_DI.get(chunker.lingua_corrente(), {}).get(parola.lower())
                if voce is None and altro:
                    voce, mot, alt = diz.scegli(altro, pos, contesto)
                if voce is None and pos == "VERB":
                    for pre in PREFISSI_ASPETTO.get(chunker.lingua_corrente(), ()):
                        if lemma.startswith(pre) and len(lemma) - len(pre) >= 3:
                            voce, mot, alt = diz.scegli(lemma[len(pre):], pos, contesto)
                            if voce is not None:
                                mot = f"senza prefisso: {lemma} -> {lemma[len(pre):]}"
                                break
                if voce is not None:
                    s = _segno(voce, parola, motivo=mot)
                    if alt:
                        s["alternative"] = [a["glossa"] for a in alt]
                    segni.append(s)
                    continue
                # parola con la maiuscola che non e' nel dizionario (ne' maiuscola ne' minuscola):
                # e' un nome (Aldo, Ottavio) -> lettera per lettera
                # (se la parola c'e' nel dizionario con un'altra categoria non e' un nome: non si fa lo spelling)
                con_maiuscola = maiuscole and parola[:1].isupper() and not parola.isupper() \
                    and not diz.voci.get(norma(lemma)) and not diz.voci.get(norma(parola))
                dl = dattilologia(parola, diz) if (DATTILOLOGIA_PAROLE_MANCANTI or
                                                   (DATTILOLOGIA_NOMI_PROPRI and con_maiuscola)) else None
                if dl:
                    if con_maiuscola:
                        for s in dl:
                            s["motivo"] = "parola con la maiuscola non nel dizionario: dattilologia"
                    segni += dl; continue
                mancanti.append(parola)
                segni.append({"tipo": "mancante", "parola": parola, "glossa": f"[{lemma}]",
                              "codice": None, "classe": None, "motivo": mot})
            finally:
                for s in segni[inizio:]:
                    s["_p"] = p
        q["segni"], q["scartati"], q["mancanti"] = segni, scartati, mancanti
        # info sintattiche per lo strutturatore
        per_parola = {}
        for p in q["parole"]:
            per_parola[p["testo"]] = p
        for s in segni:
            p = s.pop("_p", None)
            if p:
                s.update({"i": p["i"], "head": p["head"], "lemma": p["lemma"], "pos": p["pos"],
                          "dep": p["dep"], "case": p.get("case", []), "morph": p.get("morph", "")})
    return r


def glosse(segni):
    """['M','A','R','C','O'] della stessa parola -> 'M-A-R-C-O'"""
    out = []
    for s in segni:
        dl = s["tipo"] in ("dattilologia", "DATTILOLOGIA")
        if dl and out and out[-1][0] == ("dl", s["parola"]):
            out[-1][1].append(s["glossa"])
        elif dl:
            out.append((("dl", s["parola"]), [s["glossa"]]))
        else:
            out.append((None, [s["glossa"]]))
    return " ".join("-".join(g) for _, g in out)


def stampa(r):
    print(f"\nFRASE: {r['testo']}")
    for q in r["proposizioni"]:
        print(f"  [{q['id']}] {q['testo']}   ({q['ruolo']}, {q['tempo'] or '-'})")
        print(f"      SEGNI    : {glosse(q['segni']) or '-'}")
        if q["scartati"]:
            print("      scartati : " + ", ".join(f"{s['parola']} ({s['motivo']})" for s in q["scartati"]))
        amb = [s for s in q["segni"] if s.get("alternative")]
        for s in amb:
            print(f"      ambigua  : {s['parola']} → {s['glossa']}  ({s['motivo']}; altre: {', '.join(s['alternative'])})")
        if q["mancanti"]:
            print("      MANCANTI : " + ", ".join(q["mancanti"]))


if __name__ == "__main__":
    diz = Dizionario()
    frasi = [" ".join(sys.argv[1:])] if len(sys.argv) > 1 else [
        "Domani Marco va a Roma con sua sorella.",
        "Ho regalato una rosa a Giulia perché oggi è il suo compleanno.",
        "Non posso venire perché devo lavorare.",
        "Ieri io e i miei amici abbiamo mangiato la pizza al mare.",
        "La casa a due livelli è bella.",
        "Tu sei bravo e hai 23 anni.",
    ]
    for f in frasi:
        stampa(tokenizza(f, diz))
