// Valutazione sul dizionario completo: ogni segno viene "rifatto" con variazioni
// (velocita', ampiezza del movimento, spostamento delle mani, rumore, mani perse, mancino)
// e passato al riconoscitore dentro un flusso continuo (riposo - segno - riposo).
// uso: node valuta.js templates.json [livello: 0 lieve | 1 medio | 2 forte] [soglia]
const fs = require("fs");
const LIS = require("../../static/lis_core.js");

const T = JSON.parse(fs.readFileSync(process.argv[2] || "templates.json", "utf8"));
const LEVEL = +(process.argv[3] || 1);
const THR = process.argv[4] ? +process.argv[4] : undefined;

let seed = 7;
const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; };
const gauss = () => Math.sqrt(-2 * Math.log(rnd() + 1e-9)) * Math.cos(2 * Math.PI * rnd());
const U = (a, b) => a + (b - a) * rnd();

const P = [
  { speed: [0.85, 1.2], amp: [0.95, 1.05], off: 0.04, noise: 0.002, drop: 0.03, mirror: 0.0 },
  { speed: [0.75, 1.35], amp: [0.88, 1.12], off: 0.10, noise: 0.004, drop: 0.10, mirror: 0.2 },
  { speed: [0.6, 1.6], amp: [0.8, 1.2], off: 0.18, noise: 0.007, drop: 0.20, mirror: 0.3 },
][LEVEL];

function variant(frames) {
  const k = U(...P.speed), amp = U(...P.amp);
  const offL = [gauss() * P.off, gauss() * P.off], offR = [gauss() * P.off, gauss() * P.off];
  const mir = rnd() < P.mirror;
  const n = Math.max(2, Math.round(frames.length * k));
  const out = [];
  for (let i = 0; i < n; i++) {
    const f = frames[Math.min(frames.length - 1, Math.round(i / k))];
    const p = f.p;
    const cx = (p[0] + p[2]) / 2, cy = (p[1] + p[3]) / 2, sw = Math.hypot(p[0] - p[2], p[1] - p[3]);
    // sposta/scala l'intera mano (polso + 21 punti) rispetto al centro spalle
    const move = (x, y, off, wx, wy) => {
      const nwx = cx + (wx - cx) * amp + off[0] * sw, nwy = cy + (wy - cy) * amp + off[1] * sw;
      return [x - wx + nwx + gauss() * P.noise, y - wy + nwy + gauss() * P.noise];
    };
    const hand = (h, wx, wy, off) => {
      if (!h || rnd() < P.drop) return null;
      const o = [];
      for (let j = 0; j < 42; j += 2) o.push(...move(h[j], h[j + 1], off, h[0], h[1]));
      return o;
    };
    const lw = move(p[4], p[5], offL, p[4], p[5]), rw = move(p[6], p[7], offR, p[6], p[7]);
    let fr = { p: [p[0], p[1], p[2], p[3], ...lw, ...rw], l: hand(f.l, f.l && f.l[0], f.l && f.l[1], offL), r: hand(f.r, f.r && f.r[0], f.r && f.r[1], offR) };
    if (mir) {
      const q = fr.p, mh = (h) => h && h.map((v, j) => (j % 2 ? v : -v));
      fr = { p: [-q[2], q[3], -q[0], q[1], -q[6], q[7], -q[4], q[5]], l: mh(fr.r), r: mh(fr.l) };
    }
    out.push(fr);
  }
  return out;
}

function rest(ref) {
  const p = ref.p.slice(), sw = Math.hypot(p[0] - p[2], p[1] - p[3]), cy = (p[1] + p[3]) / 2;
  p[4] = p[0] + 0.1 * sw; p[5] = cy + 1.5 * sw; p[6] = p[2] - 0.1 * sw; p[7] = cy + 1.5 * sw;
  return { p, l: null, r: null };
}
function lerp(a, b, n) {
  return Array.from({ length: n }, (_, i) => ({ p: a.p.map((v, k) => v + (b.p[k] - v) * ((i + 1) / (n + 1))), l: null, r: null }));
}

if (process.argv[5]) LIS.LEN_PEN = +process.argv[5];
if (process.env.HOLD) LIS.HOLD = +process.env.HOLD;
const opts = THR != null ? { threshold: THR } : {};
if (process.argv[6]) opts.margin = +process.argv[6];
if (process.argv[7]) opts.maxScore = +process.argv[7];
const rec = new LIS.Recognizer(process.env.DIZ ? JSON.parse(fs.readFileSync(process.env.DIZ, "utf8")) : T, opts);
let ok = 0, wrong = 0, none = 0, extra = 0, top5 = 0;
const conf = {};
const t0 = Date.now();
for (const t of T.templates) {
  const v = variant(t.frames);
  const r0 = rest(t.frames[0]);
  const stream = [...Array(5).fill(r0), ...lerp(r0, v[0], 4), ...v, ...lerp(v[v.length - 1], r0, 4), ...Array(8).fill(r0)];
  const got = [];
  rec.onSign = (s) => got.push(s);
  rec.reset();
  let bestRank = 99;
  for (const f of stream) {
    const top = rec.push(f);
    const i = top.findIndex((c) => c.gloss === t.gloss);
    if (i >= 0) bestRank = Math.min(bestRank, i);
  }
  rec.flush();
  if (bestRank < 5) top5++;
  const g = got.map((s) => s.gloss);
  if (g.length === 0) none++;
  else if (g.includes(t.gloss)) { ok++; if (g.length > 1) extra++; }
  else { wrong++; conf[t.gloss] = g.join("+"); }
}
const n = T.templates.length;
console.log(`livello ${LEVEL}  pen ${LIS.LEN_PEN} hold ${LIS.HOLD}  soglia ${rec.threshold} margine ${rec.margin} max ${rec.maxScore}  segni ${n}  (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
console.log(`corretti ${ok} (${(100 * ok / n).toFixed(1)}%)  sbagliati ${wrong}  non riconosciuti ${none}  con segni in piu' ${extra}  corretto nei primi 5: ${(100 * top5 / n).toFixed(1)}%`);
console.log("confusioni:", Object.entries(conf).slice(0, 40).map(([a, b]) => `${a}->${b}`).join(", "));
