/* condividi.js - pagina /condividi: tunnel Cloudflare, indirizzo, QR code e invito */
(function () {
  "use strict";
  var $ = function (s) { return document.querySelector(s); };
  var TESTO = "Ciao!\nTi invito a provare il nostro traduttore dall'italiano alla Lingua dei Segni Italiana (LIS): " +
    "scrivi o detta una frase e un avatar 3D la segna.\n\nApri questo indirizzo (meglio con Chrome o Edge):\n{indirizzo}\n\n" +
    "Il collegamento è attivo per un tempo limitato. Fammi sapere cosa ne pensi!";
  var url = null, timer = null, qrPronto = null;

  function api(indirizzo, dati) {
    var o = dati === undefined ? {} : { method: "POST", body: JSON.stringify(dati),
      headers: { "Content-Type": "application/json", "X-Gestione": "1" } };
    return fetch(indirizzo, o).then(function (r) {
      if (r.status === 401) { location.reload(); return new Promise(function () {}); }   // password scaduta
      return r.json();
    });
  }

  // ---------------------------------------------------------------- stato
  function mostra(d) {
    var box = $("#box");
    box.dataset.stato = d.stato;
    $("#avvia").hidden = d.stato !== "spento";
    $("#ferma").hidden = d.stato === "spento";
    $("#avvia").disabled = false;
    if (d.stato === "spento") {
      $("#titolo").textContent = "Il sito non è online";
      $("#sotto").textContent = "Solo tu lo vedi, su questo PC.";
    } else if (d.stato === "avvio") {
      $("#titolo").textContent = "Sto creando l'indirizzo…";
      $("#sotto").textContent = "Di solito bastano 5-15 secondi (" + d.secondi + " s).";
    } else {
      var m = Math.floor(d.secondi / 60);
      $("#titolo").textContent = "Il sito è online";
      $("#sotto").textContent = "Chi ha l'indirizzo può aprirlo ora" + (m ? " · acceso da " + (m >= 60 ? Math.floor(m / 60) + " h " : "") + (m % 60) + " min" : "") + ".";
    }
    var err = $("#errore");
    err.hidden = !d.errore;
    err.textContent = d.errore ? "⚠ " + d.errore : "";
    var est = $("#esterno");
    est.hidden = !(d.stato === "spento" && d.esterno);
    if (d.esterno) { $("#esterno-url").textContent = d.esterno; $("#esterno-url").href = d.esterno; }

    var nuovo = d.url || (d.stato === "spento" ? d.esterno : null);
    $("#box-attori").hidden = !(nuovo && d.dizionario);
    if (nuovo && d.dizionario) {
      $("#url-attori").value = nuovo + "/dizionario/";
      $("#nota-attori").innerHTML = d.password_attori
        ? "Apre il <b>Dizionario</b>: chi ha la password può guardare le parole e registrare i suoi segni. " +
          "Manda la password <b>a parte</b> (per esempio a voce o con un altro messaggio), non insieme all'indirizzo."
        : "⚠ Nessuna password: il Dizionario resta chiuso. Scrivi DIZIONARIO_PASSWORD = \"...\" in flask_app\\config.py.";
    }
    $("#online").hidden = !nuovo;
    if (nuovo && nuovo !== url) { url = nuovo; riempi(); }
    if (!nuovo) url = null;

    clearTimeout(timer);
    timer = setTimeout(aggiorna, d.stato === "avvio" ? 1000 : 5000);
  }
  function aggiorna() { api("/condividi/api/stato").then(mostra).catch(function () { timer = setTimeout(aggiorna, 5000); }); }

  $("#avvia").addEventListener("click", function () {
    $("#avvia").disabled = true;
    api("/condividi/api/avvia", {}).then(mostra);
  });
  $("#ferma").addEventListener("click", function () {
    if (!confirm("Spegnere il sito online?\nChi ha l'indirizzo non potrà più aprirlo.")) return;
    api("/condividi/api/ferma", {}).then(mostra);
  });

  // ---------------------------------------------------------------- indirizzo, QR, invito
  function riempi() {
    $("#url").value = url;
    $("#apri").href = url;
    disegnaQR();
    aggiornaInvio();
  }

  function caricaQR() {
    if (!qrPronto) qrPronto = new Promise(function (ok, ko) {
      var s = document.createElement("script");
      s.src = "https://cdn.jsdelivr.net/npm/qrcode-generator@1.4.4/qrcode.min.js";
      s.onload = ok; s.onerror = ko;
      document.head.appendChild(s);
    });
    return qrPronto;
  }
  function disegnaQR() {
    caricaQR().then(function () {
      var q = window.qrcode(0, "M");
      q.addData(url); q.make();
      $("#qr").innerHTML = "";
      var img = new Image();
      img.alt = "QR code di " + url;
      img.src = q.createDataURL(8, 2);
      $("#qr").appendChild(img);
    }).catch(function () {
      $("#qr").innerHTML = '<span class="g-nota" style="padding:10px;text-align:center">QR code non disponibile (serve internet)</span>';
    });
  }
  $("#scarica-qr").addEventListener("click", function () {
    var img = $("#qr img");
    if (!img) return;
    var c = document.createElement("canvas");
    c.width = c.height = 600;
    var x = c.getContext("2d");
    x.imageSmoothingEnabled = false;
    x.fillStyle = "#fff"; x.fillRect(0, 0, 600, 600);
    x.drawImage(img, 0, 0, 600, 600);
    var a = document.createElement("a");
    a.download = "qr_sito_lis.png"; a.href = c.toDataURL("image/png"); a.click();
  });

  function leggiTesto() {
    try { return localStorage.getItem("invito_lis") || TESTO; } catch (e) { return TESTO; }
  }
  $("#invito").value = leggiTesto();
  $("#invito").addEventListener("input", function () {
    try { localStorage.setItem("invito_lis", $("#invito").value); } catch (e) {}
    aggiornaInvio();
  });
  $("#ripristina").addEventListener("click", function () {
    $("#invito").value = TESTO;
    try { localStorage.removeItem("invito_lis"); } catch (e) {}
    aggiornaInvio();
  });
  function messaggio() { return $("#invito").value.split("{indirizzo}").join(url || ""); }
  function aggiornaInvio() {
    var m = messaggio();
    $("#email").href = "mailto:?subject=" + encodeURIComponent("Prova il traduttore in Lingua dei Segni") + "&body=" + encodeURIComponent(m);
    $("#whatsapp").href = "https://wa.me/?text=" + encodeURIComponent(m);
  }

  function copia(testo, bottone) {
    var fatto = function () { var t = bottone.textContent; bottone.textContent = "✓ Copiato"; setTimeout(function () { bottone.textContent = t; }, 1500); };
    if (navigator.clipboard) navigator.clipboard.writeText(testo).then(fatto, function () { vecchio(); });
    else vecchio();
    function vecchio() {
      var t = document.createElement("textarea"); t.value = testo; document.body.appendChild(t); t.select();
      try { document.execCommand("copy"); fatto(); } catch (e) {} document.body.removeChild(t);
    }
  }
  $("#copia-attori").addEventListener("click", function () { copia($("#url-attori").value, $("#copia-attori")); });
  $("#copia-url").addEventListener("click", function () { copia(url, $("#copia-url")); });
  $("#copia-invito").addEventListener("click", function () { copia(messaggio(), $("#copia-invito")); });

  aggiorna();
})();
