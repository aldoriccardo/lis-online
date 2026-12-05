"""
strutturatore.py  -  Riordina i segni di ogni proposizione secondo la grammatica della lingua dei segni
e prepara la PLAYLIST per l'avatar (con le espressioni del viso).

Riceve l'uscita del tokenizer nella lingua scritta del dizionario di destinazione.
I profili descrivono euristiche di riordino, non una grammatica completa validata.

REGOLE (R = dal tuo documento "Riassunto", + = aggiunte dalla letteratura)
  R1  Dattilologia dei nomi propri                        (gia' fatta dal tokenizer)
  R2  Parole mancanti -> nodo NON_TROVATO + segnalazione nel DB
  R3  Ordine Costituenti: SOV (es. LIS) o SVO (es. ASL)
  R4  Genitivo: prima il possessore                       il libro di Marco -> MARCO LIBRO
  R5  Negazione dopo il verbo (o secondo profilo)
  R6  Interrogativa si/no: stesso ordine + sopracciglia alzate (espressione "surprised")
      Interrogativa aperta: parola-domanda in fondo + sopracciglia corrugate ("angry")
  R7  Possessivi dopo il nome                             la mia casa -> CASA MIO
  R8  Niente genere e numero (gia' fatto: i segni sono i lemmi)
  R9  Il TEMPO va all'inizio e "comanda" finche' non cambia; se manca una parola di tempo
      e il verbo e' al passato/futuro si aggiunge un marcatore (PRIMA / FUTURO), se esiste
  +   Modali DOPO il verbo (o secondo profilo)            VENIRE POTERE NON
  +   Aggettivi e numerali DOPO il nome                   la bella casa -> CASA BELLO
  +   Subordinate condizionali/temporali PRIMA della principale, con sopracciglia alzate
      "non esco se piove" -> SE PIOVERE | USCIRE NON
  +   Copula "essere" non segnata (gia' fatta dal tokenizer)

Uso:  python strutturatore.py "Il libro di Marco non è morbido?"
"""
import sys
import profili
import tokenizer
from dizionario import Dizionario

# ------------------------------------------------------------------------------------------
# OPZIONI (modificabili)
# ------------------------------------------------------------------------------------------
SEGNO_NON_TROVATO = "parola-non-trovata"    # codice del video "parola non trovata" (R2)
MARCATORE_PASSATO = "prima"                 # R9: lemma del segno da aggiungere per il passato
MARCATORE_FUTURO = "futuro"                 #     e per il futuro (solo se esistono nel dizionario)
ASPETTO_COMPIUTO = None                     # es. "fatto": aggiunge FATTO dopo il verbo al passato
AGGETTIVI_DOPO_NOME = True
NUMERALI_DOPO_NOME = True
SUBORDINATE_PRIMA = {"se", "quando", "mentre", "appena", "dopo", "prima", "finché", "siccome"}
SALVA_SEGNALAZIONI = True                   # R2: registra le parole mancanti nella tabella segnalazioni

# espressioni VRM (devono esistere come shape keys/espressioni nell'avatar)
ESPR_DOMANDA_SI_NO = "surprised"   # sopracciglia alzate
ESPR_DOMANDA_APERTA = "angry"      # sopracciglia corrugate
ESPR_TOPIC = "surprised"           # subordinata anticipata (se..., quando...)


def _lessico(lingua):
    base = lingua.lower().split('-')[0]
    prof = profili.parlata(lingua)
    lex = prof.get("strutturatore")
    if lex is None:
        raise ValueError(f"Strutturatore non configurato per {lingua}")
    return {
        **lex,
        "modali": set(prof.get("modali", [])) - {"sapere", "savoir", "saber"},
        "negazioni": set(prof.get("negazioni", [])),
        "possessivi": set(tokenizer.POSSESSIVI.get(base, set())),
    }

# ------------------------------------------------------------------------------------------
# Unita': i segni della stessa parola restano insieme (es. le lettere di M-A-R-C-O)
# ------------------------------------------------------------------------------------------
def _unita(q):
    unita, per_i = [], {}
    for s in q["segni"]:
        i = s.get("i")
        if i in per_i:
            per_i[i]["segni"].append(s)
            continue
        u = {k: s.get(k) for k in ("i", "head", "lemma", "pos", "dep", "case", "classe", "parola", "tipo", "morph")}
        u["case"] = u["case"] or []
        u["segni"] = [s]
        per_i[i] = u
        unita.append(u)
    return unita, per_i


