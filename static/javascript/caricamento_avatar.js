/* caricamento_avatar.js
 * Mostra una clessidra che si rovescia sopra l'avatar finche' l'avatar (e le lingue) si caricano,
 * con sotto "Caricamento avatar (linda.vrm)…" o il nome dell'avatar scelto.
 *
 * Non serve modificare traduzione_lis.js: questo script legge il messaggio che quello scrive
 * nel riquadro #stato ("Caricamento avatar linda.vrm…") e:
 *   - mostra la clessidra con il nome dell'avatar quando il messaggio parla di caricamento;
 *   - la toglie quando il messaggio cambia (avatar pronto).
 * Si attiva anche quando si sceglie un altro avatar, se traduzione_lis.js scrive di nuovo il messaggio.
 *
 * La clessidra resta finche' l'avatar COMPARE davvero: lo script conta quanti oggetti la scheda
 * grafica (WebGL) disegna nel riquadro #stage a ogni fotogramma. Lo sfondo da solo e' 1-2 oggetti;
 * quando l'avatar e' sullo schermo diventano molti di piu' (corpo, vestiti, capelli, occhi...).
 */
(function () {
  'use strict';

  /* ---------- contatore dei disegni WebGL sul canvas #stage ----------
     Va installato SUBITO, prima che three.js crei il contesto grafico. */
  var disegni = { fotogramma: 0, ultimi: [] };
  (function () {
    var originale = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (tipo) {
      var ctx = originale.apply(this, arguments);
      if (ctx && this.id === 'stage' && /webgl/i.test(String(tipo)) && !ctx.__contaDisegni) {
        ctx.__contaDisegni = true;
        ['drawElements', 'drawArrays', 'drawElementsInstanced', 'drawArraysInstanced'].forEach(function (nome) {
          if (typeof ctx[nome] === 'function') {
            var f = ctx[nome];
            ctx[nome] = function () { disegni.fotogramma++; return f.apply(this, arguments); };
          }
        });
      }
      return ctx;
    };
    function giro() {
      disegni.ultimi.push(disegni.fotogramma);
      if (disegni.ultimi.length > 10) { disegni.ultimi.shift(); }
      disegni.fotogramma = 0;
      requestAnimationFrame(giro);
    }
    requestAnimationFrame(giro);
  })();

  var MASSIMO_MS = 60000;            // sicurezza: dopo 60 secondi la clessidra sparisce comunque
  var OGGETTI_AVATAR = 3;            // oggetti in piu' rispetto al solo sfondo = avatar visibile
  var ATTESA_SENZA_SEGNALI_MS = 2500; // cambio avatar senza differenza visibile: attesa dopo il messaggio
  var RE_AVATAR = /caricamento\s+(?:dell['’]\s*)?avatar\s*\(?\s*([^\s)…]+?)\s*\)?\s*(?:…|\.\.\.)?\s*$/i;
  var RE_CARICA = /caricament|loading|download/i;

  function nomeDaUrl(url) {
    if (!url) { return ''; }
    try { return decodeURIComponent(url.split('?')[0].split('/').pop()); } catch (e) { return ''; }
  }

  function avvia() {
    var canvas = document.getElementById('stage');
    var stato = document.getElementById('stato');
    if (!canvas) { return; }

    var contenitore = canvas.parentElement;
    if (window.getComputedStyle(contenitore).position === 'static') {
      contenitore.style.position = 'relative';
    }

    // la schermata di caricamento
    var box = document.createElement('div');
    box.className = 'caricamento-avatar';
    box.setAttribute('role', 'status');
    box.setAttribute('aria-live', 'polite');
    box.innerHTML =
      '<svg class="caricamento-avatar__clessidra" viewBox="0 0 64 64" aria-hidden="true">' +
        '<path d="M14 6h36M14 58h36" fill="none" stroke="currentColor" stroke-width="5" stroke-linecap="round"/>' +
        '<path d="M18 6c0 14 10 20 14 26-4 6-14 12-14 26M46 6c0 14-10 20-14 26 4 6 14 12 14 26" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linejoin="round"/>' +
        '<path class="caricamento-avatar__sabbia-su" d="M22 12h20c-1 6-5 10-10 15-5-5-9-9-10-15z" fill="currentColor" opacity="0.85"/>' +
        '<path class="caricamento-avatar__filo" d="M32 30v16" stroke="currentColor" stroke-width="2" stroke-dasharray="2 3"/>' +
        '<path class="caricamento-avatar__sabbia-giu" d="M21 53c2-6 6-9 11-11 5 2 9 5 11 11z" fill="currentColor" opacity="0.85"/>' +
      '</svg>' +
      '<p class="caricamento-avatar__testo">Caricamento avatar <span class="caricamento-avatar__nome"></span>…</p>' +
      '<p class="caricamento-avatar__dettaglio"></p>';
    contenitore.appendChild(box);

    var elNome = box.querySelector('.caricamento-avatar__nome');
    var elDettaglio = box.querySelector('.caricamento-avatar__dettaglio');
    var timer = null;

    // la schermata copre esattamente il riquadro dell'avatar
    function posiziona() {
      box.style.top = canvas.offsetTop + 'px';
      box.style.left = canvas.offsetLeft + 'px';
      box.style.width = canvas.offsetWidth + 'px';
      box.style.height = Math.max(canvas.offsetHeight, 220) + 'px';
    }

    var minimo = Infinity;            // meno oggetti disegnati da quando c'e' la clessidra (solo sfondo)
    var messaggioFinito = 0;          // quando il messaggio di caricamento e' finito (ms)
    var inAttesa = false;

    function mostra(nome, dettaglio) {
      if (nome) { elNome.textContent = '(' + nome + ')'; }
      elDettaglio.textContent = dettaglio || '';
      posiziona();
      if (box.hidden || box.classList.contains('sparisce')) { minimo = Infinity; }
      box.hidden = false;
      box.classList.remove('sparisce');
      inAttesa = true;
      messaggioFinito = 0;
      clearTimeout(timer);
      timer = setTimeout(nascondi, MASSIMO_MS);
    }

    // a ogni fotogramma: l'avatar e' comparso?
    function sorveglia() {
      if (inAttesa && !box.hidden) {
        var u = disegni.ultimi;
        var ora = u.length ? u[u.length - 1] : 0;
        if (u.length) { minimo = Math.min(minimo, ora); }
        var stabile = u.length >= 5 && u.slice(-5).every(function (n) { return n >= minimo + OGGETTI_AVATAR; });
        var scaduto = messaggioFinito && (Date.now() - messaggioFinito) > ATTESA_SENZA_SEGNALI_MS;
        if (stabile) {
          nascondi();                   // l'avatar e' disegnato sullo schermo
        } else if (scaduto && minimo !== Infinity && ora > 0 && ora >= minimo) {
          nascondi();                   // cambio avatar con lo stesso numero di oggetti: si chiude dopo l'attesa
        }
      }
      requestAnimationFrame(sorveglia);
    }
    requestAnimationFrame(sorveglia);

    function nascondi() {
      inAttesa = false;
      clearTimeout(timer);
      box.classList.add('sparisce');
      setTimeout(function () {
        if (box.classList.contains('sparisce')) { box.hidden = true; }
      }, 380);
    }

    // all'apertura della pagina l'avatar comincia subito a caricarsi
    var predefinito = nomeDaUrl(window.CONFIG_APP && window.CONFIG_APP.urlAvatarPredefinito);
    mostra(predefinito, '');

    // segue i messaggi di traduzione_lis.js nel riquadro #stato
    var visto = false;                          // e' gia' comparso un messaggio di caricamento
    function messaggioInCorso() {
      var t = (stato ? stato.textContent : '').trim();
      return RE_CARICA.test(t.split(/\n+/).pop() || '');
    }
    function controlla() {
      var testo = (stato ? stato.textContent : '').trim();
      var righe = testo.split(/\n+/).map(function (r) { return r.trim(); }).filter(Boolean);
      var ultima = righe.length ? righe[righe.length - 1] : '';
      var m = ultima.match(RE_AVATAR);
      if (m) {
        visto = true;
        mostra(m[1], '');
      } else if (ultima && RE_CARICA.test(ultima) && !box.hidden) {
        visto = true;
        mostra('', ultima);                     // es. "Caricamento lingue…": resta la clessidra
      } else if (!box.hidden && (ultima || visto) && !messaggioFinito) {
        messaggioFinito = Date.now();           // il caricamento e' finito: ora si aspetta che l'avatar compaia
      }
    }
    if (stato) {
      new MutationObserver(controlla).observe(stato, { childList: true, characterData: true, subtree: true });
      controlla();
    }

    window.addEventListener('resize', function () { if (!box.hidden) { posiziona(); } });

    // per chi modifica traduzione_lis.js: si puo' anche comandare a mano
    window.caricamentoAvatar = { mostra: mostra, nascondi: nascondi };
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', avvia);
  } else {
    avvia();
  }
})();
