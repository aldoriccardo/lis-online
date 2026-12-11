// lis_mobile.js - versione per telefono del traduttore frase -> lingua dei segni.
// Riusa gli stessi moduli della pagina /lis (scena, avatar, retargeting, traduzione) e gli stessi /api.
// Prima apertura: scelta avatar -> scelta lingue. Poi: avatar al centro, frase o microfono in basso.
//
// Ponte con l'app Android (WebView): se esiste window.AndroidLIS
//   - il microfono lo gestisce Android:   AndroidLIS.ascolta(voce)   (es. "it-IT")
//   - Android rimanda il testo con:        window.lisMobile.testoDettato(testo, finale)
//   - la pagina avvisa quando e' pronta:   AndroidLIS.pronta()
// Comandi utili anche da Android:          window.lisMobile.segna("Domani vado al mare")
//
// Prototipo App Inventor (WebViewer): la pagina scrive nel WebViewString  "ASCOLTA|it-IT"
//   App Inventor (evento WebViewStringChange) avvia lo SpeechRecognizer e poi chiama
//   WebViewer.RunJavaScript("window.lisMobile.testoDettato(\"...\", true)")
//
// Le scelte (avatar, lingue) si salvano nel telefono (localStorage) e anche nell'indirizzo
// (?avatar=...&m_segni=...): cosi' funzionano anche nei WebView che non conservano localStorage.
import { RTL, scegliLingua, crea } from '../i18n.js';
import { scene, camera, renderer, timer, resize } from './scena3d.js';
import { caricaAvatarInScena } from './avatar.js';
import { inviaRichiestaTraduci, mostraGliss } from './servizio_traduzione.js';
import { gestisciAvatarRetargeting } from './retargeting_avatar.js';
import { MAPPATURA_SEGNI } from './lingue_ui.js';

const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const stato = x => { $('stato').textContent = x || ''; };
const QP = new URLSearchParams(location.search);
const leggi = k => { if (QP.has(k)) return QP.get(k); try { return localStorage.getItem(k); } catch (e) { return null; } };
const scrivi = (k, v) => { QP.set(k, v); try { localStorage.setItem(k, v); } catch (e) {} };
const ANDROID = window.AndroidLIS || null;
const AI = window.AppInventor || null;          // WebViewer di App Inventor

// ---------------------------------------------------------------- testi
const UI = scegliLingua(window.CONFIG_APP.linguaInterfaccia);
const t = crea(UI);
document.documentElement.lang = UI;
document.documentElement.dir = RTL.includes(UI) ? 'rtl' : 'ltr';
const M = {   // testi solo della versione per telefono (le altre lingue usano l'inglese)
  it: { avatar: 'Scegli il tuo avatar', segni: 'Lingua dei segni', parlo: 'Scrivo e parlo in', vel: 'Velocità',
        avanti: 'Avanti', indietro: 'Indietro', inizia: 'Inizia', segna: 'Segna', ripeti: '↻ Ripeti',
        scrivi: 'Scrivi una frase', nondisp: 'non disponibile', no_mic: 'Microfono non disponibile in questo browser.',
        no_mic_http: 'Il microfono nel browser funziona solo con https: usa la tastiera, oppure l\'app.' },
  en: { avatar: 'Choose your avatar', segni: 'Sign language', parlo: 'I write and speak in', vel: 'Speed',
        avanti: 'Next', indietro: 'Back', inizia: 'Start', segna: 'Sign', ripeti: '↻ Repeat',
        scrivi: 'Type a sentence', nondisp: 'not available', no_mic: 'Microphone not available in this browser.',
        no_mic_http: 'The browser microphone needs https: use the keyboard, or the app.' }
};
const m = k => (M[UI] || M.en)[k] ?? M.it[k];
$('t_avatar').textContent = m('avatar'); $('t_segni').textContent = m('segni');
$('t_parlo').textContent = m('parlo'); $('t_vel').textContent = m('vel');
$('indietro').textContent = m('indietro'); $('vai').textContent = m('segna');
$('ripeti').textContent = m('ripeti'); $('testo').placeholder = m('scrivi');

let AVATAR = null;           // avatar caricato (null finche' non e' in scena)
let timerAvviso = null;
function avvisa(testo) {
  $('avviso').textContent = testo; $('avviso').hidden = false;
  clearTimeout(timerAvviso); timerAvviso = setTimeout(() => { $('avviso').hidden = true; }, 6000);
}

