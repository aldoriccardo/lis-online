"""
tiger_ud.py  -  Converte l'analisi sintattica tedesca di spaCy (etichette TIGER) nello stile
Universal Dependencies usato dal chunker per le altre lingue.

Il modello tedesco di spaCy (de_core_news_md) usa uno schema diverso:
  - l'ausiliare/modale e' la TESTA e il verbo principale dipende da lui ("oc")
        Ich habe Äpfel gegessen        habe <- gegessen (oc)
    in UD e' il contrario: gegessen e' la testa, habe e' "aux"
  - la preposizione e' la testa del nome ("mit" <- "Bruder" nk); in UD il nome e' la testa
  - "sein" + predicato ("pd"): in UD il predicato e' la testa e "sein" e' "cop"
  - coordinazione: A <- und (cd) <- B (cj); in UD B dipende da A (conj) e "und" da B (cc)
  - particelle separabili: "Ich rufe dich an" -> lemma del verbo "anrufen"
Qui si ricostruisce un Doc nuovo con teste ed etichette UD. Se qualcosa va storto si tiene l'originale.
"""
from spacy.tokens import Doc

ETICHETTE = {"sb": "nsubj", "sbp": "obl:agent", "oa": "obj", "oa2": "obj", "og": "obj", "da": "iobj",
             "ng": "advmod", "cp": "mark", "rc": "acl:relcl", "re": "ccomp", "ag": "nmod", "pg": "nmod",
             "app": "appos", "svp": "compound:prt", "ph": "expl", "ep": "expl", "ju": "cc", "dm": "discourse",
             "par": "parataxis", "cc": "advcl", "ams": "obl", "avc": "obl", "cvc": "obl", "uc": "flat",
             "pnc": "flat", "adc": "amod", "dh": "flat", "cm": "case", "ac": "case", "op": "obl", "mnr": "obl",
             "punct": "punct", "ROOT": "ROOT", "pm": "mark", "vo": "vocative", "rs": "parataxis", "nmc": "flat", "dep": "dep"}
AUSILIARI = {"haben", "sein", "werden", "können", "müssen", "wollen", "sollen", "dürfen", "mögen", "möchten"}
NOMINALI = {"NOUN", "PROPN", "PRON", "NUM", "X"}


def converti(doc):
    try:
        nuovo = _converti(doc)
        return nuovo if nuovo is not None else doc
    except Exception:
        return doc


