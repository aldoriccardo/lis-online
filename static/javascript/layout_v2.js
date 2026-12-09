// Secondo aspetto (/v2).
//  - le lingue dei segni vanno sotto il riquadro della frase, con il titolo "Traduci in:"
//  - toccando una lingua in "Traduci in:" la pagina NON si ricarica: la lingua resta selezionata
//    ed e' quella in cui si traduce, qualunque sia la lingua di "Scrivo / parlo in"
//  - in "Scrivo / parlo in" sono segnate le lingue la cui lingua dei segni non e' disponibile
import { MAPPATURA_SEGNI, LABIALE } from "./lingue_ui.js";

const $ = id => document.getElementById(id);
const main = document.querySelector("main");
const lingue = $("lingue");
const destra = main && main.querySelectorAll(":scope > section.card")[1];
const LINGUA_PAGINA = new URLSearchParams(location.search).get("lingua") || "lis";
const CHIAVE = "v2_arrivo";

if (main && lingue && destra) {
  // --- impaginazione
  const colonna = document.createElement("div");
  colonna.className = "colonna-destra";
  destra.before(colonna);
  colonna.append(destra);
  const titolo = document.createElement("h2");
  titolo.className = "titolo-traduci";
  titolo.id = "titolo_traduci";
  titolo.textContent = "Traduci in:";
  colonna.append(titolo, lingue);

  // --- lingua di arrivo scelta in "Traduci in:"
  let arrivo = null;
  try { arrivo = localStorage.getItem(CHIAVE); } catch (e) {}

  const voce = c => lingue.querySelector(`.lingua-item[data-codice="${c}"]`);
  const sigla = c => voce(c)?.querySelector("b")?.textContent || c.toUpperCase();

  function mostraScelta() {
    lingue.querySelectorAll(".lingua-item[data-codice]").forEach(el =>
      el.setAttribute("aria-pressed", String(el.dataset.codice === arrivo)));
    // se si traduce in una lingua diversa da quella della pagina, le glosse sono nel secondo riquadro
    document.body.classList.toggle("v2-seconda", !!arrivo && arrivo !== LINGUA_PAGINA);
    const t = $("titolo");
    if (t && arrivo && !t.textContent.endsWith(sigla(arrivo))) {
      t.textContent = t.textContent.replace(/(→\s*)\S+\s*$/, `$1${sigla(arrivo)}`);
    }
  }

  // la pagina traduce verso la "seconda lingua" (colonna nascosta in questo aspetto):
  // la teniamo uguale alla lingua scelta qui, anche quando cambia "Scrivo / parlo in"
  function allineaSeconda() {
    if (!arrivo) return;
    const attiva = document.querySelector("#seconda .sec[aria-pressed='true']");
    if (attiva && attiva.dataset.codice === arrivo) return;
    const b = document.querySelector(`#seconda .sec[data-codice="${arrivo}"]`);
    if (b && !b.disabled) b.click();
  }

  function scegli(el) {
    if (!el) return;
    const c = el.dataset.codice;
    if (el.getAttribute("aria-disabled") === "true") {      // lingua senza database: avviso della pagina
      document.querySelector(`#seconda .sec[data-codice="${c}"]`)?.click();
      return;
    }
    arrivo = c;
    try { localStorage.setItem(CHIAVE, c); } catch (e) {}
    mostraScelta();
    allineaSeconda();
  }

  // il clic su "Traduci in:" lo gestiamo noi (prima e al posto di quello della pagina, che la ricaricava)
  lingue.addEventListener("click", e => {
    const el = e.target.closest(".lingua-item[data-codice]");
    if (!el) return;
    e.stopPropagation(); e.preventDefault();
    scegli(el);
  }, true);
  lingue.addEventListener("keydown", e => {
    if (e.key !== "Enter" && e.key !== " ") return;
    const el = e.target.closest(".lingua-item[data-codice]");
    if (!el) return;
    e.stopPropagation(); e.preventDefault();
    scegli(el);
  }, true);

  // all'avvio (le lingue arrivano dal server dopo il caricamento)
  function avvio() {
    if (!lingue.querySelector(".lingua-item")) return false;
    if (!arrivo || !voce(arrivo) || voce(arrivo).getAttribute("aria-disabled") === "true") arrivo = LINGUA_PAGINA;
    mostraScelta();
    allineaSeconda();
    return true;
  }
  if (!avvio()) {
    const oss = new MutationObserver(() => { if (avvio()) oss.disconnect(); });
    oss.observe(lingue, { childList: true });
  }
  // "(italiano labiale)" in "Scrivo / parlo in": si traduce in lis_ch (italiano labiale);
  // tornando a un'altra lingua da lis_ch si torna alla lingua dei segni di quella lingua
  const parloBox = $("parlo");
  if (parloBox) parloBox.addEventListener("click", e => {
    const b = e.target.closest(".pl[data-codice]");
    if (!b || b.disabled || b.getAttribute("aria-pressed") === "true") return;
    const c = b.dataset.codice;
    const labiale = MAPPATURA_SEGNI[LABIALE];
    if (c === LABIALE) scegli(voce(labiale));
    else if (arrivo === labiale) scegli(voce(MAPPATURA_SEGNI[c] || MAPPATURA_SEGNI[c.split("-")[0]]) || voce(LINGUA_PAGINA));
  }, true);

  const seconda = $("seconda");
  if (seconda) new MutationObserver(() => { allineaSeconda(); mostraScelta(); }).observe(seconda, { childList: true });

  // --- "Scrivo / parlo in": segna le lingue con la lingua dei segni non disponibile
  const statoSegni = () => {
    const m = {};
    lingue.querySelectorAll(".lingua-item[data-codice]").forEach(el => {
      m[el.dataset.codice] = { nondisp: el.classList.contains("nondisp"),
                               bloccata: el.getAttribute("aria-disabled") === "true",
                               motivo: (el.title.split(" — ")[1] || "").trim() };
    });
    return m;
  };
  const segnaParlo = () => {
    const st = statoSegni();
    if (!Object.keys(st).length) return;
    document.querySelectorAll("#parlo .pl[data-codice]").forEach(b => {
      const c = b.dataset.codice;
      const s = st[MAPPATURA_SEGNI[c] || MAPPATURA_SEGNI[c.split("-")[0]]];
      if (!s || !(s.nondisp || s.bloccata)) return;
      b.classList.add("nondisp");
      b.dataset.nd = "non disp.";
      if (!b.dataset.tipOk) { b.dataset.tipOk = "1"; b.title += " — " + (s.motivo || "lingua dei segni non disponibile"); }
      if (s.bloccata) { b.disabled = true; b.setAttribute("aria-disabled", "true"); }
    });
  };
  const parlo = $("parlo");
  if (parlo) new MutationObserver(segnaParlo).observe(parlo, { childList: true });
  new MutationObserver(segnaParlo).observe(lingue, { childList: true });
  segnaParlo();
}