// sfondo: lo stesso scelto nella pagina del computer (se c'e')
$('palco').style.backgroundImage = `url('/static/sfondi/${leggi('sfondo_scelto') || 'sfondo.png'}')`;

// ---------------------------------------------------------------- dati dal server
const [A, L] = await Promise.all([
  fetch('/api/avatar').then(r => r.json()).catch(() => ({ avatar: [] })),
  fetch('/api/lingue').then(r => r.json()).catch(() => ({ segni: [], parlate: [] }))
]);
const AVATARS = (A.avatar || []).filter(a => a.file);
const SEGNI = L.segni || [], PARLATE = L.parlate || [];

let scelta = {
  avatar: [leggi('avatar'), A.predefinito].find(x => x && AVATARS.some(a => a.file === x)) || (AVATARS[0] || {}).file,
  parlo: [leggi('parlo'), 'it'].find(x => x && PARLATE.some(p => p.codice === x)) || (PARLATE[0] || {}).codice,
  segni: null,
  vel: parseFloat(leggi('m_vel')) || 1
};
scelta.segni = [leggi('m_segni'), MAPPATURA_SEGNI[scelta.parlo], 'lis']
  .find(x => x && SEGNI.some(l => l.codice === x && l.abilitata !== false)) || 'lis';
$('vel').value = scelta.vel;

// ---------------------------------------------------------------- configurazione (2 passi)
let passo = 1;
function disegnaConfig() {
  $('avatars').innerHTML = AVATARS.map(a => `
    <button class="av" data-file="${esc(a.file)}" aria-pressed="${a.file === scelta.avatar}">
      ${a.immagine ? `<img src="${esc(a.immagine)}" alt="">` : `<span class="foto">${esc(a.nome.slice(0, 1).toUpperCase())}</span>`}
      <span>${esc(a.nome)}</span></button>`).join('');
  $('segni').innerHTML = SEGNI.map(l => {
    const off = l.abilitata === false || l.disponibile === false;
    return `<button class="voce" data-codice="${esc(l.codice)}" aria-pressed="${l.codice === scelta.segni}" ${off ? 'disabled' : ''}>
      ${l.bandiera ? `<img src="${esc(l.bandiera)}" alt="">` : ''}<b>${esc(l.sigla)}</b><span>${esc(l.nome)}</span>
      ${off ? `<small>${esc(m('nondisp'))}</small>` : ''}</button>`;
  }).join('');
  $('parlate').innerHTML = PARLATE.map(p => `
    <button class="voce" data-codice="${esc(p.codice)}" aria-pressed="${p.codice === scelta.parlo}" ${p.rtl ? 'dir="rtl"' : ''}>
      ${p.bandiera ? `<img src="${esc(p.bandiera)}" alt="">` : ''}<span>${esc(p.nome)}</span></button>`).join('');
  $('passo1').hidden = passo !== 1; $('passo2').hidden = passo !== 2;
  $('indietro').hidden = passo === 1;
  $('avanti').textContent = passo === 1 ? m('avanti') : m('inizia');
}
function apriConfig(p = 1) { passo = p; disegnaConfig(); $('config').hidden = false; }

$('avatars').onclick = e => {
  const b = e.target.closest('.av'); if (!b) return;
  scelta.avatar = b.dataset.file; disegnaConfig();
};
$('segni').onclick = e => {
  const b = e.target.closest('.voce'); if (!b || b.disabled) return;
  scelta.segni = b.dataset.codice; disegnaConfig();
};
$('parlate').onclick = e => {
  const b = e.target.closest('.voce'); if (!b) return;
  scelta.parlo = b.dataset.codice; disegnaConfig();
};
$('indietro').onclick = () => { passo = 1; disegnaConfig(); };
$('avanti').onclick = () => {
  if (passo === 1) { passo = 2; disegnaConfig(); return; }
  const cambiaAvatar = scelta.avatar !== AVATAR;
  scrivi('avatar', scelta.avatar); scrivi('parlo', scelta.parlo); scrivi('m_segni', scelta.segni);
  scrivi('m_vel', $('vel').value); scrivi('m_configurato', '1');
  if (cambiaAvatar) {                                    // l'avatar si cambia ricaricando la pagina
    location.replace(location.pathname + '?' + QP.toString()); return;
  }
  history.replaceState(null, '', location.pathname + '?' + QP.toString());
  $('config').hidden = true;
  applicaLingue();
};
$('impostazioni').onclick = () => apriConfig(1);
$('cambia').onclick = () => apriConfig(2);

