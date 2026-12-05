/*
 * avviso_database.js  -  Cartello di STOP a tutto schermo quando il database non risponde.
 * Viene aggiunto da solo a ogni pagina dal modulo controllo_database (non serve toccare i template).
 *
 *  - controlla /api/db_stato all'apertura della pagina e quando si torna sulla scheda
 *  - intercetta le risposte dell'app con l'intestazione X-Errore-Database (503)
 *  - mentre il cartello e' visibile riprova da solo ogni 15 secondi; quando il database
 *    torna, il cartello sparisce e compare "Database di nuovo disponibile"
 */
(function () {
  "use strict";
  if (window.__avvisoDatabase) return;
  window.__avvisoDatabase = true;

  var RIPROVA_OGNI = 15;          // secondi
  var fetchOriginale = window.fetch.bind(window);
  var visibile = false, conto = 0, timer = null;

  var CSS = [
    "#avviso-db{position:fixed;inset:0;z-index:2147483000;display:none;align-items:center;justify-content:center;",
    "padding:20px;background:rgba(20,10,10,.72);backdrop-filter:blur(3px);font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif}",
    "#avviso-db.aperto{display:flex;animation:adb-in .25s ease-out}",
    "#avviso-db .adb-carta{background:#fff;color:#1d1d1f;max-width:460px;width:100%;border-radius:18px;",
    "box-shadow:0 20px 60px rgba(0,0,0,.45);padding:28px 26px 22px;text-align:center;border-top:8px solid #c8102e}",
    "#avviso-db svg{width:132px;height:132px;display:block;margin:0 auto 14px;filter:drop-shadow(0 4px 8px rgba(0,0,0,.25));",
    "animation:adb-pulsa 1.6s ease-in-out infinite}",
    "#avviso-db h2{margin:0 0 8px;font-size:1.45rem;line-height:1.2;color:#a50d25;letter-spacing:.01em}",
    "#avviso-db .adb-msg{margin:0 0 12px;font-size:1.02rem;line-height:1.45}",
    "#avviso-db .adb-fermo{display:inline-block;margin:0 0 14px;padding:6px 12px;border-radius:999px;background:#fdecef;",
    "color:#a50d25;font-weight:600;font-size:.9rem}",
    "#avviso-db .adb-cons{text-align:left;white-space:pre-line;background:#f5f5f7;border-left:4px solid #c8102e;",
    "border-radius:8px;padding:10px 12px;margin:0 0 16px;font-size:.92rem;line-height:1.45}",
    "#avviso-db .adb-cons b{display:block;margin-bottom:2px}",
    "#avviso-db button{font:inherit;font-weight:600;font-size:1rem;border:0;border-radius:10px;padding:11px 22px;",
    "background:#c8102e;color:#fff;cursor:pointer;min-width:170px}",
    "#avviso-db button:hover{background:#a50d25}#avviso-db button:focus-visible{outline:3px solid #ffb3c0;outline-offset:2px}",
    "#avviso-db button[disabled]{opacity:.65;cursor:progress}",
    "#avviso-db .adb-det{margin:10px 0 0;font:.75rem/1.35 ui-monospace,Consolas,monospace;color:#86868b;word-break:break-word}",
    "#avviso-db .adb-conto{margin:10px 0 0;font-size:.85rem;color:#6e6e73}",
    "#avviso-db-ok{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:2147483001;background:#1b7f3b;",
    "color:#fff;padding:12px 20px;border-radius:12px;font:600 1rem system-ui,sans-serif;box-shadow:0 8px 24px rgba(0,0,0,.3);",
    "display:none}#avviso-db-ok.aperto{display:block;animation:adb-in .25s ease-out}",
    "@keyframes adb-in{from{opacity:0;transform:scale(.96)}to{opacity:1;transform:none}}",
    "@keyframes adb-pulsa{0%,100%{transform:scale(1)}50%{transform:scale(1.06)}}",
    "@media (prefers-reduced-motion:reduce){#avviso-db svg,#avviso-db.aperto,#avviso-db-ok.aperto{animation:none}}"
  ].join("");

  // cartello stradale di STOP: ottagono rosso, bordo bianco, scritta STOP
  var STOP_SVG =
    '<svg viewBox="0 0 200 200" role="img" aria-label="Cartello di stop">' +
    '<polygon points="58.6,0 141.4,0 200,58.6 200,141.4 141.4,200 58.6,200 0,141.4 0,58.6" fill="#fff"/>' +
    '<polygon points="61.9,8 138.1,8 192,61.9 192,138.1 138.1,192 61.9,192 8,138.1 8,61.9" fill="#c8102e"/>' +
    '<polygon points="64.4,14 135.6,14 186,64.4 186,135.6 135.6,186 64.4,186 14,135.6 14,64.4" fill="none" stroke="#fff" stroke-width="4"/>' +
    '<text x="100" y="100" text-anchor="middle" dominant-baseline="central" fill="#fff" ' +
    'font-family="Arial Black,Arial,Helvetica,sans-serif" font-weight="900" font-size="58" letter-spacing="2">STOP</text>' +
    '</svg>';

  var radice, elDet, elMsg, elCons, elConto, bottone, elOk;

  function crea() {
    if (radice) return;
    var st = document.createElement("style");
    st.textContent = CSS;
    document.head.appendChild(st);

    radice = document.createElement("div");
    radice.id = "avviso-db";
    radice.setAttribute("role", "alertdialog");
    radice.setAttribute("aria-modal", "true");
    radice.setAttribute("aria-labelledby", "adb-titolo");
    radice.setAttribute("aria-describedby", "adb-msg");
    radice.innerHTML =
      '<div class="adb-carta">' + STOP_SVG +
      '<h2 id="adb-titolo">Database non disponibile</h2>' +
      '<p class="adb-msg" id="adb-msg"></p>' +
      '<span class="adb-fermo">La traduzione è ferma finché il database non torna attivo</span>' +
      '<div class="adb-cons"><b>Cosa fare</b><span></span></div>' +
      '<button type="button">Riprova ora</button>' +
      '<p class="adb-conto" aria-live="polite"></p><p class="adb-det"></p></div>';
    document.body.appendChild(radice);
    elMsg = radice.querySelector(".adb-msg");
    elCons = radice.querySelector(".adb-cons span");
    elConto = radice.querySelector(".adb-conto");
    elDet = radice.querySelector(".adb-det");
    bottone = radice.querySelector("button");
    bottone.addEventListener("click", function () { verifica(true); });
    // il cartello non si chiude con Esc o cliccando fuori: la procedura e' ferma davvero
    radice.addEventListener("keydown", function (e) { if (e.key === "Tab") { e.preventDefault(); bottone.focus(); } });

    elOk = document.createElement("div");
    elOk.id = "avviso-db-ok";
    elOk.setAttribute("role", "status");
    elOk.textContent = "✓ Database di nuovo disponibile";
    document.body.appendChild(elOk);
  }

  function mostra(dati) {
    if (!document.body) {   // pagina ancora in caricamento
      document.addEventListener("DOMContentLoaded", function () { mostra(dati); });
      return;
    }
    crea();
    elMsg.textContent = (dati && dati.messaggio) || "Il database non risponde.";
    elCons.textContent = (dati && dati.consiglio) || "Controlla che MySQL / MariaDB sia acceso.";
    elDet.textContent = (dati && dati.dettaglio) ? "Dettaglio tecnico: " + dati.dettaglio : "";
    if (!visibile) {
      visibile = true;
      radice.classList.add("aperto");
      elOk.classList.remove("aperto");
      bottone.focus();
      // ferma la voce dell'eventuale lettura in corso
      try { window.speechSynthesis && window.speechSynthesis.cancel(); } catch (e) {}
    }
    conto = RIPROVA_OGNI;
    if (!timer) timer = setInterval(scandisci, 1000);
    scandisci(true);
  }

  function nascondi() {
    if (!visibile) return;
    visibile = false;
    clearInterval(timer); timer = null;
    radice.classList.remove("aperto");
    elOk.classList.add("aperto");
    setTimeout(function () { elOk.classList.remove("aperto"); }, 4000);
  }

  function scandisci(soloTesto) {
    if (!visibile) return;
    if (soloTesto !== true) conto--;
    if (conto <= 0) { verifica(false); return; }
    elConto.textContent = "Riprovo da solo tra " + conto + " s…";
  }

  function verifica(daBottone) {
    if (daBottone && bottone) { bottone.disabled = true; bottone.textContent = "Controllo…"; }
    return fetchOriginale("/api/db_stato?forza=1", { cache: "no-store" })
      .then(function (r) {
        return r.json().catch(function () {
          return { ok: false, messaggio: "Il controllo del database ha dato un errore (HTTP " + r.status + ").",
                   consiglio: "Guarda la console dell'app (PyCharm) e mandami le ultime righe.",
                   dettaglio: "/api/db_stato -> HTTP " + r.status };
        });
      })
      .then(function (d) { d.ok ? nascondi() : mostra(d); })
      .catch(function () {   // risponde nemmeno l'app: e' spenta l'app, non solo il database
        mostra({ messaggio: "L'app non risponde (server spento o connessione assente).",
                 consiglio: "Controlla che l'app sia avviata (python app.py, oppure sul server: sudo systemctl status lis) e la connessione a internet." });
      })
      .finally(function () {
        if (bottone) { bottone.disabled = false; bottone.textContent = "Riprova ora"; }
        conto = RIPROVA_OGNI;
      });
  }

  // ogni risposta dell'app che dice "database non disponibile" accende il cartello
  window.fetch = function () {
    return fetchOriginale.apply(window, arguments).then(function (r) {
      if (r.status === 503 && r.headers.get("X-Errore-Database") === "1") {
        r.clone().json().then(mostra).catch(function () { mostra(null); });
      }
      return r;
    });
  };

  function controlloIniziale() {
    fetchOriginale("/api/db_stato", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (d) { if (!d.ok) mostra(d); })
      .catch(function () {});
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", controlloIniziale);
  else controlloIniziale();
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible" && !visibile) controlloIniziale();
  });
})();
