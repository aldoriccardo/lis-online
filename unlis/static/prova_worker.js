/*
 * prova_worker.js - banco di prova della unLIS (gira in un Web Worker: la pagina resta libera)
 *
 * "Lascia fuori un attore": per ogni esempio di una parola che ha esempi di ALTRI attori,
 * si tolgono dal dizionario tutti gli esempi di quella parola fatti dallo STESSO attore e si fa
 * "segnare" l'esempio al riconoscitore (riposo - segno - riposo). Cosi' si misura quello che
 * conta davvero: riconoscere il segno di una persona che il dizionario non conosce.
 */
/* global LIS */
let DIZ = null, DIZ_URL = null, fermo = false;

self.onmessage = async (e) => {
  const m = e.data;
  if (m.tipo === "ferma") { fermo = true; return; }
  if (m.tipo !== "avvia") return;
  fermo = false;
  try {
    if (!self.LIS) importScripts(m.core);
    if (!DIZ || DIZ_URL !== m.dizionario) {
      self.postMessage({ tipo: "stato", testo: "Carico il dizionario…" });
      DIZ = await (await fetch(m.dizionario, { cache: "no-cache" })).json();
      DIZ_URL = m.dizionario;
    }
    await esegui(m);
  } catch (err) {
    self.postMessage({ tipo: "errore", testo: String(err && err.message || err) });
  }
};

const norm = (g) => String(g).normalize("NFD").replace(/[̀-ͯ]/g, "").toUpperCase().trim()
  .replace(/[^A-Z0-9]+/g, "_").replace(/^_|_$/g, "");

/** Chi ha fatto l'esempio (vedi attori.js: stessa regola). */
function attore(id, attori) {
  id = String(id);
  if (id.includes("#U")) return "webcam";
  if (attori[id]) return attori[id];
  const m = id.match(/_(\d+)$/);
  const n = m ? +m[1] : 0;
  if (n >= 201) return "altra libreria " + n;
  if (n >= 101) return "dizionario_lis " + n;
  if (n >= 90) return "esempio " + n;
  return "libreria LIS";
}

function riposo(fr) {
  const p = fr.p.slice(), sw = Math.hypot(p[0] - p[2], p[1] - p[3]), cy = (p[1] + p[3]) / 2;
  p[4] = p[0] + 0.1 * sw; p[5] = cy + 1.5 * sw; p[6] = p[2] - 0.1 * sw; p[7] = cy + 1.5 * sw;
  return fr.c ? { p, c: [-1, -1, -1, -1] } : { p, l: null, r: null };
}

async function esegui(m) {
  const t0 = Date.now();
  let T = DIZ.templates.concat(m.esempi || []);
  if (m.parole) {
    const ok = new Set(m.parole.map(norm));
    T = T.filter((t) => ok.has(norm(t.gloss || t.id)));
  }
  const perGlossa = {};
  for (const t of T) (perGlossa[t.gloss] = perGlossa[t.gloss] || []).push(t);
  // prove: esempi la cui parola ha almeno un esempio di un ALTRO attore
  const prove = [];
  for (const g in perGlossa) {
    const es = perGlossa[g];
    for (const e of es) {
      const a = attore(e.id, m.attori);
      const stesso = es.filter((x) => attore(x.id, m.attori) === a);
      if (stesso.length < es.length) prove.push({ e, g, a, escludi: new Set(stesso.map((x) => x.id)), rimasti: es.length - stesso.length });
    }
  }
  if (m.limite && prove.length > m.limite) {
    // campione regolare (sempre lo stesso: le prove si possono confrontare nel tempo)
    const passo = prove.length / m.limite;
    const scelte = [];
    for (let k = 0; k < m.limite; k++) scelte.push(prove[Math.floor(k * passo)]);
    prove.length = 0; prove.push(...scelte);
  }
  self.postMessage({ tipo: "inizio", segni: T.length, parole: Object.keys(perGlossa).length, prove: prove.length });
  if (!prove.length) { self.postMessage({ tipo: "fine", righe: [], secondi: 0 }); return; }

  self.postMessage({ tipo: "stato", testo: `Preparo il riconoscitore (${T.length} esempi)…` });
  const rec = new LIS.Recognizer({ ...DIZ, templates: T }, { threshold: m.soglia });
  const righe = [];
  for (let k = 0; k < prove.length; k++) {
    if (fermo) break;
    const pr = prove[k], fr = pr.e.frames;
    rec.escludi = pr.escludi;
    rec.reset();
    const scritti = [];
    rec.onSign = (s) => scritti.push(s.gloss);
    const r0 = riposo(fr[0]);
    const flusso = [].concat(Array(5).fill(r0), fr, Array(12).fill(r0));
    let pos = 99, punteggio = Infinity, conc = null, concPunt = Infinity;
    for (const f of flusso) {
      const top = f.c ? rec.pushCoded(f) : rec.push(f);
      for (let i = 0; i < top.length; i++) {
        const c = top[i];
        if (!(c.score < 1e5)) continue;
        if (c.gloss === pr.g) { if (i < pos) pos = i; if (c.score < punteggio) punteggio = c.score; }
        else if (c.score < concPunt) { concPunt = c.score; conc = c.gloss; }
      }
    }
    rec.flush();
    righe.push({ id: pr.e.id, parola: pr.g, attore: pr.a, rimasti: pr.rimasti, scritti,
                 giusto: scritti.includes(pr.g), posizione: pos < 99 ? pos + 1 : null,
                 punteggio: isFinite(punteggio) ? +punteggio.toFixed(3) : null,
                 concorrente: conc, punteggio_conc: isFinite(concPunt) ? +concPunt.toFixed(3) : null });
    if (k % 2 === 0 || k === prove.length - 1)
      self.postMessage({ tipo: "avanzamento", fatte: k + 1, totale: prove.length, ultime: righe.slice(-2) });
    await new Promise((r) => setTimeout(r, 0));     // per ricevere "ferma"
  }
  self.postMessage({ tipo: "fine", righe, fermato: fermo, secondi: Math.round((Date.now() - t0) / 1000) });
}
