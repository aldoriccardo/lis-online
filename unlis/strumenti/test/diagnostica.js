// diagnostica.js - perche' la unLIS sbaglia un video?
//
// Per ogni segno del file verita' guarda il tratto di video in cui viene eseguito e risponde:
//   - a che POSTO arriva il segno giusto fra tutti quelli del dizionario (1 = primo)
//   - con che PUNTEGGIO (sotto la soglia 0,60 verrebbe scritto)
//   - quali segni gli passano davanti
// Cosi' si capisce se il problema e' la divisione in segni, la soglia o il dizionario
// (segno giusto lontanissimo = variante diversa o segnante troppo diverso).
//
// uso (da H:\nuovalis\procedura_completa):
//   node flask_app\unlis\strumenti\test\diagnostica.js flask_app\unlis\dati\dizionario_unlis.json ^
//        test\json\colori_segni.json test\colori_segni.verita.json  [margine_s=0.5] [--solo]
//   --solo  confronta solo con i segni presenti nel file verita' (vocabolario ridotto)
//
// Il JSON del video si crea con la procedura LIS:
//   python lis_avatar\crea_json_da_video.py --video test\video --json test\json --silenzioso
"use strict";
const fs = require("fs");
const path = require("path");
const LIS = require(path.join(__dirname, "..", "..", "static", "lis_core.js"));

const argv = process.argv.slice(2);
const SOLO = argv.includes("--solo");          // confronta solo con i segni del file verita'
const [dizFile, lmFile, verFile, margArg] = argv.filter((a) => a !== "--solo");
if (!verFile) {
  console.log("uso: node diagnostica.js dizionario_unlis.json video.json video.verita.json [margine_s]");
  process.exit(1);
}
const MARGINE = margArg ? +margArg : 0.5;
const leggi = (f) => JSON.parse(fs.readFileSync(f, "utf8").replace(/^\uFEFF/, ""));

// ------------------------------------------------ video: JSON di crea_json_da_video.py -> fotogrammi {p,l,r} a 15 fps
const POSE = ["left_shoulder", "right_shoulder", "left_wrist", "right_wrist"];
const MANO = ["wrist","thumb_cmc","thumb_mcp","thumb_ip","thumb_tip","index_mcp","index_pip","index_dip","index_tip",
  "middle_mcp","middle_pip","middle_dip","middle_tip","ring_mcp","ring_pip","ring_dip","ring_tip","pinky_mcp","pinky_pip",
  "pinky_dip","pinky_tip"];

function fotogrammi(d) {
  const m = d.metadata, a = m.width / m.height, fps = +m.fps || 25;
  const n = Math.max(1, Math.round(d.frames.length / fps * LIS.FPS));
  const out = [];
  for (let k = 0; k < n; k++) {
    const fr = d.frames[Math.min(d.frames.length - 1, Math.round(k * fps / LIS.FPS))];
    if (!fr.pose) { out.push(null); continue; }
    const p = [];
    for (const nome of POSE) p.push(fr.pose[nome].x * a, fr.pose[nome].y);
    const mano = (h) => h && MANO.flatMap((nm) => [h[nm].x * a, h[nm].y]);
    // mani assegnate ai polsi della posa (come nella pagina e nel dizionario)
    const cand = [fr.left_hand, fr.right_hand].filter(Boolean).map(mano);
    const dist = (h, i) => Math.hypot(h[0] - p[i], h[1] - p[i + 1]);
    let l = null, r = null;
    if (cand.length === 1) { if (dist(cand[0], 4) <= dist(cand[0], 6)) l = cand[0]; else r = cand[0]; }
    else if (cand.length === 2) {
      const [x, y] = cand;
      if (dist(x, 4) + dist(y, 6) <= dist(x, 6) + dist(y, 4)) { l = x; r = y; } else { l = y; r = x; }
    }
    out.push({ p, l, r });
  }
  return out;
}

