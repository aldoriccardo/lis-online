/*
 * lis_core.js - motore di riconoscimento LIS (browser e Node.js)
 *
 * 1. frameFeatures(): da landmark grezzi a caratteristiche normalizzate
 *      - posizione dei polsi rispetto al centro delle spalle, in "larghezze spalle"
 *      - forma della mano: 20 punti rispetto al polso, scalati sulla dimensione della mano
 *    Ogni frame e' calcolato in due orientamenti (normale e specchiato) per gestire i mancini:
 *    la "mano dominante" D e' sempre portata a destra.
 * 2. Spotter: DTW in streaming con inizio libero (variante di SPRING) contro tutti i modelli.
 *    Per ogni frame dice quanto bene ogni segno "finisce" in quell'istante.
 * 3. Decoder: sceglie i segni migliori senza sovrapposizioni ed emette le glosse.
 *
 * Formato di un frame (stesso per dizionario e webcam), coordinate con x * (larghezza/altezza):
 *   { p: [sx_x, sx_y, dx_x, dx_y, polsoSx_x, polsoSx_y, polsoDx_x, polsoDx_y],
 *     l: [x0,y0, ..., x20,y20] | null,   // mano SINISTRA del segnante
 *     r: [...] | null }                   // mano DESTRA del segnante
 */
