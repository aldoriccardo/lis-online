"""
revisione  -  modulo interno "Revisione mani": controlla a mano la CONFIGURAZIONE della mano che
crea_configurazioni.py ha proposto per ogni segno (tabelle `configurazioni` e `segni_mani`).

Per ogni mano mostra il video del segno (fermo sui fotogrammi della tenuta), la configurazione
proposta (con il video della lettera/cifra che la rappresenta) e la seconda scelta; tu rispondi
  Giusta  /  la seconda  /  un'altra dal catalogo  /  mano non usata  /  salta.
Le risposte vanno nel database (fonte = 'verificata' o 'corretta'): crea_configurazioni.py non le
tocca piu'. La pagina /revisione/stato dice quanto lo script indovina, per fascia di sicurezza.

E' un modulo INTERNO: compare nella barra in alto ma non nella pagina iniziale per i clienti.
Impostazioni in config.py (facoltative):
  REVISIONE = False                         per spegnerlo
  REVISIONE_VIDEO = {"lis": r"H:\\...\\vocabolario_originario", "lsf": r"..."}   cartelle dei .mp4
"""
import os

from flask import Blueprint, abort, jsonify, render_template, request, send_from_directory

bp = Blueprint("revisione", __name__, url_prefix="/revisione", static_folder="static",
               static_url_path="/static", template_folder="templates")

CFG = {"video": {"lis": r"H:\NuovaLIS\Vocabolari_it\vocabolario_originario"}}


def _db(lingua):
    import pymysql
    import config
    import profili
    db = dict(config.MYSQL)
    db["database"] = profili.segni(lingua).get("database", lingua)
    return pymysql.connect(**db, charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
                           autocommit=True)


def _lingua():
    lingua = (request.values.get("lingua") or "lis").lower()
    if lingua not in CFG["video"]:
        abort(400, f"lingua senza cartella video: {lingua} (REVISIONE_VIDEO in config.py)")
    return lingua


@bp.route("/")
def pagina():
    return render_template("revisione/index.html", modulo_attivo="revisione",
                           lingue=sorted(CFG["video"]))


@bp.get("/video/<lingua>/<path:nome>")
def video(lingua, nome):
    cart = CFG["video"].get(lingua)
    if not cart or not os.path.isfile(os.path.join(cart, nome)):
        abort(404)
    return send_from_directory(cart, nome, conditional=True)


@bp.get("/api/catalogo")
def catalogo():
    lingua = _lingua()
    con = _db(lingua)
    with con.cursor() as c:
        c.execute("""SELECT c.id, c.codice, c.nome, c.fonte, c.segno_esempio, c.approvata,
                            g.file_mp4 AS video,
                            (SELECT COUNT(*) FROM segni_mani m WHERE m.configurazione_id = c.id) AS usi
                     FROM configurazioni c LEFT JOIN segni g ON g.codice = c.segno_esempio
                     ORDER BY c.fonte = 'scoperta', LENGTH(c.codice), c.codice""")
        righe = c.fetchall()
    con.close()
    return jsonify(righe)


@bp.get("/api/prossimo")
def prossimo():
    """Il prossimo segno da rivedere, con tutte le sue mani ancora 'auto'.
    ordine=casuale: campione per misurare quanto indovina lo script (consigliato all'inizio);
    ordine=dubbi: prima le mani meno sicure."""
    lingua = _lingua()
    ordine = request.args.get("ordine", "casuale")
    salta = [int(x) for x in request.args.get("salta", "").split(",") if x.isdigit()]
    filtro = " AND m.segno_id NOT IN (%s)" % ",".join(map(str, salta)) if salta else ""
    con = _db(lingua)
    with con.cursor() as c:
        c.execute(f"""SELECT m.segno_id FROM segni_mani m JOIN segni g ON g.id = m.segno_id
                      WHERE m.fonte = 'auto' AND m.attiva = 1 AND g.classe NOT IN ('lettera', 'numero') {filtro}
                      GROUP BY m.segno_id
                      ORDER BY {'RAND()' if ordine == 'casuale' else 'MIN(m.sicurezza)'} LIMIT 1""")
        r = c.fetchone()
        if not r:
            con.close()
            return jsonify({"fine": True})
        sid = r["segno_id"]
        c.execute("SELECT id, codice, glossa, file_mp4, fps FROM segni WHERE id = %s", (sid,))
        segno = c.fetchone()
        c.execute("""SELECT m.id, m.mano, m.fase, m.dominante, m.attiva, m.sicurezza, m.fotogrammi, m.fonte,
                            c1.codice AS proposta, c1.nome AS nome_proposta,
                            c2.codice AS seconda, c2.nome AS nome_seconda
                     FROM segni_mani m
                     LEFT JOIN configurazioni c1 ON c1.id = m.configurazione_id
                     LEFT JOIN configurazioni c2 ON c2.id = m.seconda_scelta
                     WHERE m.segno_id = %s AND m.attiva = 1
                     ORDER BY m.dominante DESC, m.mano, FIELD(m.fase, 'tenuta', 'inizio', 'fine')""", (sid,))
        mani = c.fetchall()
        c.execute("""SELECT SUM(fonte <> 'auto') AS fatte, COUNT(*) AS tutte FROM segni_mani WHERE attiva = 1""")
        conta = c.fetchone()
    con.close()
    for m in mani:
        m["sicurezza"] = float(m["sicurezza"]) if m["sicurezza"] is not None else None
    segno["fps"] = float(segno["fps"]) if segno.get("fps") else 25.0
    return jsonify({"segno": segno, "mani": mani,
                    "fatte": int(conta["fatte"] or 0), "tutte": int(conta["tutte"] or 0)})


