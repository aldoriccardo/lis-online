// tastiera.js - tastiera sullo schermo per le lingue con un alfabeto diverso (russo, arabo, ...).
//
// Funziona sia nella pagina del computer (/lis) sia in quella del telefono (/mobile):
//  - quando in "Scrivo / parlo in" si sceglie una lingua che ha una tastiera qui sotto (TASTIERE),
//    la tastiera si apre da sola sotto la casella del testo;
//  - si chiude con ✕ e si riapre con il pulsante ⌨ accanto al microfono;
//  - sul computer, mentre e' aperta, anche i tasti della tastiera vera scrivono nella lingua scelta
//    (stessa posizione dei tasti delle tastiere russe, arabe, ecc.);
//  - sul telefono, mentre e' aperta, la tastiera del telefono non compare (si usa questa).
//
// AGGIUNGERE UNA LINGUA: aggiungere un blocco in TASTIERE con lo stesso codice usato
// in profili/lingue_parlate.json (es. "el" greco, "he" ebraico). Basta questo file.
//   nome:        nome mostrato sulla tastiera
//   righe:       tre righe di tasti, separati da spazi (i tasti seguono la posizione
//                Q W E R T Y U I O P [ ]  /  A S D F G H J K L ; '  /  Z X C V B N M , . /
//                della tastiera del computer); "ё|Backquote" = tasto ё sul tasto ` del computer,
//                "ґ|" = tasto solo sullo schermo
//   maiuscole:   true se la lingua ha le maiuscole (il tasto ⇧ le scrive)
//   shift:       oppure tre righe di tasti diversi per il tasto ⇧ (es. arabo: vocali brevi)
//   posizionale: false se i tasti NON seguono la tastiera del computer (es. giapponese)
//   simboli:     (facoltativo) tre righe per il tasto 123
//   spazio:      testo sulla barra spaziatrice
(function () {
  'use strict';

  const TASTIERE = {
    ru: {
      nome: 'Русский', spazio: 'Пробел', maiuscole: true,
      righe: ['й ц у к е н г ш щ з х ъ',
              'ф ы в а п р о л д ж э',
              'я ч с м и т ь б ю ё|Backquote']
    },
    uk: {
      nome: 'Українська', spazio: 'Пробіл', maiuscole: true,
      righe: ['й ц у к е н г ш щ з х ї',
              'ф і в а п р о л д ж є',
              'я ч с м и т ь б ю ґ| ʼ|Backquote']
    },
    ar: {
      nome: 'العربية', spazio: 'مسافة',
      righe: ['ض ص ث ق ف غ ع ه خ ح ج د',
              'ش س ي ب ل ا ت ن م ك ط',
              'ئ ء ؤ ر لا ى ة و ز ظ'],
      shift: ['َ ً ُ ٌ لإ إ ‘ ÷ × ؛ < >',
              'ِ ٍ ] [ لأ أ ـ ، / : "',
              '~ ْ } { لآ آ ’ , . ؟'],
      simboli: ['1 2 3 4 5 6 7 8 9 0',
                '١ ٢ ٣ ٤ ٥ ٦ ٧ ٨ ٩ ٠',
                '. ، ؟ ! ؛ : ( ) - ّ']
    },
    ur: {
      nome: 'اردو', spazio: 'وقفہ', posizionale: false,
      righe: ['ط ص ھ د ٹ پ ت ب ج ح',
              'م و ر ن ل ہ ا ک ی',
              'ق ف ے س ش غ ع'],
      shift: ['ظ ض ذ ڈ ث ّ ۃ ـ چ خ',
              'ژ ز ڑ ں ۂ ء آ گ ي',
              'ۓ ئ ؤ ٔ ، ۔ ؟'],
      simboli: ['1 2 3 4 5 6 7 8 9 0',
                '۱ ۲ ۳ ۴ ۵ ۶ ۷ ۸ ۹ ۰',
                '۔ ، ؟ ! ؛ : ( ) -']
    },
    el: {
      nome: 'Ελληνικά', spazio: 'Διάστημα', maiuscole: true,
      righe: ['΄ ς ε ρ τ υ θ ι ο π',
              'α σ δ φ γ η ξ κ λ',
              'ζ χ ψ ω β ν μ'],
      // tasto "΄": accento sulla vocale scritta dopo
      morti: { '΄': 'αά εέ ηή ιί οό υύ ωώ ΑΆ ΕΈ ΗΉ ΙΊ ΟΌ ΥΎ ΩΏ' }
    },
    he: {
      nome: 'עברית', spazio: 'רווח',
      righe: ['/ \' ק ר א ט ו ן ם פ',
              'ש ד ג כ ע י ח ל ך ף',
              'ז ס ב ה נ מ צ ת ץ']
    },
    ko: {
      nome: '한국어', spazio: '스페이스', coreano: true,
      righe: ['ㅂ ㅈ ㄷ ㄱ ㅅ ㅛ ㅕ ㅑ ㅐ ㅔ',
              'ㅁ ㄴ ㅇ ㄹ ㅎ ㅗ ㅓ ㅏ ㅣ',
              'ㅋ ㅌ ㅊ ㅍ ㅠ ㅜ ㅡ'],
      shift: ['ㅃ ㅉ ㄸ ㄲ ㅆ ㅛ ㅕ ㅑ ㅒ ㅖ',
              'ㅁ ㄴ ㅇ ㄹ ㅎ ㅗ ㅓ ㅏ ㅣ',
              'ㅋ ㅌ ㅊ ㅍ ㅠ ㅜ ㅡ']
    },
    ja: {
      nome: '日本語 (かな)', spazio: 'スペース', posizionale: false, giapponese: true, shiftFisso: true,
      etichettaShift: 'カナ',
      righe: ['あ か さ た な は ま や ら わ',
              'い き し ち に ひ み ゆ り を',
              'う く す つ ぬ ふ む よ る ん',
              'え け せ て ね へ め 、 れ ー',
              'お こ そ と の ほ も 。 ろ ？']
    }
    // cinese (zh, zh-TW, zh-HK): servono migliaia di caratteri, una tastiera a tasti non basta.
  };
  window.TASTIERE_LIS = TASTIERE;     // per aggiungere lingue anche da un altro file

  const SIMBOLI = ['1 2 3 4 5 6 7 8 9 0',
                   '- / : ; ( ) « » " \'',
                   '. , ? ! @ % & * +'];
  // posizione dei tasti sulla tastiera del computer
  const CODICI = [
    ['KeyQ', 'KeyW', 'KeyE', 'KeyR', 'KeyT', 'KeyY', 'KeyU', 'KeyI', 'KeyO', 'KeyP', 'BracketLeft', 'BracketRight'],
    ['KeyA', 'KeyS', 'KeyD', 'KeyF', 'KeyG', 'KeyH', 'KeyJ', 'KeyK', 'KeyL', 'Semicolon', 'Quote'],
    ['KeyZ', 'KeyX', 'KeyC', 'KeyV', 'KeyB', 'KeyN', 'KeyM', 'Comma', 'Period', 'Slash']
  ];

  const $ = id => document.getElementById(id);
  const testo = $('testo');
  if (!testo) return;
  const TELEFONO = !!$('app') || matchMedia('(pointer: coarse)').matches;

  // ------------------------------------------------------------ stile
  const css = document.createElement('style');
  css.textContent = `
  #tastiera{margin-top:8px;background:#e9edf0;border:1px solid var(--line,#d9dde3);border-radius:12px;padding:6px;
    user-select:none;-webkit-user-select:none;touch-action:manipulation;font-family:system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans","Noto Sans Arabic","Noto Sans JP","Noto Sans KR",sans-serif}
  #tastiera[hidden]{display:none}
  #tastiera .tv-testa{display:flex;align-items:center;gap:8px;font-size:13px;color:var(--muted,#6b7280);padding:0 2px 6px}
  #tastiera .tv-testa b{color:var(--ink,#1f2933)}
  #tastiera .tv-testa span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  #tastiera .tv-riga{display:flex;gap:4px;margin-top:4px;justify-content:center}
  #tastiera button{flex:1 1 0;min-width:0;height:42px;padding:0;margin:0;border:none;border-radius:7px;background:#fff;
    color:var(--ink,#1f2933);font:inherit;font-size:20px;line-height:1;box-shadow:0 1px 0 rgba(0,0,0,.18);cursor:pointer}
  #tastiera button:active,#tastiera button.premuto{background:var(--acc2,#e3f1f2)}
  #tastiera button.sp{background:#d3d9de;font-size:15px}
  #tastiera button.sp[aria-pressed=true]{background:var(--acc,#1f6f78);color:#fff}
  #tastiera button.lungo{flex-grow:4;font-size:14px}
  #tastiera button.medio{flex-grow:1.6}
  #tastiera button.invio{background:var(--acc,#1f6f78);color:#fff}
  #tastiera button.chiudi{flex:none;width:34px;height:30px;font-size:16px;background:#d3d9de}
  #tastiera.giapponese button{height:36px;font-size:18px}
  #tastiera button.morto{background:#fff3c4}
  .riga #btn_tastiera{width:48px;height:48px;border-radius:50%;border:none;background:var(--acc2,#e3f1f2);color:var(--acc,#1f6f78);font-size:22px;flex:none;padding:0}
  #btn_tastiera[hidden]{display:none}
  #btn_tastiera[aria-pressed=true]{background:var(--acc,#1f6f78);color:#fff;border-color:var(--acc,#1f6f78)}
  @media (min-width:700px){#tastiera button{height:46px}}`;
  document.head.append(css);

  // ------------------------------------------------------------ pannello e pulsante ⌨
  const pannello = document.createElement('div');
  pannello.id = 'tastiera';
  pannello.hidden = true;
  pannello.dir = 'ltr';
  pannello.setAttribute('role', 'group');
  (testo.closest('.riga') || testo).after(pannello);

  const btn = document.createElement('button');
  btn.id = 'btn_tastiera';
  btn.type = 'button';
  btn.hidden = true;
  btn.textContent = TELEFONO && $('app') ? '⌨' : '⌨ Tastiera';
  btn.title = 'Tastiera sullo schermo';
  btn.setAttribute('aria-pressed', 'false');
  const mic = $('mic');
  if (mic) mic.after(btn); else testo.after(btn);

  // ------------------------------------------------------------ stato
  let codice = null;        // lingua di scrittura attuale (es. "ru")
  let T = null;             // tastiera attuale
  let strato = 'base';      // base | shift | simboli
  let morto = null;         // tasto "morto" in attesa (accento greco)
  let coreanoFine = -1;     // posizione dopo l'ultima lettera coreana scritta (per comporre le sillabe)

  const tasti = r => r.trim().split(/\s+/);
  const etichetta = c => /^\p{M}/u.test(c) ? '◌' + c : c;     // vocali brevi arabe ecc.

  function cercaTastiera(c) {
    if (!c) return null;
    c = c.toLowerCase();
    const k = Object.keys(TASTIERE).find(x => x.toLowerCase() === c) ||
              Object.keys(TASTIERE).find(x => x.toLowerCase() === c.split('-')[0]);
    return k ? TASTIERE[k] : null;
  }

  // la lingua scelta in "Scrivo / parlo in": computer = pulsante premuto, telefono = sigla in alto
  function linguaScritta() {
    const p = $('parlo'); if (!p) return null;
    const b = p.querySelector('.pl[aria-pressed="true"]');
    if (b) return b.dataset.codice;
    if (p.querySelector('button')) return null;
    return p.textContent.trim() || null;
  }

  // ------------------------------------------------------------ disegno
  function righeDi(s) {
    if (s === 'simboli') return T.simboli || SIMBOLI;
    if (s === 'shift' && T.shift) return T.shift;
    if (s === 'shift' && T.giapponese) return T.righe.map(r => katakana(r));
    if (s === 'shift' && T.maiuscole) return T.righe.map(r => r.split(' ').map(k => {
      const [c, cod] = k.split('|'); return c.toUpperCase() + (cod !== undefined ? '|' + cod : '');
    }).join(' '));
    return T.righe;
  }

  function disegna() {
    pannello.classList.toggle('giapponese', !!T.giapponese);
    pannello.setAttribute('aria-label', 'Tastiera ' + T.nome);
    const fisica = !TELEFONO && T.posizionale !== false;
    let h = `<div class="tv-testa"><span><b>⌨ ${esc(T.nome)}</b>${fisica ? ' · puoi usare anche la tastiera del computer' : ''}</span>
      <button type="button" class="chiudi" data-az="chiudi" title="Chiudi la tastiera" aria-label="Chiudi la tastiera">✕</button></div>`;
    for (const r of righeDi(strato)) {
      h += '<div class="tv-riga">' + tasti(r).map(k => {
        const c = k.split('|')[0];
        const cls = T.morti && T.morti[c] ? ' class="morto"' : '';
        return `<button type="button" data-c="${esc(c)}"${cls}>${esc(etichetta(c))}</button>`;
      }).join('') + '</div>';
    }
    const haShift = T.shift || T.maiuscole || T.giapponese;
    h += '<div class="tv-riga">' +
      (haShift && strato !== 'simboli'
        ? `<button type="button" class="sp medio" data-az="shift" aria-pressed="${strato === 'shift'}" title="Maiuscole / altri segni">${esc(T.etichettaShift || '⇧')}</button>` : '') +
      `<button type="button" class="sp medio" data-az="simboli" title="Numeri e segni">${strato === 'simboli' ? esc(tasti(T.righe[0]).slice(0, 3).map(k => k.split('|')[0]).join('')) : '123'}</button>` +
      (T.giapponese ? '<button type="button" class="sp medio" data-az="dakuten" title="゛ ゜ e lettere piccole">゛゜小</button>' : '') +
      `<button type="button" class="sp lungo" data-c=" ">${esc(T.spazio || ' ')}</button>` +
      '<button type="button" class="sp medio" data-az="canc" title="Cancella" aria-label="Cancella">⌫</button>' +
      '<button type="button" class="sp medio invio" data-az="invio" title="Traduci e segna" aria-label="Traduci e segna">↵</button>' +
      '</div>';
    pannello.innerHTML = h;
  }

  function esc(s) { return String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]); }

  // ------------------------------------------------------------ scrittura nella casella
  function scrivi(s) {
    let a = testo.selectionStart ?? testo.value.length, b = testo.selectionEnd ?? a;
    if (morto) {                                     // accento in attesa
      const m = (T.morti[morto] || '').split(' ').find(p => p[0] === s);
      s = m ? m[1] : morto + s;
      morto = null;
    }
    if (T && T.coreano && a === b && a > 0 && a === coreanoFine && /^[ㄱ-ㅣ]$/.test(s)) {
      const unito = componiCoreano(testo.value[a - 1], s);
      if (unito) { a -= 1; s = unito; }
    }
    testo.setRangeText(s, a, b, 'end');
    coreanoFine = (T && T.coreano && /[ㄱ-ㅣ가-힣]$/.test(s)) ? testo.selectionStart : -1;
    avvisaCambio();
  }

  function cancella() {
    let a = testo.selectionStart ?? testo.value.length, b = testo.selectionEnd ?? a;
    if (a === b) { if (a === 0) return; a -= 1; }
    testo.setRangeText('', a, b, 'end');
    morto = null; coreanoFine = -1;
    avvisaCambio();
  }

  // le altre parti della pagina ascoltano "input" (es. la casella che si allarga sul telefono)
  function avvisaCambio() {
    testo.dispatchEvent(new Event('input', { bubbles: true }));
    if (!TELEFONO || document.activeElement === testo) testo.focus({ preventScroll: true });
  }

  function premi(c) {
    if (T.morti && T.morti[c] && !morto) { morto = c; return; }
    scrivi(c);
    if (strato === 'shift' && !T.shiftFisso && c !== ' ') { strato = 'base'; disegna(); }
  }

  // ------------------------------------------------------------ giapponese: ゛゜ e lettere piccole
  const GIRI = ['かが', 'きぎ', 'くぐ', 'けげ', 'こご', 'さざ', 'しじ', 'すず', 'せぜ', 'そぞ', 'ただ', 'ちぢ', 'つっづ',
    'てで', 'とど', 'はばぱ', 'ひびぴ', 'ふぶぷ', 'へべぺ', 'ほぼぽ', 'あぁ', 'いぃ', 'うぅゔ', 'えぇ', 'おぉ', 'やゃ',
    'ゆゅ', 'よょ', 'わゎ'];
  function katakana(s) { return s.replace(/[ぁ-ゖ]/g, c => String.fromCharCode(c.charCodeAt(0) + 0x60)); }
  function hiragana(s) { return s.replace(/[ァ-ヶ]/g, c => String.fromCharCode(c.charCodeAt(0) - 0x60)); }
  function dakuten() {
    const a = testo.selectionStart; if (!a || a !== testo.selectionEnd) return;
    const p = testo.value[a - 1], h = hiragana(p);
    const g = GIRI.find(x => x.includes(h)); if (!g) return;
    let n = g[(g.indexOf(h) + 1) % g.length];
    if (p !== h) n = katakana(n);
    testo.setRangeText(n, a - 1, a, 'end');
    avvisaCambio();
  }

  // ------------------------------------------------------------ coreano: le lettere si uniscono in sillabe
  const CHO = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ';
  const JUNG = 'ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ';
  const JONG = ['', 'ㄱ', 'ㄲ', 'ㄳ', 'ㄴ', 'ㄵ', 'ㄶ', 'ㄷ', 'ㄹ', 'ㄺ', 'ㄻ', 'ㄼ', 'ㄽ', 'ㄾ', 'ㄿ', 'ㅀ', 'ㅁ', 'ㅂ', 'ㅄ', 'ㅅ', 'ㅆ', 'ㅇ', 'ㅈ', 'ㅊ', 'ㅋ', 'ㅌ', 'ㅍ', 'ㅎ'];
  const V2 = { 'ㅗㅏ': 'ㅘ', 'ㅗㅐ': 'ㅙ', 'ㅗㅣ': 'ㅚ', 'ㅜㅓ': 'ㅝ', 'ㅜㅔ': 'ㅞ', 'ㅜㅣ': 'ㅟ', 'ㅡㅣ': 'ㅢ' };
  const F2 = { 'ㄱㅅ': 'ㄳ', 'ㄴㅈ': 'ㄵ', 'ㄴㅎ': 'ㄶ', 'ㄹㄱ': 'ㄺ', 'ㄹㅁ': 'ㄻ', 'ㄹㅂ': 'ㄼ', 'ㄹㅅ': 'ㄽ', 'ㄹㅌ': 'ㄾ', 'ㄹㅍ': 'ㄿ', 'ㄹㅎ': 'ㅀ', 'ㅂㅅ': 'ㅄ' };
  const sillaba = (c, v, f) => String.fromCharCode(0xAC00 + (c * 21 + v) * 28 + f);
  function componiCoreano(p, j) {
    const vocale = JUNG.includes(j);
    const n = p.charCodeAt(0) - 0xAC00;
    if (n >= 0 && n < 11172) {                                   // p e' gia' una sillaba
      const c = Math.floor(n / 588), v = Math.floor((n % 588) / 28), f = n % 28;
      if (!vocale) {
        if (f === 0 && JONG.includes(j)) return sillaba(c, v, JONG.indexOf(j));
        const f2 = F2[JONG[f] + j];
        return f2 ? sillaba(c, v, JONG.indexOf(f2)) : null;
      }
      if (f === 0) { const v2 = V2[JUNG[v] + j]; return v2 ? sillaba(c, JUNG.indexOf(v2), 0) : null; }
      // la consonante finale passa alla sillaba nuova: 각 + ㅏ = 가가
      const doppia = Object.entries(F2).find(([, x]) => x === JONG[f]);
      if (doppia) return sillaba(c, v, JONG.indexOf(doppia[0][0])) + sillaba(CHO.indexOf(doppia[0][1]), JUNG.indexOf(j), 0);
      if (!CHO.includes(JONG[f])) return null;
      return sillaba(c, v, 0) + sillaba(CHO.indexOf(JONG[f]), JUNG.indexOf(j), 0);
    }
    if (vocale && CHO.includes(p)) return sillaba(CHO.indexOf(p), JUNG.indexOf(j), 0);
    if (vocale && V2[p + j]) return V2[p + j];
    return null;
  }

  // ------------------------------------------------------------ comandi
  let ripeti = null;
  pannello.addEventListener('pointerdown', e => {
    const b = e.target.closest('button'); if (!b) return;
    e.preventDefault();                                  // la casella resta attiva (e la tastiera del telefono non si apre)
    b.classList.add('premuto'); setTimeout(() => b.classList.remove('premuto'), 120);
    const az = b.dataset.az;
    if (az === 'chiudi') { chiudi(true); return; }
    if (az === 'shift') { strato = strato === 'shift' ? 'base' : 'shift'; disegna(); return; }
    if (az === 'simboli') { strato = strato === 'simboli' ? 'base' : 'simboli'; disegna(); return; }
    if (az === 'dakuten') { dakuten(); return; }
    if (az === 'invio') { const v = $('vai'); if (v) v.click(); return; }
    if (az === 'canc') {
      cancella();
      clearInterval(ripeti);
      const inizio = Date.now();
      ripeti = setInterval(() => { if (Date.now() - inizio > 450) cancella(); }, 70);   // tenendo premuto cancella di continuo
      return;
    }
    if (b.dataset.c !== undefined) premi(b.dataset.c);
  });
  const ferma = () => { clearInterval(ripeti); ripeti = null; };
  ['pointerup', 'pointercancel'].forEach(n => document.addEventListener(n, ferma));
  pannello.addEventListener('pointerleave', ferma);
  pannello.addEventListener('click', e => e.preventDefault());

  // computer: i tasti veri scrivono nella lingua scelta (stessa posizione delle tastiere di quel paese)
  testo.addEventListener('keydown', e => {
    if (pannello.hidden || !T || T.posizionale === false || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    const maiusc = e.shiftKey !== (e.getModifierState && e.getModifierState('CapsLock'));
    const usaShift = T.shift ? e.shiftKey : (T.maiuscole ? maiusc : false);
    const righe = righeDi(usaShift ? 'shift' : 'base');
    for (let i = 0; i < 3; i++) {
      const ks = tasti(righe[i]);
      for (let j = 0; j < ks.length; j++) {
        const [c, cod] = ks[j].split('|');
        const codTasto = cod !== undefined ? cod : CODICI[i][j];
        if (codTasto && codTasto === e.code) { e.preventDefault(); premi(c); return; }
      }
    }
  });
  testo.addEventListener('pointerdown', () => { coreanoFine = -1; });

  // ------------------------------------------------------------ aprire e chiudere
  function apri() {
    if (!T) return;
    strato = 'base'; morto = null; coreanoFine = -1;
    disegna();
    pannello.hidden = false;
    btn.setAttribute('aria-pressed', 'true');
    if (TELEFONO) testo.setAttribute('inputmode', 'none');    // niente tastiera del telefono
    try { localStorage.removeItem('tastiera_chiusa'); } catch (e) {}
  }
  function chiudi(dallUtente) {
    pannello.hidden = true;
    btn.setAttribute('aria-pressed', 'false');
    testo.removeAttribute('inputmode');
    if (dallUtente) {
      try { localStorage.setItem('tastiera_chiusa', codice || ''); } catch (e) {}
      if (TELEFONO) testo.blur();
    }
  }
  btn.addEventListener('click', () => {
    if (pannello.hidden) { apri(); testo.focus({ preventScroll: true }); } else chiudi(true);
  });

  // telefono: dopo "Segna" la tastiera si abbassa per vedere l'avatar; toccando la casella torna
  let abbassata = false;
  if (TELEFONO && $('app')) {
    const vai = $('vai');
    if (vai) vai.addEventListener('click', () => { if (!pannello.hidden) { pannello.hidden = true; abbassata = true; btn.setAttribute('aria-pressed', 'false'); } });
    testo.addEventListener('focus', () => { if (abbassata && T) { abbassata = false; pannello.hidden = false; btn.setAttribute('aria-pressed', 'true'); } });
  }

  // ------------------------------------------------------------ cambio di lingua
  let primaVolta = true;
  function controllaLingua() {
    const c = linguaScritta();
    if (!c || c === codice) return;
    codice = c;
    T = cercaTastiera(c);
    abbassata = false;
    btn.hidden = !T;
    if (!T) { chiudi(false); primaVolta = false; return; }
    let chiusa = null;
    try { chiusa = localStorage.getItem('tastiera_chiusa'); } catch (e) {}
    // all'apertura della pagina resta chiusa se l'utente l'aveva chiusa; scegliendo la lingua si apre sempre
    if (primaVolta && chiusa && chiusa.toLowerCase() === c.toLowerCase()) chiudi(false); else apri();
    primaVolta = false;
  }
  const parlo = $('parlo');
  if (parlo) new MutationObserver(controllaLingua)
    .observe(parlo, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['aria-pressed'] });
  controllaLingua();
})();