(function (root) {
  "use strict";

  const LIS = {};
  LIS.FPS = 15;            // frequenza a cui lavorano modelli e flusso
  LIS.NPTS = 20;           // punti mano usati (1..20, il polso e' l'origine)
  LIS.HOLD = 10;           // frame di attesa (a 15 fps) prima di scrivere un segno: lascia finire i segni lunghi
  LIS.LEN_PEN = 1.0;
  LIS.RAGGIO = 0.8;        // dizionario v2: quanta parte del raggio della forma tipo si sottrae       // penalita' modelli corti: si aggiunge LEN_PEN / n.frame al punteggio

  // Pesi della distanza tra due frame
  LIS.W = {
    locD: 1.0,     // posizione mano dominante
    locN: 0.5,     // posizione mano non dominante
    shapeD: 0.8,   // forma mano dominante
    shapeN: 0.25,  // forma mano non dominante
    missD: 0.30,   // penalita' se la forma dominante manca da una sola parte
    missN: 0.15,
  };

  // ---------------------------------------------------------------- features
  function handShape(h, sx) {
    if (!h) return null;
    const bx = h[0], by = h[1];
    const s = Math.hypot(h[18] - bx, h[19] - by); // polso -> nocca medio (punto 9)
    if (!(s > 1e-6)) return null;
    const out = new Float32Array(LIS.NPTS * 2);
    for (let k = 1; k <= LIS.NPTS; k++) {
      out[(k - 1) * 2] = ((h[k * 2] - bx) / s) * sx;
      out[(k - 1) * 2 + 1] = (h[k * 2 + 1] - by) / s;
    }
    return out;
  }

  /** Restituisce [normale, specchiato] oppure null se manca la posa. */
  LIS.frameFeatures = function (fr) {
    const p = fr && fr.p;
    if (!p) return null;
    const cx = (p[0] + p[2]) / 2, cy = (p[1] + p[3]) / 2;
    const sw = Math.hypot(p[0] - p[2], p[1] - p[3]);
    if (!(sw > 1e-6)) return null;
    // polsi: dalla mano se rilevata (piu' precisa), altrimenti dalla posa
    const lwx = fr.l ? fr.l[0] : p[4], lwy = fr.l ? fr.l[1] : p[5];
    const rwx = fr.r ? fr.r[0] : p[6], rwy = fr.r ? fr.r[1] : p[7];
    const L = [(lwx - cx) / sw, (lwy - cy) / sw];
    const R = [(rwx - cx) / sw, (rwy - cy) / sw];
    const normal = { d: [R[0], R[1]], n: [L[0], L[1]], ds: handShape(fr.r, 1), ns: handShape(fr.l, 1) };
    const mirror = { d: [-L[0], L[1]], n: [-R[0], R[1]], ds: handShape(fr.l, -1), ns: handShape(fr.r, -1) };
    return [normal, mirror];
  };

  function shapeDist(a, b) {
    let s = 0;
    for (let k = 0; k < LIS.NPTS; k++) {
      const dx = a[2 * k] - b[2 * k], dy = a[2 * k + 1] - b[2 * k + 1];
      s += Math.sqrt(dx * dx + dy * dy);
    }
    return s / LIS.NPTS;
  }
  LIS.shapeDist = shapeDist;

  LIS.frameDist = function (a, b) {
    const W = LIS.W;
    let d = W.locD * Math.hypot(a.d[0] - b.d[0], a.d[1] - b.d[1])
          + W.locN * Math.hypot(a.n[0] - b.n[0], a.n[1] - b.n[1]);
    if (a.ds && b.ds) d += W.shapeD * shapeDist(a.ds, b.ds);
    else if (a.ds || b.ds) d += W.missD;
    if (a.ns && b.ns) d += W.shapeN * shapeDist(a.ns, b.ns);
    else if (a.ns || b.ns) d += W.missN;
    return d;
  };

  /*
   * Dizionario versione 2 ("forme tipo"): la forma della mano di ogni fotogramma dei modelli e'
   * sostituita dal numero della forma tipo piu' vicina (codebook calcolato in Python).
   * Per ogni fotogramma della webcam si calcola UNA volta la distanza dalle K forme tipo
   * (tabelle tD, tN); poi il confronto con ogni fotogramma di ogni segno e' una lettura.
   * Un modello codificato ha ds/ns = numero della forma (-1 = mano non vista).
   */
  LIS.frameDistCodes = function (a, b) {
    const W = LIS.W;
    const dx = a.d[0] - b.d[0], dy = a.d[1] - b.d[1], nx = a.n[0] - b.n[0], ny = a.n[1] - b.n[1];
    let d = W.locD * Math.sqrt(dx * dx + dy * dy) + W.locN * Math.sqrt(nx * nx + ny * ny);
    if (a.ds && b.ds >= 0) d += W.shapeD * a.tD[b.ds];
    else if (a.ds || b.ds >= 0) d += W.missD;
    if (a.ns && b.ns >= 0) d += W.shapeN * a.tN[b.ns];
    else if (a.ns || b.ns >= 0) d += W.missN;
    return d;
  };

  /** Indice della forma tipo piu' vicina (per gli esempi registrati con la webcam). */
  LIS.nearestShape = function (forme, v) {
    if (!v) return -1;
    let best = -1, bd = Infinity;
    for (let k = 0; k < forme.length; k++) {
      const d = shapeDist(v, forme[k]);
      if (d < bd) { bd = d; best = k; }
    }
    return best;
  };

  /** Fotogramma di un dizionario v2: {p:[8], c:[forma R, forma L, forma L specchiata, forma R specchiata]}. */
  function codedFeatures(fr) {
    const p = fr.p;
    const cx = (p[0] + p[2]) / 2, cy = (p[1] + p[3]) / 2;
    const sw = Math.hypot(p[0] - p[2], p[1] - p[3]);
    if (!(sw > 1e-6)) return null;
    const L = [(p[4] - cx) / sw, (p[5] - cy) / sw], R = [(p[6] - cx) / sw, (p[7] - cy) / sw];
    const c = fr.c;
    return [{ d: [R[0], R[1]], n: [L[0], L[1]], ds: c[0], ns: c[1] },
            { d: [-L[0], L[1]], n: [-R[0], R[1]], ds: c[2], ns: c[3] }];
  }

  /** Converte un fotogramma grezzo {p,l,r} in fotogramma codificato {p,c}. */
  LIS.encodeFrame = function (fr, forme) {
    if (!fr || !fr.p) return null;
    const p = fr.p.slice();
    if (fr.l) { p[4] = fr.l[0]; p[5] = fr.l[1]; }
    if (fr.r) { p[6] = fr.r[0]; p[7] = fr.r[1]; }
    return { p, c: [LIS.nearestShape(forme, handShape(fr.r, 1)), LIS.nearestShape(forme, handShape(fr.l, 1)),
                    LIS.nearestShape(forme, handShape(fr.l, -1)), LIS.nearestShape(forme, handShape(fr.r, -1))] };
  };

  // ---------------------------------------------------------------- modelli
  function activity(seq) {
    // quanto la mano D lavora: altezza sopra la vita + movimento + presenza della forma
    let h = 0, mv = 0, pres = 0;
    for (let i = 0; i < seq.length; i++) {
      h += Math.max(0, 1.2 - seq[i].d[1]);
      if (seq[i].ds != null && seq[i].ds !== -1) pres++;
      if (i) mv += Math.hypot(seq[i].d[0] - seq[i - 1].d[0], seq[i].d[1] - seq[i - 1].d[1]);
    }
    return h / seq.length + mv + 0.5 * pres / seq.length;
  }

  function smoothLoc(seq) {
    const n = seq.length;
    const out = seq.map((f) => ({ d: f.d.slice(), n: f.n.slice(), ds: f.ds, ns: f.ns }));
    for (let i = 0; i < n; i++) {
      const a = seq[Math.max(0, i - 1)], b = seq[i], c = seq[Math.min(n - 1, i + 1)];
      for (const k of ["d", "n"]) {
        out[i][k][0] = (a[k][0] + 2 * b[k][0] + c[k][0]) / 4;
        out[i][k][1] = (a[k][1] + 2 * b[k][1] + c[k][1]) / 4;
      }
    }
    // riempie buchi brevi (<=2 frame) della forma mano con il frame valido piu' vicino
    const has = (v) => v != null && v !== -1;
    for (const k of ["ds", "ns"]) {
      for (let i = 0; i < n; i++) {
        if (has(out[i][k])) continue;
        for (let r = 1; r <= 2; r++) {
          if (i - r >= 0 && has(seq[i - r][k])) { out[i][k] = seq[i - r][k]; break; }
          if (i + r < n && has(seq[i + r][k])) { out[i][k] = seq[i + r][k]; break; }
        }
      }
    }
    return out;
  }

  /** Prepara un modello dal JSON: sceglie l'orientamento con la mano dominante a destra. */
  LIS.prepareTemplate = function (t, forme) {
    let frames = t.frames;
    // esempio grezzo (registrato con la webcam) dentro un dizionario v2: lo si codifica
    if (forme && frames.length && !frames[0].c) frames = frames.map((f) => LIS.encodeFrame(f, forme)).filter(Boolean);
    const coded = frames.length && frames[0].c;
    const both = frames.map(coded ? codedFeatures : LIS.frameFeatures).filter(Boolean);
    const normal = both.map((x) => x[0]);
    const mirror = both.map((x) => x[1]);
    const useMirror = activity(mirror) > activity(normal);
    return {
      id: t.id,
      gloss: t.gloss || t.id,
      mirrored: useMirror,
      coded: !!coded,
      seq: smoothLoc(useMirror ? mirror : normal),
    };
  };

  // ---------------------------------------------------------------- spotter
  /*
   * DTW in streaming con inizio libero. Ogni frame del modello e' associato a un
   * frame del flusso; tra due frame del modello consecutivi il flusso puo' avanzare
   * di 1, 2 o 3 frame (segnante fino a 3 volte piu' lento), oppure il modello puo'
   * saltare un frame (segnante fino a 2 volte piu' veloce). Il costo e' sempre la somma
   * di m distanze, quindi il punteggio = costo / m e' confrontabile tra segni diversi.
   */
  const INF = 1e9;

  function Track(tpl) {
    const m = tpl.seq.length;
    this.tpl = tpl;
    this.m = m;
    // 4 buffer a rotazione: istante corrente, t-1, t-2, t-3
    this.Db = [0, 1, 2, 3].map(() => new Float64Array(m + 1).fill(INF));
    this.Sb = [0, 1, 2, 3].map(() => new Int32Array(m + 1));
    this.k = 0;
    this.c = new Float64Array(m + 1);
    // penalita' per i modelli corti: un segno brevissimo (IO, 1...) somiglia a un pezzo di quasi tutto
    this.pen = LIS.LEN_PEN / m;
  }

  Track.prototype.reset = function () {
    for (const a of this.Db) a.fill(INF);
  };

  Track.prototype.step = function (x, t) {
    const m = this.m, seq = this.tpl.seq, c = this.c;
    const k = this.k;
    const D1 = this.Db[(k + 3) & 3], D2 = this.Db[(k + 2) & 3], D3 = this.Db[(k + 1) & 3];
    const S1 = this.Sb[(k + 3) & 3], S2 = this.Sb[(k + 2) & 3], S3 = this.Sb[(k + 1) & 3];
    const cur = this.Db[k], curS = this.Sb[k];
    this.k = (k + 1) & 3;
    const dist = this.tpl.coded ? LIS.frameDistCodes : LIS.frameDist;
    for (let i = 1; i <= m; i++) c[i] = dist(x, seq[i - 1]);
    cur[0] = 0;
    for (let i = 1; i <= m; i++) {
      let best, bs;
      if (i === 1) { best = 0; bs = t; }       // inizio libero
      else {
        best = D1[i - 1]; bs = S1[i - 1];
        if (D2[i - 1] < best) { best = D2[i - 1]; bs = S2[i - 1]; }
        if (D3[i - 1] < best) { best = D3[i - 1]; bs = S3[i - 1]; }
        const prev = i === 2 ? 0 : D1[i - 2];
        const sk = prev + c[i - 1];              // salto: il frame saltato costa comunque
        if (sk < best) { best = sk; bs = i === 2 ? t : S1[i - 2]; }
      }
      cur[i] = best + c[i];
      curS[i] = bs;
    }
    return { score: cur[m] / m + this.pen, start: curS[m], len: t - curS[m] + 1 };
  };

  // ---------------------------------------------------------------- decoder
  LIS.Recognizer = function (templatesJson, opts) {
    opts = opts || {};
    this.threshold = opts.threshold != null ? opts.threshold : 0.6;  // sotto questa soglia: accettato sempre
    this.maxScore = opts.maxScore != null ? opts.maxScore : 0;       // (sperimentale, 0 = spento) fino a qui: accettato solo se ...
    this.margin = opts.margin != null ? opts.margin : 0.12;          // ... distacca il 2° segno di almeno tanto
    this.hold = opts.hold != null ? opts.hold : LIS.HOLD;                  // frame di attesa prima di emettere
    this.hand = opts.hand || "auto";                                 // auto | destra | sinistra
    this.forme = templatesJson.forme ? templatesJson.forme.map((v) => Float32Array.from(v)) : null;
    this.raggi = templatesJson.raggi ? Float32Array.from(templatesJson.raggi) : null;
    const forme = this.forme;
    this.tpls = templatesJson.templates.map((t) => LIS.prepareTemplate(t, forme)).filter((t) => t.seq.length >= 3);
    this.tracksN = this.tpls.map((t) => new Track(t));
    this.tracksM = this.tpls.map((t) => new Track(t));
    this.t = 0;
    this.pending = null;
    this.blockUntil = -1;   // nessun segno puo' iniziare prima di questo istante
    this.top = [];
    this.onSign = opts.onSign || function () {};
    this.escludi = null;    // Set di id di modelli da NON usare (banco di prova: "senza questo attore")
  };

  LIS.Recognizer.prototype.reset = function () {
    this.tracksN.forEach((k) => k.reset());
    this.tracksM.forEach((k) => k.reset());
    this.pending = null;
    this.blockUntil = this.t;
  };

  LIS.Recognizer.prototype._emit = function () {
    const p = this.pending;
    this.pending = null;
    this.blockUntil = p.end + 1;
    this.onSign(p);
  };

  /** Da chiamare a ~15 fps con un frame nel formato {p,l,r}. Restituisce i migliori candidati. */
  LIS.Recognizer.prototype.push = function (frame) {
    const t = this.t++;
    const f = LIS.frameFeatures(frame);
    if (f && this.forme) {
      // distanze della mano della webcam da tutte le forme tipo (una volta per fotogramma)
      const K = this.forme.length;
      for (const x of f) {
        x.tD = new Float32Array(K); x.tN = new Float32Array(K);
        for (let k = 0; k < K; k++) {
          const r = this.raggi ? LIS.RAGGIO * this.raggi[k] : 0;
          if (x.ds) x.tD[k] = Math.max(0, shapeDist(x.ds, this.forme[k]) - r);
          if (x.ns) x.tN[k] = Math.max(0, shapeDist(x.ns, this.forme[k]) - r);
        }
      }
    }
    return this._passo(f, t);
  };

  LIS.Recognizer.prototype._passo = function (f, t) {
    if (t === undefined) t = this.t++;
    if (!f) {
      if (this.pending && t - this.pending.end >= this.hold) this._emit();
      return this.top;
    }
    const res = [];
    const escl = this.escludi;
    for (let j = 0; j < this.tpls.length; j++) {
      if (escl && escl.has(this.tpls[j].id)) continue;
      let r = null;
      if (this.hand !== "sinistra") r = this.tracksN[j].step(f[0], t);
      if (this.hand !== "destra") {
        const r2 = this.tracksM[j].step(f[1], t);
        if (!r || r2.score < r.score) r = r2;
      }
      res.push({ j: j, gloss: this.tpls[j].gloss, id: this.tpls[j].id, score: r.score, start: r.start, end: t });
    }
    res.sort((a, b) => a.score - b.score);
    // primi 5 candidati, una sola riga per glossa (gli esempi registrati hanno la stessa glossa del dizionario)
    const seen = new Set();
    this.top = [];
    for (const r of res) {
      if (seen.has(r.gloss)) continue;
      seen.add(r.gloss); this.top.push(r);
      if (this.top.length === 5) break;
    }

    // mani a riposo (entrambi i polsi sotto la vita) -> emetti subito
    const rest = f[0].d[1] > 1.15 && f[0].n[1] > 1.15;

    // miglior candidato che non si sovrappone a segni gia' emessi
    let best = null, second = null;
    for (const r of res) {
      if (r.start < this.blockUntil) continue;
      if (!best) { best = r; continue; }
      if (r.gloss !== best.gloss) { second = r; break; }
    }
    // accettato se molto somigliante, oppure se abbastanza somigliante e nettamente davanti al 2°
    const gap = second ? second.score - best.score : Infinity;
    if (best && (best.score < this.threshold ||
                 (best.score < this.maxScore && gap >= this.margin))) {
      best.second = second ? second.score : null;
      const p = this.pending;
      if (!p) this.pending = best;
      else if (best.start <= p.end) { if (best.score < p.score) this.pending = best; }
      else { this._emit(); if (best.start >= this.blockUntil) this.pending = best; }
    }
    if (this.pending && (rest || t - this.pending.end >= this.hold)) this._emit();
    return this.top;
  };

  /*
   * pushCoded: come push(), ma con un fotogramma del dizionario v2 {p, c} invece dei landmark
   * grezzi. Serve al banco di prova: un esempio del dizionario viene "fatto" davanti al
   * riconoscitore. La forma della mano e' quella della sua forma tipo (la stessa approssimazione
   * con cui il dizionario conserva tutti i segni).
   */
  LIS.Recognizer.prototype._tabellaForme = function () {
    if (this._M) return this._M;
    const F = this.forme, K = F.length, M = new Float32Array(K * K);
    for (let a = 0; a < K; a++) for (let b = a; b < K; b++) M[a * K + b] = M[b * K + a] = a === b ? 0 : shapeDist(F[a], F[b]);
    return (this._M = M);
  };

  LIS.Recognizer.prototype.pushCoded = function (fr) {
    if (!fr || !fr.p) return this.push(null);
    const f = codedFeatures(fr);
    if (!f || !this.forme) return this.push(null);
    const K = this.forme.length, M = this._tabellaForme();
    const tab = (c) => {
      const t = new Float32Array(K);
      for (let k = 0; k < K; k++) t[k] = Math.max(0, M[c * K + k] - (this.raggi ? LIS.RAGGIO * this.raggi[k] : 0));
      return t;
    };
    for (const x of f) {
      // nel flusso ds/ns = "mano vista" (vero/falso) + tabelle delle distanze, come in push()
      const cd = x.ds, cn = x.ns;
      x.ds = cd >= 0; x.ns = cn >= 0;
      if (x.ds) x.tD = tab(cd);
      if (x.ns) x.tN = tab(cn);
    }
    return this._passo(f);
  };

  /** Svuota l'eventuale segno in attesa (es. a fine video). */
  LIS.Recognizer.prototype.flush = function () {
    if (this.pending) this._emit();
  };

  if (typeof module !== "undefined" && module.exports) module.exports = LIS;
  else root.LIS = LIS;
})(typeof self !== "undefined" ? self : this);
