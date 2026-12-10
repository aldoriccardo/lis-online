"""
dizionario.py  -  Legge il dizionario LIS dal database (vista v_dizionario) e sceglie il segno
giusto per ogni parola, anche quando la parola e' ambigua.

Come sceglie (in ordine):
  1. espressioni di piu' parole (gia' unite dal chunker)       "a due livelli"
  2. lemma + categoria grammaticale                            sei/NUM -> SEI(6);  sei/AUX -> nessun segno
  3. se restano piu' sensi: INDIZI nel resto della frase       "rosa ... giardino" -> ROSA(fiore)
  4. a parita': PRIORITA' del senso (il piu' comune)

Uso da terminale:
    python dizionario.py "Ho regalato una rosa a mia madre."
"""
import sys

try:
    import pymysql
except ImportError:      # online non serve
    pymysql = None

import chunker
from multiparola import Multiparola, norma

try:
    import config
    DB = dict(config.MYSQL)
except (ImportError, AttributeError):
    DB = {"host": "localhost", "port": 3306, "user": "root", "password": "", "database": "lis"}

# categorie "vicine": se il modello sbaglia la categoria, si prova con queste
VICINE = {"NOUN": ["PROPN", "ADJ"], "PROPN": ["NOUN"], "ADJ": ["NOUN", "VERB"], "VERB": ["AUX", "NOUN"],
          "AUX": ["VERB", "NOUN"], "ADV": ["ADJ", "ADP"], "NUM": ["DET", "PRON"], "DET": ["NUM", "PRON", "ADJ", "NOUN"],
          "PRON": ["DET", "ADJ", "NOUN"]}


class Dizionario:
    def __init__(self, db=None, lingua_segni="lis"):
        """lingua_segni: codice della lingua dei segni (lis, lsf, ...).
        UN DATABASE PER LINGUA: il nome del database e' in profili/lingue_segni.json ("database")."""
        import profili
        self.lingua_segni = lingua_segni
        prof = profili.verifica_codifica(lingua_segni)
        self.lingua = prof["lingua_scritta"]
        # nomi dei segni trascritti in lettere latine (JSL): niente chunker, vedi traslitterazione.py
        # (anche HKSL/TSL con i nomi in caratteri cinesi: vedi caratteri_cinesi.py,
        #  e KSL con i nomi in hangul: vedi coreano.py)
        tr = prof.get("traslitterazione", {})
        self.traslitterata = tr.get("sistema") in ("unidecode", "caratteri", "hangul") or bool(tr.get("ricerca"))
        self.db = dict(db or DB)
        if db is None:   # senza db esplicito: il database e' quello della lingua dei segni
            self.db["database"] = prof.get("database", lingua_segni)
        self.voci = {}  # chiave -> lista di sensi
        self.carica()

    def carica(self):
        import vrma_online
        if vrma_online.attivo():      # online: niente MySQL, il dizionario e' in dati_online/<database>.json.gz
            dati = vrma_online.leggi_dizionario(self.db["database"])
            self._prepara(dati["righe"], dati.get("equivalenze", []))
            return
        con = pymysql.connect(**self.db, charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor)
        with con.cursor() as cur:
            # stessa query della vista v_dizionario, scritta qui per funzionare anche se
            # l'hosting non permette di creare viste
            base = """
                SELECT l.id AS lemma_id, l.lemma, l.chiave, l.pos, l.n_parole,
                       s.id AS senso_id, s.significato, s.indizi, s.priorita,
                       g.id AS segno_id, g.codice, g.glossa, g.classe, g.file_vrma, g.qualita
                FROM lemmi l JOIN sensi s ON s.lemma_id = l.id JOIN segni g ON g.id = s.segno_id"""
            cur.execute(base)
            righe = cur.fetchall()
            try:    # equivalenze: 'domani l'altro' -> 'dopodomani' (tabella aggiunta dopo: puo' mancare)
                cur.execute("SELECT espressione, sostituto FROM equivalenze")
                equivalenze = cur.fetchall()
            except pymysql.err.ProgrammingError:
                equivalenze = []
        con.close()
        self._prepara(righe, equivalenze)

    def _prepara(self, righe, equivalenze):
        self.voci = {}
        self.lettere = {}   # "a" -> riga del segno della lettera A (per la dattilologia)
        multi = []
        for r in righe:
            if r["classe"] == "lettera":
                # se per la stessa lettera ci sono piu' segni (A, "a (stato in luogo)"), si tiene
                # quello che si chiama proprio come la lettera: e' la lettera dell'alfabeto
                prima = self.lettere.get(r["chiave"])
                if prima is None or (r["codice"].lower() == r["chiave"] and prima["codice"].lower() != r["chiave"]):
                    self.lettere[r["chiave"]] = r
                continue
            r["indizi"] = {norma(x) for x in (r["indizi"] or "").split(",") if x.strip()}
            self.voci.setdefault(r["chiave"], []).append(r)
            if r["n_parole"] > 1:
                multi.append((r["lemma"], r["codice"], r["significato"]))
        self._completa_alfabeto()
        # equivalenze: di piu' parole -> come multiparola (il chunker le unisce e mette il sostituto
        # come lemma); di una parola sola -> usate da scegli() se la parola non ha un suo segno
        self.equivalenze = {}
        for e in equivalenze:
            if len(norma(e["espressione"]).split()) > 1:
                multi.append((e["espressione"], None, "", e["sostituto"]))
            else:
                self.equivalenze[norma(e["espressione"])] = e["sostituto"]
        # le multiparola del database vanno al chunker, che le unisce prima di dividere la frase
        if not self.traslitterata:
            import vrma_online
            copia = vrma_online.file_multiparola(self.db["database"]) if vrma_online.attivo() else None
            chunker.imposta_multiparola(multi, self.lingua, copia)
        print(f"Dizionario {self.lingua_segni.upper()} (database '{self.db['database']}'): {len(self.voci)} lemmi, {len(righe)} sensi, {len(multi)} multiparola, {len(equivalenze)} equivalenze")

    def _completa_alfabeto(self):
        """Lettere che mancano nel dizionario ma hanno l'animazione (es. R, S, T, U, V, Z nella LIS):
        si aggiungono, cosi' i nomi (Ottavio, Ushuaia) si possono fare con la dattilologia."""
        if not self.lettere:          # lingua senza alfabeto manuale nel dizionario: non si tocca
            return
        for c in "abcdefghijklmnopqrstuvwxyz":
            if c not in self.lettere and self._animazione_esiste(c):
                self.lettere[c] = {"lemma_id": None, "lemma": c, "chiave": c, "pos": "X", "n_parole": 1,
                                   "senso_id": None, "significato": "", "indizi": set(), "priorita": 0,
                                   "segno_id": None, "codice": c, "glossa": c.upper(), "classe": "lettera",
                                   "file_vrma": c + ".vrma", "qualita": "da_verificare"}

    def _animazione_esiste(self, nome):
        import os
        import vrma_online
        if vrma_online.attivo():
            return nome in vrma_online.elenco(self.lingua_segni)
        base = getattr(config, "VRMA_DIR", "") if "config" in globals() else ""
        if not base:
            return False
        cartelle = [os.path.join(base, self.lingua_segni)]
        if self.lingua_segni == "lis":
            cartelle.append(base)
        return any(os.path.exists(os.path.join(c, nome + ".vrma")) for c in cartelle)

    def scegli(self, lemma, pos, contesto=(), _equivalenze=True):
        """Restituisce (senso_scelto, motivo, alternative) oppure (None, motivo, [])."""
        cand = self.voci.get(norma(lemma), [])
        if not cand and _equivalenze and norma(lemma) in getattr(self, "equivalenze", {}) \
                and "+" not in self.equivalenze[norma(lemma)]:
            sost = self.equivalenze[norma(lemma)]
            # un solo passaggio: con le equivalenze nelle due direzioni (a = b, b = a) non si gira
            # in tondo quando mancano tutte e due le parole
            v, mot, alt = self.scegli(sost, pos, contesto, False) if norma(sost) != norma(lemma) else (None, "", [])
            if v is not None:
                return v, f"equivalenza: {lemma} = {sost}", alt
        if not cand:
            return None, "non nel dizionario", []
        stessi = [c for c in cand if c["pos"] == pos]
        if not stessi:
            for p in VICINE.get(pos, []):
                stessi = [c for c in cand if c["pos"] == p]
                if stessi:
                    break
        if not stessi:
            if len({c["codice"] for c in cand}) == 1:
                # la categoria nel dizionario e' diversa (spesso stimata male), ma il segno e' uno solo
                return cand[0], f"categoria nel dizionario {cand[0]['pos']}, qui {pos}: segno unico", []
            return None, f"nel dizionario solo come {sorted({c['pos'] for c in cand})}, qui è {pos}", []
        segni_diversi = {c["codice"] for c in stessi}
        if len(segni_diversi) == 1:
            return stessi[0], "unico senso", []
        ctx = {norma(x) for x in contesto}
        punteggi = [(len(c["indizi"] & ctx), c["priorita"], c) for c in stessi]
        punteggi.sort(key=lambda x: (x[0], x[1]), reverse=True)
        migliore = punteggi[0]
        if migliore[0] > 0:
            motivo = "indizi nella frase: " + ", ".join(sorted(migliore[2]["indizi"] & ctx))
        else:
            motivo = "nessun indizio: scelto il senso più comune (priorità)"
        return migliore[2], motivo, [p[2] for p in punteggi[1:]]