def _converti(doc):
    n = len(doc)
    head = [t.head.i for t in doc]
    dep = [t.dep_ for t in doc]
    lemma = [t.lemma_ for t in doc]
    pos = [t.pos_ for t in doc]
    morph = [str(t.morph) for t in doc]

    def figli(i):
        return [j for j in range(n) if head[j] == i and j != i]

    def prendi_posto(nuovo, vecchio):
        """'nuovo' prende testa ed etichetta di 'vecchio', che diventa suo figlio"""
        if head[vecchio] == vecchio:
            head[nuovo] = nuovo
        else:
            head[nuovo] = head[vecchio]
        dep[nuovo] = dep[vecchio]
        head[vecchio] = nuovo

    # 1) catene ausiliare/modale + verbo ("oc"): il verbo diventa la testa (dall'alto verso il basso)
    cambiato = True
    while cambiato:
        cambiato = False
        for v in range(n):
            h = head[v]
            if dep[v] == "oc" and h != v and pos[v] in ("VERB", "AUX") and \
                    (pos[h] == "AUX" or lemma[h] in AUSILIARI):
                altri = [c for c in figli(h) if c != v]
                prendi_posto(v, h)
                passivo = lemma[h] == "werden" and "VerbForm=Part" in morph[v]
                dep[h] = "aux:pass" if passivo else "aux"
                for c in altri:
                    head[c] = v
                cambiato = True
                break
    # 2) copula: sein + predicato ("pd")
    for s in range(n):
        if lemma[s] == "sein" and dep[s] != "aux":
            pd = [c for c in figli(s) if dep[c] == "pd"]
            if pd:
                p = pd[0]
                altri = [c for c in figli(s) if c != p]
                prendi_posto(p, s)
                dep[s] = "cop"
                for c in altri:
                    head[c] = p
    # 3) preposizioni: il nome diventa la testa, la preposizione "case"
    for a in range(n):
        if pos[a] == "ADP" and dep[a] not in ("case", "compound:prt", "svp"):
            nk = [c for c in figli(a) if dep[c] == "nk"]
            nomi = [c for c in nk if pos[c] in NOMINALI] or [c for c in nk if pos[c] not in ("DET",)]
            if not nomi:
                continue
            nn = nomi[-1]
            vecchia = dep[a]
            prendi_posto(nn, a)
            testa = head[nn]
            dep[nn] = "obl" if testa != nn and pos[testa] in ("VERB", "AUX", "ADJ") else \
                ("ROOT" if testa == nn else "nmod")
            if vecchia == "ROOT":
                dep[nn] = "ROOT"
            dep[a] = "case"
            for c in nk:
                if c != nn:
                    head[c] = nn
    fatti = set()      # etichette gia' in stile UD (da non convertire di nuovo)
    # 4) coordinazione: A <- und(cd) <- B(cj)   =>   B conj A, und cc B
    for c in range(n):
        if dep[c] == "cd":
            cj = [x for x in figli(c) if dep[x] == "cj"]
            if cj:
                b = cj[0]
                head[b], dep[b] = head[c], "conj"
                head[c], dep[c] = b, "cc"
                fatti.add(c)
                for x in cj[1:]:
                    head[x], dep[x] = head[b], "conj"
            else:
                dep[c] = "cc"
                fatti.add(c)
    for x in range(n):
        if dep[x] == "cj":
            dep[x] = "conj"
    # 5) particella separabile: "rufe ... an" -> lemma "anrufen"
    for p in range(n):
        if dep[p] == "svp":
            v = head[p]
            if pos[v] in ("VERB", "AUX") and not lemma[v].startswith(doc[p].lower_):
                lemma[v] = doc[p].lower_ + lemma[v]
            dep[p] = "compound:prt"
    # 6) etichette rimaste
    for i in range(n):
        d = dep[i]
        if i in fatti:
            pass
        elif d in ("nk",):
            dep[i] = {"DET": "det", "ADJ": "amod", "NUM": "nummod"}.get(pos[i], "nmod")
            if pos[i] == "DET" and "Poss=Yes" in morph[i]:
                dep[i] = "det:poss"
        elif d == "mo":
            dep[i] = "obl" if pos[i] in NOMINALI else ("advcl" if pos[i] in ("VERB", "AUX") else "advmod")
        elif d == "oc":
            dep[i] = "xcomp" if pos[i] in ("VERB", "AUX") else "ccomp"
        elif d == "pd":
            dep[i] = "xcomp"
        elif d in ETICHETTE:
            dep[i] = ETICHETTE[d]
        if head[i] == i:
            dep[i] = "ROOT"
    # i lemmi tedeschi di spaCy per la punteggiatura sono "--": si usa il testo
    lemma = [doc[i].text if lemma[i] == "--" else lemma[i] for i in range(n)]
    # controllo: ogni parola deve arrivare a una radice senza cicli
    for i in range(n):
        cur, passi = i, 0
        while head[cur] != cur:
            cur = head[cur]
            passi += 1
            if passi > n:
                return None
    ents = []
    for t in doc:
        ents.append(f"{t.ent_iob_}-{t.ent_type_}" if t.ent_iob_ in ("B", "I") else "O")
    return Doc(doc.vocab, words=[t.text for t in doc], spaces=[bool(t.whitespace_) for t in doc],
               heads=head, deps=dep, pos=pos, lemmas=lemma, morphs=morph, tags=[t.tag_ for t in doc], ents=ents)


if __name__ == "__main__":
    import spacy
    nlp = spacy.load("de_core_news_md")
    for s in ["Morgen will ich mit meinem Bruder in die Berge fahren.", "Ich habe gestern keinen Apfel gegessen.",
              "Der Brief wurde geschrieben.", "Mein Vater ist Arzt.", "Ich rufe dich morgen an.",
              "Anna und Marco essen Brot und Käse.", "Ich gehe nicht nach Hause, weil es regnet."]:
        d = converti(nlp(s))
        print(s)
        print("   ", [(t.text, t.lemma_, t.dep_, t.head.text) for t in d])