@bp.post("/api/risposta")
def risposta():
    """{lingua, id, esito: 'giusta' | 'altra' | 'non_usata', configurazione: codice (per 'altra')}"""
    d = request.get_json(silent=True) or {}
    lingua = (d.get("lingua") or "lis").lower()
    if lingua not in CFG["video"]:
        abort(400)
    con = _db(lingua)
    with con.cursor() as c:
        c.execute("""SELECT m.id, m.fonte, c1.codice AS proposta, m.sicurezza FROM segni_mani m
                     LEFT JOIN configurazioni c1 ON c1.id = m.configurazione_id WHERE m.id = %s""", (d.get("id"),))
        m = c.fetchone()
        if not m:
            con.close()
            abort(404)
        # la proposta originale dello script resta nelle note: serve a misurare quanto indovina
        nota = f"proposta: {m['proposta']} ({float(m['sicurezza'] or 0):.2f})" if m["fonte"] == "auto" else None
        esito = d.get("esito")
        if esito == "altra" and d.get("configurazione") == m["proposta"]:
            esito = "giusta"
        if esito == "giusta":
            c.execute("UPDATE segni_mani SET fonte = 'verificata', note = COALESCE(%s, note) WHERE id = %s",
                      (nota, m["id"]))
        elif esito == "altra":
            c.execute("SELECT id FROM configurazioni WHERE codice = %s", (d.get("configurazione"),))
            conf = c.fetchone()
            if not conf:
                con.close()
                abort(400, "configurazione sconosciuta")
            c.execute("""UPDATE segni_mani SET configurazione_id = %s, fonte = 'corretta',
                         note = COALESCE(%s, note) WHERE id = %s""", (conf["id"], nota, m["id"]))
        elif esito == "non_usata":
            c.execute("""UPDATE segni_mani SET attiva = 0, fonte = 'corretta', note = COALESCE(%s, note)
                         WHERE id = %s""", (nota, m["id"]))
        else:
            con.close()
            abort(400)
    con.close()
    return jsonify({"ok": True})


@bp.get("/api/stato")
def stato():
    """Quanto indovina lo script: risposte per fascia di sicurezza."""
    lingua = _lingua()
    con = _db(lingua)
    with con.cursor() as c:
        c.execute("""SELECT FLOOR(CAST(SUBSTRING_INDEX(SUBSTRING_INDEX(note, '(', -1), ')', 1) AS DECIMAL(4,2)) * 5) / 5
                            AS fascia,
                            SUM(fonte = 'verificata') AS giuste, SUM(fonte = 'corretta') AS sbagliate
                     FROM segni_mani WHERE fonte <> 'auto' AND note LIKE 'proposta:%%'
                     GROUP BY fascia ORDER BY fascia""")
        fasce = c.fetchall()
        c.execute("""SELECT SUBSTRING_INDEX(SUBSTRING_INDEX(m.note, ' (', 1), ': ', -1) AS proposta,
                            c.codice AS giusta, COUNT(*) AS volte
                     FROM segni_mani m LEFT JOIN configurazioni c ON c.id = m.configurazione_id
                     WHERE m.fonte = 'corretta' AND m.attiva = 1 AND m.note LIKE 'proposta:%%'
                     GROUP BY proposta, giusta ORDER BY volte DESC LIMIT 30""")
        scambi = c.fetchall()
    con.close()
    for f in fasce:
        f["fascia"] = float(f["fascia"]) if f["fascia"] is not None else None
        f["giuste"], f["sbagliate"] = int(f["giuste"] or 0), int(f["sbagliate"] or 0)
    return jsonify({"fasce": fasce, "scambi": scambi})


def installa(app, comune=None, video=None):
    if video:
        CFG["video"].update({k.lower(): v for k, v in video.items()})
    app.register_blueprint(bp)
    if comune:
        comune.registra_modulo("revisione", "Revisione mani", "/revisione/", "var(--c-pietra)",
                               "Controlla la forma della mano proposta per ogni segno.",
                               azione="Apri la revisione", interno=True)