def _categoria(u, q, domanda_frase, lessico):
    lemma, dep, pos = (u["lemma"] or "").lower(), u["dep"], u["pos"]
    if lemma in lessico["negazioni"] or u["classe"] == "negazione":
        return "negazione"
    if dep in ("cc", "mark") and pos in ("CCONJ", "SCONJ", "ADV", "ADP"):
        return "connettivo"
    if domanda_frase and (lemma in lessico["domande"] or u["classe"] == "domanda"):
        return "domanda"
    if lemma == (q["nucleo"]["lessicale"] or "").lower() and u["tipo"] != "dattilologia":
        return "verbo"
    if lemma in lessico["modali"]:
        return "modale"
    if lemma in lessico["tempo"] or u["classe"] == "tempo":
        return "tempo"
    return "argomento"


def _linearizza_nominali(argomenti, parole_head, lessico, gramm):
    """Ordina i sintagmi nominali: genitivo prima della testa, aggettivi/possessivi/numerali dopo."""
    per_i = {u["i"]: u for u in argomenti}

    def padre(u):
        h, visti = u["head"], set()
        while h is not None and h not in per_i and h not in visti:
            visti.add(h)
            nh = parole_head.get(h)
            if nh is None or nh == h:
                return None
            h = nh
        return h if h in per_i and h != u["i"] else None

    figli = {u["i"]: [] for u in argomenti}
    radici = []
    for u in argomenti:
        p = padre(u)
        (figli[p].append(u) if p is not None else radici.append(u))

    def lin(u):
        prima, dopo = [], []
        for c in sorted(figli[u["i"]], key=lambda x: x["i"]):
            genitivo = c["dep"] in ("nmod", "nmod:poss") and (bool(set(c["case"]) & set(lessico["preposizioni_genitivo"])) or c["dep"] == "nmod:poss" or "Case=Gen" in (c.get("morph") or "")) and c["pos"] in ("NOUN", "PROPN", "PRON")
            if genitivo:
                if gramm.get("genitivo", "possessore_prima") == "possessore_prima":
                    prima += lin(c)
                else:
                    dopo += lin(c)
            elif (c["lemma"] or "").lower() in lessico["possessivi"]:
                if gramm.get("possessivo", "dopo_nome") == "prima_nome":
                    prima += lin(c)
                else:
                    dopo += lin(c)                                      # R7: CASA MIO
            elif c["dep"] == "amod" and AGGETTIVI_DOPO_NOME and gramm.get("aggettivi", "dopo_nome") == "dopo_nome":
                dopo += lin(c)
            elif c["dep"] == "nummod" and NUMERALI_DOPO_NOME:
                dopo += lin(c)
            elif c["i"] < u["i"]:
                prima += lin(c)
            else:
                dopo += lin(c)
        return prima + [u] + dopo

    return [lin(r) for r in sorted(radici, key=lambda x: x["i"])]


def struttura_proposizione(q, domanda_frase, ordine_costituenti="SOV", lessico=None, gramm=None):
    lessico = lessico if lessico is not None else _lessico("it")
    gramm = gramm or {}
    unita, _ = _unita(q)
    parole_head = {p["i"]: p["head"] for p in q["parole"]}
    gruppi = {"connettivo": [], "tempo": [], "argomento": [], "verbo": [], "modale": [],
              "negazione": [], "domanda": []}
    for u in unita:
        gruppi[_categoria(u, q, domanda_frase, lessico)].append(u)

    sintagmi = _linearizza_nominali(gruppi["argomento"], parole_head, lessico, gramm)
    soggetti = [s for s in sintagmi if any(u["dep"] in ("nsubj", "nsubj:pass") for u in s)]
    altri = [s for s in sintagmi if s not in soggetti]

    sogg_flat = [u for sintagma in soggetti for u in sintagma]
    altri_flat = [u for sintagma in altri for u in sintagma]
    verbo = list(gruppi["verbo"])
    prima_verbo, dopo_verbo, fine = [], [], []
    for categoria, default in (("modale", "dopo_verbo"), ("negazione", "fine")):
        chiave = "modali" if categoria == "modale" else categoria
        posizione = gramm.get(chiave, default)
        contenitore = prima_verbo if posizione == "prima_verbo" else dopo_verbo if posizione == "dopo_verbo" else fine
        contenitore.extend(gruppi[categoria])
    predicato = prima_verbo + verbo + dopo_verbo
    if ordine_costituenti == "SOV":
        centro = sogg_flat + altri_flat + predicato
    elif ordine_costituenti == "SVO":
        centro = sogg_flat + predicato + altri_flat
    else:
        raise ValueError(f"Ordine non supportato: {ordine_costituenti}")
    ordine = gruppi["connettivo"] + gruppi["tempo"] + centro + fine
    if gramm.get("domanda", "fine") == "inizio":
        ordine = gruppi["domanda"] + ordine
    else:
        ordine += gruppi["domanda"]

    return ordine, gruppi


