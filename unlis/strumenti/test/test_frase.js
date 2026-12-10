// Test del motore: costruisce frasi sintetiche dai landmark reali e verifica la trascrizione.
// uso: node test_frase.js templates.json
const fs = require("fs");
const LIS = require("../../static/lis_core.js");
if (process.env.HOLD) LIS.HOLD = +process.env.HOLD;

const T = JSON.parse(fs.readFileSync(process.argv[2] || "templates.json", "utf8"));
const byId = Object.fromEntries(T.templates.map((t) => [t.id, t]));

let seed = 12345;
function rnd() { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; }
function gauss() { return Math.sqrt(-2 * Math.log(rnd() + 1e-9)) * Math.cos(2 * Math.PI * rnd()); }

function clone(f) { return { p: f.p.slice(), l: f.l && f.l.slice(), r: f.r && f.r.slice() }; }

// specchia un frame (simula un segnante mancino)
function mirrorFrame(f) {
  const nx = (x) => -x;
  const p = f.p;
  const out = { p: [nx(p[2]), p[3], nx(p[0]), p[1], nx(p[6]), p[7], nx(p[4]), p[5]], l: null, r: null };
  const mh = (h) => (h ? h.map((v, i) => (i % 2 === 0 ? -v : v)) : null);
  out.l = mh(f.r); out.r = mh(f.l);
  return out;
}

// cambia distanza/posizione in camera + rumore + mani perse a caso
function perturb(f, cam, noise, drop) {
  const g = (v, i) => (i % 2 === 0 ? v * cam.s + cam.dx : v * cam.s + cam.dy) + gauss() * noise;
  const out = { p: f.p.map(g), l: f.l && f.l.map(g), r: f.r && f.r.map(g) };
  if (out.l && rnd() < drop) out.l = null;
  if (out.r && rnd() < drop) out.r = null;
  return out;
}

function stretch(frames, k) {
  const n = Math.max(2, Math.round(frames.length * k));
  return Array.from({ length: n }, (_, i) => clone(frames[Math.min(frames.length - 1, Math.round(i / k))]));
}

// posa a riposo: spalle come il primo frame, polsi in basso, mani non viste
function restFrame(ref) {
  const p = ref.p.slice();
  const sw = Math.hypot(p[0] - p[2], p[1] - p[3]);
  const cy = (p[1] + p[3]) / 2;
  p[4] = p[0] + 0.1 * sw; p[5] = cy + 1.5 * sw;
  p[6] = p[2] - 0.1 * sw; p[7] = cy + 1.5 * sw;
  return { p, l: null, r: null };
}

function lerpFrames(a, b, n) {
  const out = [];
  for (let i = 1; i <= n; i++) {
    const u = i / (n + 1);
    out.push({ p: a.p.map((v, k) => v + (b.p[k] - v) * u), l: null, r: null });
  }
  return out;
}

function makeSentence(ids, o) {
  let stream = [];
  const ref = byId[ids[0]].frames[0];
  for (let i = 0; i < o.restStart; i++) stream.push(restFrame(ref));
  ids.forEach((id, n) => {
    let fr = byId[id].frames.map(clone);
    if (o.mirror) fr = fr.map(mirrorFrame);
    fr = stretch(fr, o.speeds[n % o.speeds.length]);
    const prev = stream[stream.length - 1];
    stream = stream.concat(lerpFrames(prev, fr[0], o.trans), fr);
    if (o.restBetween) {
      const r = restFrame(ref);
      stream = stream.concat(lerpFrames(fr[fr.length - 1], r, o.trans), Array(o.restBetween).fill(0).map(() => restFrame(ref)));
    }
  });
  const last = stream[stream.length - 1];
  stream = stream.concat(lerpFrames(last, restFrame(ref), o.trans), Array(8).fill(0).map(() => restFrame(ref)));
  const cam = { s: o.camScale, dx: o.camDx, dy: 0.02 };
  return stream.map((f) => perturb(f, cam, o.noise, o.drop));
}

function run(name, ids, o, recOpts) {
  const out = [];
  const rec = new LIS.Recognizer(T, Object.assign({ onSign: (s) => out.push(s) }, recOpts));
  const stream = makeSentence(ids, o);
  for (const f of stream) rec.push(f);
  rec.flush();
  const got = out.map((s) => s.gloss);
  const ok = got.join(" ") === ids.map((i) => byId[i].gloss || i).join(" ");
  console.log(`${ok ? "OK " : "ERR"} ${name.padEnd(28)} atteso: ${ids.join(" ").padEnd(28)} ottenuto: ${out.map((s) => `${s.gloss}(${s.score.toFixed(2)})`).join(" ")}`);
  return ok;
}

const base = { restStart: 6, trans: 4, restBetween: 0, speeds: [1], mirror: false, camScale: 1, camDx: 0, noise: 0.002, drop: 0.05 };
const cases = [
  ["pulito", ["IO", "LAVORARE", "IERI"], base],
  ["con pause", ["MAMMA", "LAVORARE"], { ...base, restBetween: 6 }],
  ["veloce 0.7x", ["IO", "MAMMA", "LAVORARE"], { ...base, speeds: [0.7] }],
  ["lento 1.5x", ["IERI", "IO", "LAVORARE"], { ...base, speeds: [1.5] }],
  ["velocita' miste", ["MAMMA", "IERI", "IO"], { ...base, speeds: [0.8, 1.3, 1.1] }],
  ["mancino", ["IO", "LAVORARE", "IERI"], { ...base, mirror: true }],
  ["camera lontana + rumore", ["LAVORARE", "MAMMA"], { ...base, camScale: 0.6, camDx: 0.3, noise: 0.006, drop: 0.2 }],
  ["ripetizione", ["MAMMA", "MAMMA"], { ...base, restBetween: 5 }],
  ["solo riposo", [], { ...base }],
];
let okN = 0;
for (const [n, ids, o] of cases) {
  if (!ids.length) {
    const out = [];
    const rec = new LIS.Recognizer(T, { onSign: (s) => out.push(s) });
    const r = restFrame(T.templates[0].frames[0]);
    for (let i = 0; i < 60; i++) rec.push(perturb(r, { s: 1, dx: 0, dy: 0 }, 0.004, 0));
    rec.flush();
    const ok = out.length === 0;
    okN += ok;
    console.log(`${ok ? "OK " : "ERR"} ${n.padEnd(28)} atteso: (niente)                     ottenuto: ${out.map((s) => s.gloss).join(" ")}`);
    continue;
  }
  okN += run(n, ids, o);
}
console.log(`\n${okN}/${cases.length} casi corretti`);
