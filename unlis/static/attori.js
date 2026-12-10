/* attori.js - pagina /unlis/attori: mattoni del dizionario, copertura per argomento, banco di prova */
(function () {
  "use strict";
  const CFG = window.UNLIS_CONFIG;
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const num = (v) => Number(v).toLocaleString("it-IT");
  const pc = (a, b) => (b ? Math.round((100 * a) / b) + "%" : "–");
  const norm = (g) => String(g).normalize("NFD").replace(/[̀-ͯ]/g, "").toUpperCase().trim()
    .replace(/[^A-Z0-9]+/g, "_").replace(/^_|_$/g, "");
  const DIZ_URL = new URLSearchParams(location.search).get("diz") || "/dizionario/";   // dizionario dentro l'app
  const TUTTI_ARG = "__tutti_argomenti__", TUTTI = "__tutti__";

  let ESEMPI = [];          // {id, gloss}
  let ATTORI = {};          // file -> attore (da _indice.csv)
  let ARG = {};             // argomento -> [glosse]
  let USER = [];            // esempi registrati con la webcam (completi: vanno anche al banco di prova)
  let ultime = null;        // righe dell'ultima prova

  // ---------------------------------------------------------------- chi ha fatto l'esempio (= prova_worker.js)
  function attore(id) {
    id = String(id);
    if (id.includes("#U")) return "webcam";
    if (ATTORI[id]) return ATTORI[id];
    const m = id.match(/_(\d+)$/), n = m ? +m[1] : 0;
    if (n >= 201) return "altra libreria " + n;
    if (n >= 101) return "dizionario_lis " + n;
    if (n >= 90) return "esempio " + n;
    return "libreria LIS";
  }
  function fonte(id) {
    id = String(id);
    if (id.includes("#U")) return "Registrati con la webcam (Insegna un segno)";
    const m = id.match(/_(\d+)$/), n = m ? +m[1] : 0;
    if (n >= 201) return "Altre librerie (secondo attore)";
    if (n >= 101) return "dizionario_lis (attori)";
    if (n >= 90) return "Esempi aggiunti (_90 …)";
    return "Libreria LIS principale";
  }

  // ---------------------------------------------------------------- caricamento
  (async () => {
    try {
      const [diz, att, arg, us] = await Promise.all([
        fetch(CFG.dizionario, { cache: "no-cache" }).then((r) => r.json()),
        fetch(CFG.attori).then((r) => r.json()).catch(() => ({ attori: {} })),
        fetch(CFG.argomenti, { cache: "no-cache" }).then((r) => r.json()).catch(() => ({})),
        fetch(CFG.esempi, { cache: "no-cache" }).then((r) => (r.ok ? r.json() : { templates: [] })).catch(() => ({ templates: [] })),
      ]);
      ATTORI = att.attori || {}; ARG = arg; USER = us.templates || [];
      raccolta(att.raccolta || []);
      ESEMPI = diz.templates.map((t) => ({ id: t.id, gloss: t.gloss })).concat(USER.map((t) => ({ id: t.id, gloss: t.gloss })));
      $("nota-indice").textContent = Object.keys(ATTORI).length
        ? `Nomi degli attori presi da ${att.cartella}\\_indice.csv.`
        : "Nomi degli attori non disponibili: indica la cartella dei video degli attori in Gestione tecnica → Impostazioni.";
      $("link-diz").href = DIZ_URL;
      riempiArgomenti();
      mattoni();
      vocabolario();
      copertura();
      storico();
      $("stato").textContent = `Dizionario: ${num(diz.templates.length)} esempi` + (USER.length ? ` + ${USER.length} registrati con la webcam` : "") + ".";
    } catch (e) {
      $("stato").textContent = "Dizionario non caricato: " + e.message;
      $("stato").classList.add("err");
    }
  })();

  function riempiArgomenti() {
    const nomi = Object.keys(ARG).sort();
    const opz = (v, t) => `<option value="${esc(v)}">${esc(t)}</option>`;
    $("arg-cop").innerHTML = opz(TUTTI_ARG, "tutti gli argomenti insieme") + nomi.map((n) => opz(n, `${n} (${ARG[n].length})`)).join("");
    $("arg-prova").innerHTML = opz(TUTTI_ARG, "tutti gli argomenti insieme") + nomi.map((n) => opz(n, n)).join("") +
      opz(TUTTI, "tutti i segni del dizionario (lento)");
    $("arg-cop").onchange = copertura;
    $("arg-prova").onchange = () => { $("avviso-tutti").hidden = $("arg-prova").value !== TUTTI; };
  }

  function paroleDi(arg, conBase) {
    if (arg === TUTTI) return null;
    let p = arg === TUTTI_ARG ? Object.values(ARG).flat() : (ARG[arg] || []);
    if (conBase && arg !== "base" && arg !== TUTTI_ARG) p = p.concat(ARG.base || []);
    return [...new Set(p)];
  }

  // ---------------------------------------------------------------- sorgenti dei video
  function raccolta(R) {
    if (!R.length) { $("raccolta").innerHTML = '<tr><td colspan="5" class="nota">Cartella degli attori non configurata: Gestione tecnica → Impostazioni → «Cartella degli attori».</td></tr>'; return; }
    $("raccolta").innerHTML = R.map((r) => {
      let stato;
      if (r.principale) stato = "è la base del dizionario della unLIS";
      else if (r.vecchie) stato = '<span class="a-stato s2">da portare nelle cartelle (Gestione tecnica)</span>';
      else if (r.video == null) stato = '<span class="a-stato s1">cartella non trovata</span>';
      else if (!r.copiati) stato = '<span class="a-stato s1">da aggiungere</span>';
      else if (r.copiati < r.video) stato = `<span class="a-stato s2">${num(r.video - r.copiati)} da aggiungere o identici alla base</span>`;
      else stato = '<span class="a-stato s5">tutti nella unLIS</span>';
      return `<tr><td><b>${esc(r.nome)}</b>${r.mostra && r.mostra !== r.nome ? ` <span class="nota">(${esc(r.mostra)})</span>` : ""}` +
        `${r.cartella ? `<br><span class="nota">${esc(r.cartella)}</span>` : ""}</td>` +
        `<td>${esc(r.tipo)}</td><td class="num">${r.video == null ? "–" : num(r.video)}</td>` +
        `<td class="num">${r.principale || r.vecchie ? "" : num(r.copiati || 0)}</td><td>${stato}</td></tr>`;
    }).join("");
  }

  // ---------------------------------------------------------------- 1. mattoni
  function mattoni() {
    const perParola = {}, perFonte = {};
    for (const e of ESEMPI) {
      (perParola[e.gloss] = perParola[e.gloss] || new Set()).add(attore(e.id));
      const f = fonte(e.id);
      perFonte[f] = perFonte[f] || { esempi: 0, parole: new Set() };
      perFonte[f].esempi++; perFonte[f].parole.add(e.gloss);
    }
    const nAtt = new Set(ESEMPI.map((e) => attore(e.id)));
    const cifre = [
      ["Esempi (mattoni)", num(ESEMPI.length)],
      ["Parole", num(Object.keys(perParola).length)],
      ["Parole con 2+ attori", num(Object.values(perParola).filter((s) => s.size > 1).length)],
      ["Attori nella unLIS", num(nAtt.size)],
    ];
    $("cifre").innerHTML = cifre.map(([t, v]) => `<div><b>${v}</b><span>${t}</span></div>`).join("");
    const isto = [0, 0, 0, 0, 0];
    for (const s of Object.values(perParola)) isto[Math.min(5, s.size) - 1]++;
    const max = Math.max(...isto, 1);
    $("istogramma").innerHTML = isto.map((n, i) =>
      `<div class="a-riga"><span>${i === 4 ? "5 o più" : i + 1} ${i ? "attori" : "attore"}</span>` +
      `<div class="a-sbarra"><i style="width:${Math.max(n ? 1.5 : 0, (100 * n) / max)}%" class="c${Math.min(i + 1, 5)}"></i></div><b>${num(n)}</b></div>`).join("");
    $("fonti").innerHTML = Object.entries(perFonte).sort((a, b) => b[1].esempi - a[1].esempi)
      .map(([f, v]) => `<tr><td>${esc(f)}</td><td class="num">${num(v.esempi)}</td><td class="num">${num(v.parole.size)}</td></tr>`).join("");
  }

  // ---------------------------------------------------------------- vocabolario di riconoscimento
  function paroleConAttori(min) {
    const per = {};
    for (const e of ESEMPI) (per[e.gloss] = per[e.gloss] || new Set()).add(attore(e.id));
    return Object.keys(per).filter((g) => per[g].size >= min).sort((a, b) => a.localeCompare(b, "it"));
  }
  function vocabolario() {
    const L = paroleConAttori(+$("voc-min").value);
    $("voc-n").textContent = `${num(L.length)} parole`;
    const att = ARG.riconoscimento;
    $("voc-stato").textContent = att ? `Oggi «riconoscimento» ha ${att.length} parole.` : "L'argomento «riconoscimento» non esiste ancora.";
  }
  $("voc-min").onchange = vocabolario;
  $("voc-crea").onclick = async () => {
    const L = paroleConAttori(+$("voc-min").value);
    if (!L.length) { $("voc-stato").textContent = "Nessuna parola ha abbastanza attori: aggiungine nel dizionario_lis."; return; }
    const r = await fetch(CFG.vocabolario, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nome: "riconoscimento", parole: L }) }).then((x) => x.json()).catch((e) => ({ errore: e.message }));
    if (r.errore) { $("voc-stato").textContent = "Non salvato: " + r.errore; return; }
    ARG.riconoscimento = L;
    riempiArgomenti();
    $("arg-cop").value = "riconoscimento"; copertura();
    $("arg-prova").value = "riconoscimento"; $("base").checked = false;
    $("voc-stato").textContent = `✓ «riconoscimento» salvato con ${r.parole} parole (almeno ${$("voc-min").value} attori). Ora puoi provarlo nel banco di prova qui sotto.`;
  };

  // ---------------------------------------------------------------- 2. copertura
  let daRegistrare = [];
  function copertura() {
    const parole = paroleDi($("arg-cop").value, false) || [];
    const indice = {};
    for (const e of ESEMPI) {
      const k = norm(e.gloss);
      (indice[k] = indice[k] || { gloss: e.gloss, esempi: 0, attori: {} });
      indice[k].esempi++;
      const a = attore(e.id);
      indice[k].attori[a] = (indice[k].attori[a] || 0) + 1;
    }
    const righe = parole.map((p) => {
      const v = indice[norm(p)];
      const n = v ? Object.keys(v.attori).length : 0;
      return { parola: p, esempi: v ? v.esempi : 0, attori: v ? v.attori : {}, n };
    }).sort((a, b) => a.n - b.n || a.parola.localeCompare(b.parola, "it"));
    daRegistrare = righe.filter((r) => r.n < 5).map((r) => r.parola.toLowerCase());
    const stato = (n) => n === 0 ? ["s0", "manca"] : n === 1 ? ["s1", "1 attore"] : n < 5 ? ["s2", n + " attori"] : ["s5", n + " attori"];
    $("copertura").innerHTML = righe.map((r) => {
      const [c, t] = stato(r.n);
      const chips = Object.entries(r.attori).map(([a, k]) => `<span class="a-chip">${esc(a)}${k > 1 ? " ×" + k : ""}</span>`).join("");
      return `<tr><td><b>${esc(r.parola)}</b></td><td><span class="a-stato ${c}">${t}</span></td><td class="num">${r.esempi}</td>` +
        `<td>${chips || '<span class="nota">—</span>'}</td>` +
        `<td><a href="${DIZ_URL}?parola=${encodeURIComponent(r.parola.toLowerCase())}" target="dizionario_lis" rel="noopener" title="Apri nel dizionario_lis per registrare altri attori">📖 registra</a></td></tr>`;
    }).join("") || '<tr><td colspan="5" class="nota">Nessuna parola in questo argomento.</td></tr>';
  }
  $("copia-elenco").onclick = () => {
    navigator.clipboard && navigator.clipboard.writeText(daRegistrare.join("\n"));
    $("copia-elenco").textContent = `✓ Copiate ${daRegistrare.length} parole`;
    setTimeout(() => ($("copia-elenco").textContent = "Copia le parole da registrare"), 2000);
  };

  // ---------------------------------------------------------------- 3. banco di prova
  let worker = null, infoProva = null;
  $("avvia").onclick = () => {
    if (!worker) {
      worker = new Worker(CFG.worker);
      worker.onmessage = messaggio;
      worker.onerror = (e) => { $("stato-prova").textContent = "Errore: " + e.message; fine(); };
    }
    const arg = $("arg-prova").value;
    infoProva = { argomento: arg === TUTTI_ARG ? "tutti gli argomenti" : arg === TUTTI ? "tutti i segni" : arg,
                  base: $("base").checked, soglia: +$("soglia").value };
    $("avvia").disabled = true; $("ferma").disabled = false;
    $("barra").hidden = false; $("barra-in").style.width = "0";
    $("risultati").hidden = true;
    worker.postMessage({ tipo: "avvia", core: CFG.core, dizionario: CFG.dizionario, esempi: USER, attori: ATTORI,
                         parole: paroleDi(arg, $("base").checked), soglia: +$("soglia").value, limite: +$("limite").value || 0 });
  };
  $("ferma").onclick = () => worker && worker.postMessage({ tipo: "ferma" });

  function fine() { $("avvia").disabled = false; $("ferma").disabled = true; }

  function messaggio(ev) {
    const m = ev.data;
    if (m.tipo === "stato") $("stato-prova").textContent = m.testo;
    else if (m.tipo === "errore") { $("stato-prova").textContent = "Errore: " + m.testo; fine(); }
    else if (m.tipo === "inizio") {
      infoProva.esempi = m.segni; infoProva.parole = m.parole;
      $("stato-prova").textContent = m.prove
        ? `${num(m.segni)} esempi di ${num(m.parole)} parole nel confronto; ${num(m.prove)} prove da fare…`
        : `Nessuna prova possibile: fra questi ${num(m.parole)} segni nessuno ha esempi di due attori diversi. Aggiungi attori nel dizionario_lis.`;
      if (!m.prove) { fine(); $("barra").hidden = true; }
    } else if (m.tipo === "avanzamento") {
      $("barra-in").style.width = (100 * m.fatte / m.totale) + "%";
      const u = m.ultime[m.ultime.length - 1];
      $("stato-prova").textContent = `Prova ${m.fatte} di ${m.totale} · ultima: ${u.parola} (${u.attore}) → ` +
        (u.scritti.length ? u.scritti.join(" ") : "niente scritto") + (u.posizione ? `, giusto ${u.posizione}° in lista` : ", giusto non in lista");
    } else if (m.tipo === "fine") {
      fine();
      if (!m.righe.length) return;
      ultime = m.righe;
      mostraRisultati(m.righe, m.secondi, m.fermato);
    }
  }

  function riassunto(R) {
    const n = R.length, primo = R.filter((r) => r.posizione === 1).length, cinque = R.filter((r) => r.posizione).length;
    const giusto = R.filter((r) => r.giusto).length, nulla = R.filter((r) => !r.scritti.length).length;
    const p = R.map((r) => r.punteggio).filter((x) => x != null).sort((a, b) => a - b);
    return { n, primo, cinque, giusto, nulla, mediana: p.length ? p[p.length >> 1] : null };
  }

  function mostraRisultati(R, secondi, fermato) {
    const s = riassunto(R);
    $("risultati").hidden = false;
    $("stato-prova").textContent = `${fermato ? "Prova fermata" : "Prova finita"}: ${R.length} prove in ${secondi} s.`;
    $("cifre-prova").innerHTML = [
      ["Primo in lista", pc(s.primo, s.n), "il segno giusto è stato il più probabile"],
      ["Nei primi 5", pc(s.cinque, s.n), "la persona lo trova tra le proposte"],
      ["Scritto giusto", pc(s.giusto, s.n), "scritto da solo, sotto la soglia"],
      ["Niente scritto", pc(s.nulla, s.n), "nessun segno sotto la soglia"],
    ].map(([t, v, d]) => `<div title="${esc(d)}"><b>${v}</b><span>${t}</span></div>`).join("");
    let lett = `Il punteggio tipico del segno giusto è <b>${s.mediana != null ? s.mediana.toFixed(2).replace(".", ",") : "–"}</b> ` +
      `(soglia usata ${infoProva.soglia.toFixed(2).replace(".", ",")}).`;
    if (s.mediana != null && s.mediana > infoProva.soglia)
      lett += " Con persone nuove il segno giusto resta quasi sempre sopra la soglia: per ora conviene usare le proposte da cliccare, e aggiungere attori.";
    $("lettura").innerHTML = lett;

    const gruppo = (chiave) => {
      const g = {};
      for (const r of R) (g[chiave(r)] = g[chiave(r)] || []).push(r);
      return g;
    };
    const rigaTab = (nome, L) => { const x = riassunto(L); return `<tr><td>${esc(nome)}</td><td class="num">${x.n}</td><td class="num">${pc(x.primo, x.n)}</td><td class="num">${pc(x.cinque, x.n)}</td></tr>`; };
    const perR = gruppo((r) => (r.rimasti >= 3 ? "3 o più" : String(r.rimasti)));
    $("per-rimasti").innerHTML = ["1", "2", "3 o più"].filter((k) => perR[k]).map((k) => rigaTab(k, perR[k])).join("");
    const perA = gruppo((r) => r.attore);
    $("per-attore").innerHTML = Object.keys(perA).sort((a, b) => perA[b].length - perA[a].length).map((k) => rigaTab(k, perA[k])).join("");
    const err = R.filter((r) => r.posizione !== 1);
    $("n-errori").textContent = err.length;
    const f = (x) => (x == null ? "–" : x.toFixed(2).replace(".", ","));
    $("errori").innerHTML = err.map((r) =>
      `<tr><td><b>${esc(r.parola)}</b> <span class="nota">${esc(r.id)}</span></td><td>${esc(r.attore)}</td>` +
      `<td>${esc(r.scritti.join(" ") || r.concorrente || "–")}</td><td class="num">${r.posizione || "oltre 5°"}</td>` +
      `<td class="num">${f(r.punteggio)}</td><td class="num">${f(r.punteggio_conc)}</td></tr>`).join("");

    const voce = { data: new Date().toLocaleString("it-IT"), argomento: infoProva.argomento + (infoProva.base && !/tutti/.test(infoProva.argomento) ? " + base" : ""),
                   esempi: infoProva.esempi, prove: s.n, primo: s.primo, cinque: s.cinque, giusto: s.giusto,
                   mediana: s.mediana, soglia: infoProva.soglia, fermata: !!fermato };
    fetch(CFG.prove, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(voce) })
      .then(storico).catch(() => {});
  }

  function storico() {
    fetch(CFG.prove, { cache: "no-cache" }).then((r) => r.json()).then((L) => {
      if (!L.length) return;
      $("storico").innerHTML = L.slice().reverse().map((v) =>
        `<tr><td>${esc(v.data)}${v.fermata ? " <span class=\"nota\">(fermata)</span>" : ""}</td><td>${esc(v.argomento)}</td>` +
        `<td class="num">${num(v.esempi)}</td><td class="num">${v.prove}</td><td class="num">${pc(v.primo, v.prove)}</td>` +
        `<td class="num">${pc(v.cinque, v.prove)}</td><td class="num">${pc(v.giusto, v.prove)}</td>` +
        `<td class="num">${v.mediana != null ? v.mediana.toFixed(2).replace(".", ",") : "–"}</td></tr>`).join("");
    }).catch(() => {});
  }

  $("csv").onclick = () => {
    if (!ultime) return;
    const testa = ["esempio", "parola", "attore", "esempi_rimasti", "scritto", "giusto", "posizione_giusto", "punteggio_giusto", "concorrente", "punteggio_concorrente"];
    const cella = (v) => { v = v == null ? "" : String(v); return /[;"\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; };
    const righe = ultime.map((r) => [r.id, r.parola, r.attore, r.rimasti, r.scritti.join(" "), r.giusto ? "si" : "no", r.posizione || "",
      r.punteggio != null ? String(r.punteggio).replace(".", ",") : "", r.concorrente || "", r.punteggio_conc != null ? String(r.punteggio_conc).replace(".", ",") : ""].map(cella).join(";"));
    const blob = new Blob(["﻿" + testa.join(";") + "\n" + righe.join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "banco_di_prova_unlis.csv"; a.click();
  };
})();