def _nodo(s, q, categoria):
    tipo = {"segno": "STANDARD", "dattilologia": "DATTILOLOGIA", "mancante": "NON_TROVATO"}.get(s["tipo"], "STANDARD")
    n = {"tipo": tipo, "glossa": s["glossa"], "codice": s["codice"], "parola": s["parola"],
         "categoria": categoria, "proposizione": q["id"], "espressione": None, "testa": None,
         "velocita": 1.6 if tipo == "DATTILOLOGIA" else 1.0}
    if tipo == "NON_TROVATO":
        n["codice"] = SEGNO_NON_TROVATO
    if categoria == "negazione":
        n["testa"] = "no"   # scuotere la testa durante NON
    return n


# Ancore deittiche: solo riferimenti temporali riconoscibili, non parole
# ambigue come "sempre", "mai", "lunedì" o "mattina" senza qualificazione.
_ANCORAGGI = {
    "it": {"passato": "ieri|altro ieri|l'altro ieri|prima|passato|scorso|scorsa|scorsi|scorse",
           "presente": "oggi|adesso|ora|attualmente", "futuro": "domani|dopodomani|futuro|prossimo|prossima|prossimi|prossime"},
    "en": {"passato": "yesterday|past|last", "presente": "today|now|currently",
           "futuro": "tomorrow|future|next|day after tomorrow"},
    "fr": {"passato": "hier|avant-hier|passé|dernier|dernière", "presente": "aujourd'hui|maintenant",
           "futuro": "demain|après-demain|futur|prochain|prochaine"},
    "es": {"passato": "ayer|anteayer|pasado|último", "presente": "hoy|ahora",
           "futuro": "mañana|pasado mañana|futuro|próximo|próxima"},
    "pt": {"passato": "ontem|anteontem|passado|último", "presente": "hoje|agora",
           "futuro": "amanhã|depois de amanhã|futuro|próximo|próxima"},
    "de": {"passato": "gestern|vorgestern|vergangenheit|letzte|letzten|letzter",
           "presente": "heute|jetzt", "futuro": "morgen|übermorgen|zukunft|nächste|nächsten|nächster"},
    "ru": {"passato": "вчера|позавчера|прошлый|прошлое", "presente": "сегодня|сейчас",
           "futuro": "завтра|послезавтра|будущее|следующий"},
}


def _riferimento_esplicito(unita, lingua):
    tab = _ANCORAGGI.get(lingua.lower().split('-')[0], {})
    valori = set()
    for u in unita:
        forme = {(u.get(k) or "").casefold().replace("’", "'").strip()
                 for k in ("lemma", "parola")}
        for tempo, elenco in tab.items():
            if forme & set(elenco.split("|")):
                valori.add(tempo)
    return next(iter(valori)) if len(valori) == 1 else None


def _applica_riferimenti_temporali(blocchi, diz, lessico, lingua):
    # Si lavora nell'ordine finale di esecuzione, dopo l'eventuale anticipo
    # delle subordinate. Un riferimento locale subordinato non cambia quello
    # della proposizione principale/coordinata successiva.
    corrente = "presente"
    contesti = {}
    for b in blocchi:
        unita = b.pop("_unita_temporali", [])
        esplicito = _riferimento_esplicito(unita, lingua)
        verbale = (b.get("tempo") or "").replace("congiuntivo ", "")
        locale = b.get("ruolo", "").startswith("subordinata") or b.get("ruolo") in ("relativa", "implicita")
        ereditato = contesti.get(b.get("dipende_da"), corrente)
        riferimento = esplicito
        aggiunto = False
        if unita:
            # Un'ancora non risolta non autorizza a sopprimere marcatori futuri.
            riferimento = esplicito
        elif verbale in ("passato", "futuro"):
            riferimento = verbale
            if riferimento != ereditato:
                lemma = lessico["marcatore_passato"] if riferimento == "passato" else lessico["marcatore_futuro"]
                voce, _, _ = diz.scegli(lemma, "ADV")
                if voce:
                    nodi = b["nodi"]
                    pos = len([n for n in nodi if n["categoria"] == "connettivo"])
                    nodi.insert(pos, {"tipo": "STANDARD", "glossa": voce["glossa"], "codice": voce["codice"],
                                     "parola": f"(tempo {riferimento})", "categoria": "tempo", "proposizione": b["id"],
                                     "espressione": next((n.get("espressione") for n in nodi if n.get("espressione")), None),
                                     "testa": None, "velocita": 1.0, "aggiunto": True})
                    aggiunto = True
                else:
                    # Il nuovo riferimento non e stato espresso nella playlist.
                    riferimento = None
        elif verbale == "presente":
            # Il presente puo avere valore futuro ("domani vado ... e torno").
            riferimento = ereditato
        else:
            riferimento = None
        contesti[b["id"]] = riferimento
        if not locale:
            corrente = riferimento
        b["riferimento_temporale"] = {
            "esplicito": esplicito, "verbale": verbale, "ereditato": ereditato,
            "effettivo": riferimento, "marcatore_aggiunto": aggiunto,
        }