if (!leggi('m_configurato')) {           // prima apertura: si sceglie e poi si ricarica con l'avatar giusto
  apriConfig(1);
  await new Promise(() => {});            // il resto parte dopo il ricaricamento
}

// ---------------------------------------------------------------- lingue in uso
let LINGUA = null, VOCE = 'it-IT';
function applicaLingue() {
  LINGUA = SEGNI.find(l => l.codice === scelta.segni) || SEGNI[0];
  const p = PARLATE.find(x => x.codice === scelta.parlo) || {};
  VOCE = p.voce || 'it-IT';
  $('sigla').textContent = LINGUA ? LINGUA.sigla : '–';
  $('parlo').textContent = (scelta.parlo || '').toUpperCase();
  $('testo').dir = p.rtl ? 'rtl' : 'auto';
  if (LINGUA && LINGUA.disponibile === false) avvisa(`${LINGUA.sigla}: ${LINGUA.motivo || m('nondisp')}`);
  $('chips').innerHTML = ''; $('glosse').value = '';
}
applicaLingue();

// ---------------------------------------------------------------- avatar
AVATAR = scelta.avatar;
const AVATAR_INFO = AVATARS.find(a => a.file === AVATAR) || null;
stato(t('car_avatar', { nome: AVATAR || '' }));
resize();
const avatarData = await caricaAvatarInScena('/avatar/' + encodeURIComponent(AVATAR), AVATAR, AVATAR_INFO);
const avatarManager = gestisciAvatarRetargeting(avatarData.vrm, avatarData.mixer, avatarData.idle, avatarData.loader);

renderer.setAnimationLoop(() => {
  timer.update();
  avatarManager.tickAnimazione(timer.getDelta(), renderer, scene, camera);
});

// ---------------------------------------------------------------- traduzione e segni
function cartellaDi(r, codice) {
  return r.cartella_vrma ?? (codice === 'lis' ? '' : `${codice}/`);
}

let versione = 0;
async function traduci() {
  const testo = $('testo').value.trim(); if (!testo || !LINGUA) return;
  $('testo').blur();                                   // chiude la tastiera: si vede l'avatar
  const mia = ++versione;
  stato('…');
  try {
    const r = await inviaRichiestaTraduci(testo, LINGUA.codice, scelta.parlo);
    if (mia !== versione) return;
    if (r.errore || r.errore_traduzione) {
      $('chips').innerHTML = '';
      stato(r.errore || t('trad_errore', { motore: r.motore, errore: r.errore_traduzione }));
      return;
    }
    mostraGliss(r, $('chips'), $('glosse'), t, esc, false, stato);
    if (ANDROID && ANDROID.glosse) ANDROID.glosse(r.glosse || '');
    if (LINGUA.disponibile === false) return;            // solo glosse, niente animazioni
    await avatarManager.esegui(r.sequenza, cartellaDi(r, LINGUA.codice), $('chips'), stato, t);
  } catch (e) {
    if (mia === versione) stato(t('errore', { e }));
  }
}
$('vai').onclick = traduci;
$('testo').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); traduci(); } });
$('testo').addEventListener('input', () => {               // la casella cresce fino a 3 righe
  $('testo').style.height = 'auto'; $('testo').style.height = Math.min(96, $('testo').scrollHeight) + 'px';
});
$('ripeti').onclick = () => {
  const u = avatarManager.getUltima();
  if (u) avatarManager.esegui(u.sequenza, u.cartella, u.box, stato, t);
};
// la velocita' cambia subito anche fuori dalla configurazione
$('vel').oninput = () => scrivi('m_vel', $('vel').value);

// ---------------------------------------------------------------- microfono
// Ascolto continuo: un click accende, un altro click spegne.
// Ogni frase finita va in coda e l'avatar la segna appena ha finito la precedente.
let micAttivo = false;
function micStato(on) { micAttivo = on; $('mic').classList.toggle('on', on); $('mic').textContent = on ? '■' : '🎤'; }