// ------------------------------------------------ punteggio di TUTTI i segni su un tratto di video
function punteggi(rec, frames) {
  rec.tracksN.forEach((k) => k.reset());
  rec.tracksM.forEach((k) => k.reset());
  const best = new Map();           // glossa -> miglior punteggio nel tratto
  let t = 0;
  for (const fr of frames) {
    const f = fr && LIS.frameFeatures(fr);
    if (!f) continue;
    if (rec.forme) {
      const K = rec.forme.length;
      for (const x of f) {
        x.tD = new Float32Array(K); x.tN = new Float32Array(K);
        for (let k = 0; k < K; k++) {
          const rr = rec.raggi ? LIS.RAGGIO * rec.raggi[k] : 0;
          if (x.ds) x.tD[k] = Math.max(0, LIS.shapeDist(x.ds, rec.forme[k]) - rr);
          if (x.ns) x.tN[k] = Math.max(0, LIS.shapeDist(x.ns, rec.forme[k]) - rr);
        }
      }
    }
    for (let j = 0; j < rec.tpls.length; j++) {
      const s = Math.min(rec.tracksN[j].step(f[0], t).score, rec.tracksM[j].step(f[1], t).score);
      const g = rec.tpls[j].gloss;
      if (!(best.get(g) <= s)) best.set(g, s);
    }
    t++;
  }
  return [...best.entries()].sort((a, b) => a[1] - b[1]);
}

// ------------------------------------------------ main
console.log("Carico il dizionario...");
const ver = leggi(verFile);
const diz = leggi(dizFile);
if (SOLO) {
  const attese = new Set(ver.segni.map((s) => s.lemma.normalize("NFC").toUpperCase()));
  diz.templates = diz.templates.filter((t) => attese.has((t.gloss || t.id).normalize("NFC").toUpperCase()));
  console.log("Modalita' --solo: confronto solo con i segni attesi.");
}
const rec = new LIS.Recognizer(diz, { threshold: 0.6 });
const frames = fotogrammi(leggi(lmFile));
const conPersona = frames.filter(Boolean).length;
console.log(`Dizionario: ${rec.tpls.length} segni.  Video: ${frames.length} fotogrammi a ${LIS.FPS} fps, persona vista in ${conPersona}.`);
if (conPersona < frames.length * 0.8) console.log("ATTENZIONE: la persona non e' vista in molti fotogrammi (inquadratura?).");
let manoVista = 0;
for (const f of frames) if (f && (f.l || f.r)) manoVista++;
console.log(`Almeno una mano vista in ${manoVista} fotogrammi su ${frames.length}.\n`);

const fmt = (x) => (x < 1e5 ? x.toFixed(2) : "—");
let primi = 0, sottoSoglia = 0, top10 = 0;
for (const s of ver.segni) {
  const a = Math.max(0, Math.round((s.inizio_s - MARGINE) * LIS.FPS));
  const b = Math.min(frames.length, Math.round((s.fine_s + MARGINE) * LIS.FPS));
  const cl = punteggi(rec, frames.slice(a, b));
  const g = s.lemma.normalize("NFC").toUpperCase();
  const pos = cl.findIndex(([gl]) => gl === g);
  const sc = pos >= 0 ? cl[pos][1] : null;
  if (pos === 0) primi++;
  if (pos >= 0 && pos < 10) top10++;
  if (sc != null && sc < 0.6) sottoSoglia++;
  const davanti = cl.slice(0, 5).map(([gl, v]) => `${gl} ${fmt(v)}`).join(", ");
  console.log(`${String(s.ordine).padStart(2)}. ${g.padEnd(12)} posto ${pos >= 0 ? String(pos + 1).padStart(5) : "  n/d"}` +
              `  punteggio ${sc != null ? fmt(sc) : "n/d"}   migliori: ${davanti}`);
}
const n = ver.segni.length;
console.log(`\nSegno giusto al 1° posto: ${primi}/${n}   nei primi 10: ${top10}/${n}   sotto la soglia 0,60: ${sottoSoglia}/${n}`);
console.log("Lettura: 1° posto ma sopra soglia -> alzare la soglia o aggiungere esempi;" +
            " posto alto (centinaia) -> variante/segnante diverso: serve un esempio di quel segno.");