def struttura(frase, diz, lingua_segni="lis"):
    # Legge il profilo della lingua dei segni per applicare l'ordine corretto (SOV / SVO)
    prof = profili.segni(lingua_segni) if hasattr(profili, "segni") else {}
    if prof.get("traslitterazione", {}).get("ricerca") == "arabo":
        # lingua scritta araba, senza modello spaCy (ArSL): vedi arabo.py
        import arabo
        return arabo.struttura(frase, diz, prof, SEGNO_NON_TROVATO)
    if prof.get("traslitterazione", {}).get("ricerca") == "giapponese":
        # nomi dei video con la parola giapponese + romaji ('私_watashi_1293'): vedi giapponese.py
        import giapponese
        return giapponese.struttura(frase, diz, prof, SEGNO_NON_TROVATO)
    if prof.get("traslitterazione", {}).get("sistema") == "unidecode":
        # dizionario con i nomi trascritti in lettere latine (JSL): vedi traslitterazione.py
        import traslitterazione
        return traslitterazione.struttura(frase, diz, prof, SEGNO_NON_TROVATO)
    if prof.get("traslitterazione", {}).get("sistema") == "caratteri":
        # dizionario con i nomi in caratteri cinesi (HKSL, TSL): vedi caratteri_cinesi.py
        import caratteri_cinesi
        return caratteri_cinesi.struttura(frase, diz, prof, SEGNO_NON_TROVATO)
    if prof.get("traslitterazione", {}).get("sistema") == "hangul":
        # dizionario con i nomi in hangul e sinonimi (KSL): vedi coreano.py
        import coreano
        return coreano.struttura(frase, diz, prof, SEGNO_NON_TROVATO)
    gramm = prof.get("grammatica", {})
    ordine_costituenti = gramm.get("ordine", "SOV")

    lingua = prof.get("lingua_scritta", getattr(diz, "lingua", "it"))
    if getattr(diz, "lingua", lingua) != lingua:
        raise ValueError("Lingua del dizionario diversa dal profilo di destinazione")
    lessico = _lessico(lingua)
    r = tokenizer.tokenizza(frase, diz)
    domanda = r["interrogativa"]
    blocchi, tipo_frase, negativa = [], "AFFERMATIVA", False
    
    for q in r["proposizioni"]:
        ordine, gruppi = struttura_proposizione(q, domanda, ordine_costituenti=ordine_costituenti, lessico=lessico, gramm=gramm)
        if gruppi["domanda"]:
            tipo_frase = "INTERROGATIVA_APERTA"
        negativa = negativa or bool(gruppi["negazione"])
        nodi = []
        for u in ordine:
            cat = next(k for k, v in gruppi.items() if u in v) if any(u in v for v in gruppi.values()) else "argomento"
            nodi += [_nodo(s, q, cat) for s in u["segni"]]
        
        t = (q["tempo"] or "").replace("congiuntivo ", "")
        if ASPETTO_COMPIUTO and t == "passato":
            voce, _, _ = diz.scegli(ASPETTO_COMPIUTO, "ADV")
            k = max([j for j, n in enumerate(nodi) if n["categoria"] in ("verbo", "modale")], default=None)
            if voce and k is not None:
                nodi.insert(k + 1, {"tipo": "STANDARD", "glossa": voce["glossa"], "codice": voce["codice"],
                                    "parola": "(azione compiuta)", "categoria": "aspetto", "proposizione": q["id"],
                                    "espressione": None, "testa": None, "velocita": 1.0, "aggiunto": True})
        blocchi.append({"id": q["id"], "testo": q["testo"], "ruolo": q["ruolo"], "dipende_da": q["dipende_da"],
                        "connettivo": q["connettivo"], "tempo": q["tempo"], "nodi": nodi,
                        "_unita_temporali": gruppi["tempo"],
                        "mancanti": q["mancanti"], "scartati": q["scartati"]})

    for b in list(blocchi):
        con = (b["connettivo"] or "").split()
        if b["ruolo"].startswith("subordinata") and con and con[0] in lessico["subordinate_prima"] and b["dipende_da"]:
            padre = next((x for x in blocchi if x["id"] == b["dipende_da"]), None)
            visti = set()
            while padre and padre["ruolo"].startswith("subordinata") and padre["dipende_da"] \
                    and padre["id"] not in visti and \
                    not ((padre["connettivo"] or "").split()[:1] and
                         (padre["connettivo"] or "").split()[0] in lessico["subordinate_prima"]):
                visti.add(padre["id"])
                nonno = next((x for x in blocchi if x["id"] == padre["dipende_da"]), None)
                if nonno is None:
                    break
                padre = nonno
            if padre and blocchi.index(b) > blocchi.index(padre):
                blocchi.remove(b)
                blocchi.insert(blocchi.index(padre), b)
            if not domanda:
                for n in b["nodi"]:
                    n["espressione"] = ESPR_TOPIC

    _applica_riferimenti_temporali(blocchi, diz, lessico, lingua)

    if domanda:
        tipo_frase = "INTERROGATIVA_APERTA" if tipo_frase == "INTERROGATIVA_APERTA" else "INTERROGATIVA"
        espr = ESPR_DOMANDA_APERTA if tipo_frase == "INTERROGATIVA_APERTA" else ESPR_DOMANDA_SI_NO
        for b in blocchi:
            for n in b["nodi"]:
                n["espressione"] = espr

    playlist = [n for b in blocchi for n in b["nodi"]]
    mancanti = [m for b in blocchi for m in b["mancanti"]]
    if mancanti and SALVA_SEGNALAZIONI:
        _segnala(diz, mancanti, frase)
    return {"testo": frase, "tipo_frase": tipo_frase, "negativa": negativa,
            "glosse": " | ".join(tokenizer.glosse(b["nodi"]) for b in blocchi if b["nodi"]),
            "proposizioni": blocchi, "playlist": playlist, "mancanti": mancanti}