const MAX_CODA = 3;              // frasi in attesa al massimo: le piu' vecchie si saltano
const coda = [];
let inRecita = false;
function accoda(testo) {
  testo = (testo || '').trim(); if (!testo) return;
  coda.push(testo);
  while (coda.length > MAX_CODA) coda.shift();
  if (!inRecita) recitaCoda();
}
async function recitaCoda() {
  inRecita = true;
  try {
    while (coda.length) {
      $('testo').value = coda.shift();
      await traduci();             // traduci aspetta che l'avatar abbia finito di segnare
    }
  } finally { inRecita = false; }
}

let riascolta = () => {};        // come riaccendere l'ascolto (dipende da browser / app)

if (AI && AI.setWebViewString) {
  // prototipo App Inventor: il microfono lo apre lo SpeechRecognizer di App Inventor
  riascolta = () => AI.setWebViewString('ASCOLTA|' + VOCE + '|' + Date.now());   // Date.now(): ogni richiesta e' diversa
  $('mic').onclick = () => {
    if (micAttivo) { micStato(false); return; }
    micStato(true); riascolta();
  };
} else if (ANDROID && ANDROID.ascolta) {
  // nell'app: riconoscimento vocale di Android
  riascolta = () => ANDROID.ascolta(VOCE);
  $('mic').onclick = () => {
    if (micAttivo) { if (ANDROID.ferma) ANDROID.ferma(); micStato(false); return; }
    micStato(true); riascolta();
  };
} else {
  // nel browser: riconoscimento vocale di Chrome (solo con https o localhost)
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR || !window.isSecureContext) {
    $('mic').onclick = () => avvisa(!window.isSecureContext ? m('no_mic_http') : m('no_mic'));
  } else {
    let rec = null, errori = 0, attesa = null;
    const avvia = () => {
      if (!micAttivo) return;
      rec = new SR(); rec.lang = VOCE; rec.interimResults = true; rec.continuous = true;
      rec.onresult = e => {
        let parziale = '';
        for (let i = e.resultIndex; i < e.results.length; i++) {
          const x = e.results[i];
          if (x.isFinal) { errori = 0; accoda(x[0].transcript); }
          else parziale += x[0].transcript;
        }
        if (parziale && !inRecita) $('testo').value = parziale;   // mostra cosa sta sentendo
      };
      rec.onerror = e => {
        if (e.error === 'not-allowed' || e.error === 'service-not-allowed' || e.error === 'audio-capture') {
          micStato(false); stato(t('microfono', { e: e.error })); return;
        }
        if (e.error !== 'no-speech' && e.error !== 'aborted') errori++;   // silenzio: non e' un errore
        if (errori >= 5) { micStato(false); stato(t('microfono', { e: e.error })); }
      };
      // Chrome (soprattutto Android) chiude l'ascolto da solo dopo un po': se il pulsante e' acceso, si riapre
      rec.onend = () => {
        rec = null;
        if (micAttivo) { clearTimeout(attesa); attesa = setTimeout(avvia, 250); }
      };
      try { rec.start(); } catch (e) { clearTimeout(attesa); attesa = setTimeout(avvia, 500); }
    };
    $('mic').onclick = () => {
      if (micAttivo) {
        micStato(false); clearTimeout(attesa);
        if (rec) { try { rec.stop(); } catch (e) {} }
        return;
      }
      errori = 0; micStato(true); avvia();
    };
  }
}

// ---------------------------------------------------------------- comandi per l'app Android
window.lisMobile = {
  segna: testo => { $('testo').value = testo; return traduci(); },
  testoDettato: (testo, finale = true) => {
    if (!finale) { if (!inRecita) $('testo').value = testo; return; }
    accoda(testo);
    if (micAttivo) setTimeout(() => { if (micAttivo) riascolta(); }, 300);   // resta in ascolto
  },
  micFermo: () => micStato(false),
  lingue: () => ({ segni: LINGUA && LINGUA.codice, parlo: scelta.parlo, voce: VOCE }),
  impostazioni: () => apriConfig(1),
  pronta: true
};
stato(t('pronto'));
if (ANDROID && ANDROID.pronta) ANDROID.pronta();