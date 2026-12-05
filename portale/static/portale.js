// Mano a 21 punti (dati reali MediaPipe dall'alfabeto manuale) che passa da una lettera all'altra.
const script = document.currentScript || document.querySelector("script[data-mani]");
const URL_MANI = document.querySelector("script[data-mani]").dataset.mani;
const OSSA = [[0,1],[1,2],[2,3],[3,4],[0,5],[5,6],[6,7],[7,8],[5,9],[9,10],[10,11],[11,12],
              [9,13],[13,14],[14,15],[15,16],[13,17],[17,18],[18,19],[19,20],[0,17]];
const PUNTE = new Set([4, 8, 12, 16, 20]);
const NS = "http://www.w3.org/2000/svg";
const svg = document.getElementById("mano-svg");
const lettera = document.getElementById("mano-lettera");
const bottoni = [...document.querySelectorAll(".mano-lettere button")];
const fermo = matchMedia("(prefers-reduced-motion: reduce)").matches;

const mani = await (await fetch(URL_MANI)).json();
const ordine = Object.keys(mani);
let attuale = mani[ordine[0]].map(p => p.slice()), indice = 0, automatico = !fermo, anim = null;

const linee = OSSA.map(() => svg.appendChild(document.createElementNS(NS, "line")));
linee.forEach(l => l.setAttribute("class", "osso"));
const cerchi = attuale.map((_, i) => {
  const c = svg.appendChild(document.createElementNS(NS, "circle"));
  c.setAttribute("class", i === 0 ? "polso" : PUNTE.has(i) ? "punta" : "giunto");
  c.setAttribute("r", i === 0 ? .085 : PUNTE.has(i) ? .07 : .05);
  return c;
});

function disegna(P) {
  OSSA.forEach(([a, b], k) => {
    const l = linee[k];
    l.setAttribute("x1", P[a][0]); l.setAttribute("y1", P[a][1]);
    l.setAttribute("x2", P[b][0]); l.setAttribute("y2", P[b][1]);
  });
  P.forEach((p, i) => { cerchi[i].setAttribute("cx", p[0]); cerchi[i].setAttribute("cy", p[1]); });
}

function vai(l) {
  const da = attuale.map(p => p.slice()), a = mani[l], t0 = performance.now(), durata = fermo ? 0 : 750;
  lettera.classList.add("cambia");
  setTimeout(() => { lettera.textContent = l; lettera.classList.remove("cambia"); }, fermo ? 0 : 300);
  svg.setAttribute("aria-label", `Mano che forma la lettera ${l}`);
  bottoni.forEach(b => b.setAttribute("aria-pressed", b.dataset.l === l));
  cancelAnimationFrame(anim);
  const passo = (now) => {
    const k = durata ? Math.min(1, (now - t0) / durata) : 1;
    const e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
    attuale = da.map((p, i) => [p[0] + (a[i][0] - p[0]) * e, p[1] + (a[i][1] - p[1]) * e]);
    disegna(attuale);
    if (k < 1) anim = requestAnimationFrame(passo);
  };
  anim = requestAnimationFrame(passo);
}

disegna(attuale);
bottoni.forEach(b => b.onclick = () => { automatico = false; indice = ordine.indexOf(b.dataset.l); vai(b.dataset.l); });
if (automatico) setInterval(() => { if (automatico) { indice = (indice + 1) % ordine.length; vai(ordine[indice]); } }, 2400);

// riga informativa di ogni modulo (facoltativa)
for (const el of document.querySelectorAll(".porta-info[data-info]")) {
  if (!el.dataset.info) continue;
  fetch(el.dataset.info).then(r => r.ok ? r.json() : null).then(d => { if (d && d.riga) el.textContent = d.riga; }).catch(() => {});
}