def SUBORDINANTI_PRIMA():
    return SUBORDINATE_PRIMA


def _segnala(diz, parole, frase):
    """R2: registra le parole mancanti nella tabella segnalazioni (creata se non esiste)."""
    import vrma_online
    if vrma_online.attivo():   # online non c'e' MySQL: le parole mancanti non si salvano
        return
    try:
        import pymysql
        con = pymysql.connect(**diz.db, charset="utf8mb4")
        with con.cursor() as cur:
            cur.execute("""CREATE TABLE IF NOT EXISTS segnalazioni (
                id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                parola VARCHAR(150) NOT NULL,
                ultima_frase VARCHAR(500),
                volte INT UNSIGNED NOT NULL DEFAULT 1,
                risolta TINYINT(1) NOT NULL DEFAULT 0,
                prima_volta TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                ultima_volta TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                UNIQUE KEY uk_segnalazioni (parola)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            for p in set(parole):
                cur.execute("""INSERT INTO segnalazioni (parola, ultima_frase) VALUES (%s, %s)
                               ON DUPLICATE KEY UPDATE volte = volte + 1, ultima_frase = VALUES(ultima_frase)""",
                            (p.lower(), frase[:500]))
        con.commit(); con.close()
    except Exception as e:
        print("Segnalazioni non salvate:", e)


def stampa(r):
    print(f"\nFRASE: {r['testo']}")
    print(f"  tipo: {r['tipo_frase']}{' + NEGATIVA' if r['negativa'] else ''}")
    print(f"  LIS : {r['glosse']}")
    espr = sorted({n['espressione'] for n in r['playlist'] if n['espressione']})
    if espr:
        print(f"  viso: {', '.join(espr)}" + ("    testa: no (durante NON)" if r["negativa"] else ""))
    elif r["negativa"]:
        print("  testa: no (durante NON)")
    if r["mancanti"]:
        print(f"  mancanti (segnalati): {', '.join(r['mancanti'])}")


if __name__ == "__main__":
    diz = Dizionario()
    frasi = [" ".join(sys.argv[1:])] if len(sys.argv) > 1 else [
        "Marco mangia la mela.",
        "Il libro di Marco.",
        "Marco non mangia la mela.",
        "Marco mangia la mela?",
        "Cosa mangia Marco?",
        "Marco non mangia la mela?",
        "La mia casa è bella.",
        "La casa di mia madre è a due livelli.",
        "Ieri Marco ha mangiato tre mele.",
        "Marco ha mangiato la mela.",
        "Non posso venire perché devo lavorare.",
        "Non esco se piove.",
        "Domani Giulia va in montagna con il suo gatto.",
        "Dove vai domani?",
    ]
    for f in frasi:
        stampa(struttura(f, diz))