def analizza(frase, diz):
    """Chunker + scelta del segno per ogni parola."""
    r = chunker.dividi(frase)
    lemmi_frase = [p["lemma"] for q in r["proposizioni"] for p in q["parole"]]
    for q in r["proposizioni"]:
        for p in q["parole"]:
            contesto = [l for l in lemmi_frase if l != p["lemma"]]
            senso, motivo, alt = diz.scegli(p["lemma"], p["pos"], contesto)
            p["segno"] = senso["codice"] if senso else None
            p["glossa"] = senso["glossa"] if senso else None
            p["motivo"] = motivo
            p["alternative"] = [a["glossa"] for a in alt]
    return r


if __name__ == "__main__":
    diz = Dizionario()
    frasi = [" ".join(sys.argv[1:])] if len(sys.argv) > 1 else [
        "Ho regalato una rosa a mia madre.", "Nel giardino c'è una rosa.", "Mi piace il vestito rosa.",
        "Tu sei bravo e hai sei anni.", "Vado a pesca al lago.", "Mangio una pesca matura.",
        "Domani parcheggio la macchina in garage.", "La macchina del caffè non funziona.",
        "La casa a due livelli ha un carico d'inquinamento alto.", "Marco fa finta di dormire."]
    for f in frasi:
        r = analizza(f, diz)
        print(f"\n{f}")
        for q in r["proposizioni"]:
            for p in q["parole"]:
                if p["segno"] or "solo come" in p["motivo"]:
                    alt = f"   (altre: {', '.join(p['alternative'])})" if p["alternative"] else ""
                    print(f"   {p['testo']:<24} {p['pos']:<5} → {str(p['glossa']):<24} {p['motivo']}{alt}")
