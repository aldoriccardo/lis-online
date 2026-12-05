/* gestione.js - pagina /gestione */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var esc = function (s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  };
  var num = function (v) { return v == null ? '<span class="g-vuoto">–</span>' : Number(v).toLocaleString("it-IT"); };

  var STATO = null, scelte = new Set(), aperte = new Set();
  var prossima = 0, idLavoro = null, timerLavoro = null;

  function api(url, dati) {
    var opz = dati === undefined ? {} : {
      method: "POST", body: JSON.stringify(dati),
      headers: { "Content-Type": "application/json", "X-Gestione": "1" }
    };
    return fetch(url, opz).then(function (r) {
      if (r.status === 401) { location.reload(); return new Promise(function () {}); }   // password scaduta
      return r.json().catch(function () { return { errore: "risposta non valida (HTTP " + r.status + ")" }; })
        .then(function (d) { if (!r.ok && d && !d.errore) d.errore = "HTTP " + r.status; return d; });
    });
  }

  // ------------------------------------------------------------------ stato e tabella lingue
  function carica() {
    return api("/gestione/api/stato").then(function (s) {
      STATO = s;
      var p = $("#stato-db");
      if (s.errore_db) { p.className = "g-pillola no"; p.textContent = "⛔ Database non disponibile"; p.title = s.errore_db; }
      else { p.className = "g-pillola ok"; p.textContent = "● Database collegato"; p.title = ""; }
      disegnaRighe();
      riempiImpostazioni(s.impostazioni);
      disegnaDove(s.dove_cerco);
      $("#gruppo-unlis").hidden = $("#operazioni-unlis").hidden = !s.unlis;
      if (s.lavoro && !idLavoro) { idLavoro = s.lavoro.id; prossima = 0; $("#registro").innerHTML = ""; seguiLavoro(); }
    });
  }

  function cella(v, cartella) {
    if (v == null) return '<span class="g-vuoto" title="' + esc(cartella || "cartella non indicata") + '">–</span>';
    return '<span title="' + esc(cartella) + '">' + num(v) + "</span>";
  }

  function disegnaRighe() {
    var html = STATO.lingue.map(function (l) {
      var db;
      if (l.db_esiste === null) db = '<span class="g-err">?</span>';
      else if (!l.db_esiste) db = '<span class="g-no">da creare</span>';
      else if (l.errore) db = '<span class="g-err" title="' + esc(l.errore) + '">' + esc(l.database) + " ⚠</span>";
      else db = '<span class="g-ok">' + esc(l.database) + "</span> <small>" + num(l.segni) + " segni · " + num(l.lemmi) + " lemmi</small>";
      var bk = l.backup_esiste ? '<span title="' + esc(l.backup) + '">' + esc(l.backup_data) + "</span>" : '<span class="g-vuoto">nessuno</span>';
      var sigla = l.nome.split(" – ")[0], nome = l.nome.split(" – ").slice(1).join(" – ");
      var r = '<tr data-codice="' + l.codice + '"' + (scelte.has(l.codice) ? ' class="scelta"' : "") + ">" +
        '<td><input type="checkbox" class="sel" value="' + l.codice + '"' + (scelte.has(l.codice) ? " checked" : "") +
        ' aria-label="Scegli ' + esc(l.nome) + '"></td>' +
        '<td class="g-lingua">' + esc(sigla) + "<small>" + esc(nome) + "</small></td>" +
        "<td>" + db + "</td>" +
        '<td class="num">' + cella(l.video, l.cartella_video) + "</td>" +
        '<td class="num">' + cella(l.json, l.cartella_json) + "</td>" +
        '<td class="num">' + cella(l.vrma, l.cartella_vrma) + "</td>" +
        "<td>" + bk + "</td>" +
        '<td><button type="button" class="g-espandi" aria-expanded="' + aperte.has(l.codice) + '">' +
        (aperte.has(l.codice) ? "▾ chiudi" : "▸ tabelle") + "</button></td></tr>";
      if (aperte.has(l.codice)) r += '<tr class="g-dettaglio" data-dettaglio="' + l.codice + '"><td colspan="8">' +
        '<div class="g-tab-elenco">Caricamento delle tabelle…</div>' +
        '<div class="g-percorsi">Video: ' + esc(l.cartella_video || "(non indicata: vedi Impostazioni)") +
        "<br>JSON: " + esc(l.cartella_json) + "<br>.vrma: " + esc(l.cartella_vrma) + "<br>Backup: " + esc(l.backup) +
        "</div></td></tr>";
      return r;
    }).join("");
    $("#righe").innerHTML = html;
    aperte.forEach(caricaTabelle);
    aggiornaScelte();
  }

  function caricaTabelle(codice) {
    var riga = $('[data-dettaglio="' + codice + '"] .g-tab-elenco');
    if (!riga) return;
    var l = STATO.lingue.filter(function (x) { return x.codice === codice; })[0];
    if (!l.db_esiste) { riga.innerHTML = '<span class="g-nota">Il database non esiste ancora: usa «Crea il database» o «Carica il dizionario dai video».</span>'; return; }
    api("/gestione/api/tabelle/" + codice).then(function (d) {
      if (d.errore) { riga.innerHTML = '<span class="g-err">' + esc(d.errore) + "</span>"; return; }
      riga.innerHTML = "<b>Database «" + esc(d.database) + "»</b>: " + d.tabelle.map(function (t) {
        return '<span class="g-tab-chip ' + (t.tipo === "vista" ? "vista" : "") + '" title="' + esc(t.errore || t.tipo) + '">' +
          esc(t.nome) + (t.tipo === "vista" ? " <i>vista</i>" : " <b>" + num(t.righe) + "</b>") + "</span>";
      }).join("");
    });
  }

  $("#righe").addEventListener("change", function (e) {
    if (!e.target.classList.contains("sel")) return;
    e.target.checked ? scelte.add(e.target.value) : scelte.delete(e.target.value);
    e.target.closest("tr").classList.toggle("scelta", e.target.checked);
    aggiornaScelte();
  });
  $("#righe").addEventListener("click", function (e) {
    var b = e.target.closest(".g-espandi");
    if (!b) return;
    var c = b.closest("tr").dataset.codice;
    aperte.has(c) ? aperte.delete(c) : aperte.add(c);
    disegnaRighe();
  });
  $("#sel-tutte").addEventListener("change", function (e) { scegli(e.target.checked ? "tutte" : "nessuna"); });
  $$("[data-scegli]").forEach(function (b) { b.addEventListener("click", function () { scegli(b.dataset.scegli); }); });
  $("#aggiorna").addEventListener("click", function () { $("#aggiorna").textContent = "↻ aggiorno…"; carica().then(function () { $("#aggiorna").textContent = "↻ aggiorna"; }); });

  function scegli(modo) {
    scelte.clear();
    STATO.lingue.forEach(function (l) {
      if (modo === "tutte" || (modo === "con-db" && l.db_esiste)) scelte.add(l.codice);
    });
    disegnaRighe();
  }

  function aggiornaScelte() {
    var el = STATO ? STATO.lingue.filter(function (l) { return scelte.has(l.codice); }) : [];
    $("#scelte").textContent = el.length ? el.map(function (l) { return l.codice.toUpperCase(); }).join(", ") : "nessuna";
    $("#sel-tutte").checked = STATO && el.length === STATO.lingue.length;
    $("#sel-tutte").indeterminate = el.length > 0 && STATO && el.length < STATO.lingue.length;
  }

  // ------------------------------------------------------------------ operazioni
  $$(".g-op-btn").forEach(function (b) {
    b.addEventListener("click", function () { avvia(b.dataset.op); });
  });

  function avvia(op) {
    var info = window.OPERAZIONI[op];
    var lingue = Array.from(scelte);
    if (op.indexOf("unlis") !== 0 && op.indexOf("sposta") !== 0 && !lingue.length) { alert("Scegli prima almeno una lingua con le caselle (punto 1)."); return; }
    var dati = { operazione: op, lingue: lingue, opzioni: { rigenera: $("#opz-rigenera").checked } };
    var nomi = lingue.map(function (c) { return c.toUpperCase(); }).join(", ");
    var parti = function () {
      api("/gestione/api/avvia", dati).then(function (r) {
        if (r.errore) { alert("Non posso iniziare:\n\n" + r.errore); return; }
        idLavoro = r.id; prossima = 0; $("#registro").innerHTML = "";
        seguiLavoro();
        $("#lavoro").scrollIntoView({ behavior: "smooth", block: "start" });
      });
    };
    if (info.pericolo) {
      $("#conf-titolo").textContent = "⚠ " + info.titolo + ": " + nomi;
      $("#conf-testo").textContent = info.descrizione;
      $("#conf-si").value = ""; $("#conf-ok").disabled = true;
      var d = $("#conferma");
      d.returnValue = "";
      d.showModal();
      $("#conf-si").focus();
      d.onclose = function () {
        if (d.returnValue === "ok" && $("#conf-si").value.trim().toUpperCase() === "SI") { dati.conferma = "SI"; parti(); }
      };
    } else if (confirm(info.titolo + (nomi ? "\nLingue: " + nomi : "") + "\n\nVuoi iniziare?")) {
      parti();
    }
  }
  $("#conf-si").addEventListener("input", function () {
    $("#conf-ok").disabled = $("#conf-si").value.trim().toUpperCase() !== "SI";
  });

  // ------------------------------------------------------------------ lavoro in corso e registro
  function classe(r) {
    if (/^(#{3}|={5})/.test(r)) return "t";
    if (/^!!!|Traceback|Error|ERRORE/.test(r)) return "e";
    if (/^> /.test(r)) return "c";
    return "";
  }

  function seguiLavoro() {
    clearTimeout(timerLavoro);
    api("/gestione/api/lavoro?da=" + prossima).then(function (l) {
      if (!l || l.errore) return;
      var reg = $("#registro");
      if (l.righe.length) {
        var frammento = document.createDocumentFragment();
        l.righe.forEach(function (r) {
          var s = document.createElement("span");
          var c = classe(r);
          if (c) s.className = c;
          s.textContent = r + "\n";
          frammento.appendChild(s);
        });
        reg.appendChild(frammento);
        while (reg.childNodes.length > 5000) reg.removeChild(reg.firstChild);
        if ($("#segui").checked) reg.scrollTop = reg.scrollHeight;
      }
      prossima = l.prossima;
      $("#file-registro").textContent = "Registro completo salvato in: " + l.registro;
      var box = $("#lavoro");
      box.hidden = false;
      box.className = "g-lavoro " + (l.stato === "in corso" ? "in-corso" : l.stato);
      var icona = { "in corso": "", finito: "✓ ", errori: "⚠ ", fermato: "■ " }[l.stato];
      $("#lav-titolo").textContent = icona + l.titolo + (l.lingue.length ? " — " + l.lingue.map(function (x) { return x.toUpperCase(); }).join(", ") : "");
      $("#lav-passo").textContent = l.stato === "in corso"
        ? "Passo " + l.passo + " di " + l.passi + ": " + l.titolo_passo
        : (l.stato === "finito" ? "Finito senza errori." : l.stato === "fermato" ? "Fermato." : l.errori + " passi con errori: leggi il registro.");
      var s = l.secondi;
      $("#lav-tempo").textContent = (s >= 3600 ? Math.floor(s / 3600) + "h " : "") + Math.floor(s % 3600 / 60) + "m " + (s % 60) + "s";
      $("#lav-barra").style.width = Math.round(100 * (l.stato === "in corso" ? Math.max(0, l.passo - 1) : l.passi) / l.passi) + "%";
      $$(".g-op-btn").forEach(function (b) { b.disabled = l.stato === "in corso"; });
      if (l.stato === "in corso") timerLavoro = setTimeout(seguiLavoro, 1000);
      else carica();   // aggiorna i numeri della tabella
    }).catch(function () { timerLavoro = setTimeout(seguiLavoro, 3000); });
  }

  $("#lav-ferma").addEventListener("click", function () {
    if (confirm("Fermare il lavoro in corso?\nI file già pronti restano; rilanciando si riparte da dove era arrivato.")) {
      api("/gestione/api/ferma", {});
    }
  });

  // ------------------------------------------------------------------ dove cerco i video
  function disegnaDove(d) {
    if (!d) return;
    var h = "";
    if (d.fonte === "configDizionario.py")
      h += '<p>Elenco degli attori: <b>configDizionario.py</b> <span class="g-nota">(' + esc(d.file_config) + ')</span>. Dopo averlo cambiato, riavvia l\'app.</p>';
    else
      h += '<p class="g-nota">Non c\'è configDizionario.py: sono attori tutte le sottocartelle della cartella degli attori.</p>';
    if (d.errore_config) h += '<p class="g-err"><b>configDizionario.py ha un errore:</b> ' + esc(d.errore_config) + '</p>';
    if (!d.radice) h += '<p class="g-err"><b>Nessuna cartella degli attori.</b></p>';
    else if (!d.radice_esiste) h += '<p class="g-err"><b>La cartella degli attori non esiste:</b> ' + esc(d.radice) + '</p>';
    else h += '<p>Cartella degli attori: <code>' + esc(d.radice) + '</code> — <b>' + d.attori.length + ' attori</b>, ' +
      num(d.attori.reduce(function (a, x) { return a + (x.video || 0); }, 0)) + ' video.</p>';
    h += '<table class="g-tabella"><thead><tr><th>Attore</th><th>Nota (solo per te)</th><th>Cartella dei suoi video</th><th>Mano</th><th>Consenso</th><th class="num">Video</th></tr></thead><tbody>' +
      d.attori.map(function (a) {
        var i = a.info || {};
        var cart = a.esiste === false ? '<span class="g-err">NON ESISTE: ' + esc(a.cartella) + '</span>' : '<code>' + esc(a.cartella) + '</code>';
        return '<tr><td><b>' + esc(a.nome) + '</b></td><td>' + esc(i.nota || "") + '</td><td>' + cart + '</td><td>' + esc(i.mano || "?") + '</td><td>' +
          esc(i.consenso || "") + '</td><td class="num">' + num(a.video) + '</td></tr>';
      }).join("") + '</tbody></table>';
    h += '<p>Libreria base (da cui sono nati i JSON della LIS, non è un attore): ' +
      (d.base ? '<code>' + esc(d.base) + '</code> ' + (d.base_esiste ? '— ' + num(d.base_video) + ' video' : '<span class="g-err">— NON TROVATA</span>') : '<span class="g-no">non indicata</span>') + '</p>';
    h += '<p class="g-nota">In ogni cartella: un video per parola con il nome della parola (<code>grazie.mp4</code>, seconda versione <code>grazie_2.mp4</code>). ' +
      'Per togliere un attore cancella la sua riga (o la sua cartella): al prossimo «Aggiungi i nuovi attori» sparisce anche dalla unLIS. ' +
      'Le copie per la unLIS stanno in <code>' + esc(d.attori_video) + '</code> e <code>' + esc(d.attori_json) + '</code>.</p>';
    ["radice_attori", "libreria_base"].forEach(function (k) {
      var inp = $('#impostazioni [name="' + k + '"]');
      if (!inp) return;
      inp.disabled = d.fonte === "configDizionario.py";
      inp.title = inp.disabled ? "Si cambia in configDizionario.py" : "";
    });
    $("#dove-corpo").innerHTML = h;
    $("#dove-corpo").className = "";
  }

  // ------------------------------------------------------------------ impostazioni
  var CAMPI = ["json", "originali", "rig", "mysqlbin", "backup", "python", "cloudflared", "processi", "forme_unlis",
    "dizionario_lis", "radice_attori", "libreria_base", "attori_video", "attori_json"];
  function riempiImpostazioni(imp) {
    if (document.activeElement && document.activeElement.closest("#impostazioni")) return;   // non sovrascrivere mentre scrivi
    CAMPI.forEach(function (k) { var i = $('#impostazioni [name="' + k + '"]'); if (i) i.value = imp[k]; });

    $("#campi-video").innerHTML = STATO.lingue.map(function (l) {
      var v = imp.video[l.codice] || "";
      return '<label>' + esc(l.nome) + ' <input data-video="' + l.codice + '" value="' + esc(v) + '"' +
        (v ? "" : ' class="manca" placeholder="(nessuna: la lingua viene saltata)"') + "></label>";
    }).join("");
  }
  $("#salva").addEventListener("click", function () {
    var d = { video: {} };
    CAMPI.forEach(function (k) { d[k] = $('#impostazioni [name="' + k + '"]').value; });
    $$("[data-video]").forEach(function (i) { d.video[i.dataset.video] = i.value; });

    api("/gestione/api/impostazioni", d).then(function (r) {
      $("#salvato").textContent = r.errore ? "Errore: " + r.errore : "✓ Salvate alle " + new Date().toLocaleTimeString("it-IT");

      document.activeElement.blur();
      carica();
    });
  });

  carica();
})();
