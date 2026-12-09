import { TESTI, RTL, NOMI_INTERFACCIA, ESEMPI, scegliLingua, crea } from '../i18n.js';
import { scene, camera, renderer, timer } from './scena3d.js';
import { caricaAvatarInScena } from './avatar.js';

// Importazione dei 3 moduli
import { gestisciInterfacciaLingue, MAPPATURA_SEGNI } from './lingue_ui.js';
import { inviaRichiestaTraduci, inviaRichiestaChunk, mostraGliss, inizializzaSpeechRecognition } from './servizio_traduzione.js';
import { gestisciAvatarRetargeting } from './retargeting_avatar.js';
window.ESEMPI = ESEMPI;   // frase di esempio nella casella del testo (lingue_ui.js)

const $ = id => document.getElementById(id);
const stato = x => $('stato').textContent = x;
const esc = t => String(t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

// ---------------------------------------------------------------- Lingua Interfaccia
const UI = scegliLingua(window.CONFIG_APP.linguaInterfaccia);
const t = crea(UI);
document.documentElement.lang = UI;
document.documentElement.dir = RTL.includes(UI) ? 'rtl' : 'ltr';
const PAESI = TESTI[UI].paesi || TESTI.it.paesi;
const nomeLingua = c => (TESTI[UI].lingue || {})[c] || c;
const motivo = l => l.motivo || t(l.codice_motivo === 'database' ? 'mot_database' : 'mot_animazioni');

$('ui').innerHTML = Object.entries(NOMI_INTERFACCIA)
  .map(([c, n]) => `<option value="${c}" ${c === UI ? 'selected' : ''}>🌐 ${n}</option>`).join('');
$('ui').setAttribute('aria-label', t('ui'));$('ui').onchange = () => {
  try { localStorage.setItem('ui', $('ui').value); } catch (e) {}
  const p = new URLSearchParams(location.search); p.set('ui', $('ui').value); location.search = p.toString();
};

$('link_multi').textContent = t('multi'); 
$('link_stato').textContent = t('stato');$('mic').textContent = t('parla'); 
$('mic').title = t('mic_tip');$('vai').textContent = t('vai'); 
$('ripeti').textContent = t('ripeti');$('etvel').textContent = t('velocita');

{ 
  const L = $('legenda').querySelectorAll('span');
  ['chip', 'leg_anim', 'chip', 'leg_noanim', 'chip', 'leg_miss', null, 'leg_dl']
    .forEach((k, i) => { if (k && L[i]) L[i].textContent = t(k); }); 
}

// ---------------------------------------------------------------- Avatar
let AVATAR = null, AVATAR_INFO = null, urlAvatar = window.CONFIG_APP.urlAvatarPredefinito;
let timerAvviso = null;

function avvisa(testo, fisso) {
  $('avviso').textContent = testo; $('avviso').hidden = false;
  clearTimeout(timerAvviso);
  if (!fisso) timerAvviso = setTimeout(() => { $('avviso').hidden = true; }, fisso === false ? 5000 : 7000);
}

function vaiCon(chiave, valore) {
  const p = new URLSearchParams(location.search); p.set(chiave, valore); location.search = p.toString();
}

try {
  const A = await (await fetch('/api/avatar')).json();
  let ricordato = null;
  try { ricordato = localStorage.getItem('avatar'); } catch (e) {}
  const nomi = A.avatar.map(a => a.file);
  const voluto = new URLSearchParams(location.search).get('avatar');
  AVATAR = [voluto, ricordato, A.predefinito].find(x => x && nomi.includes(x)) || null;
  AVATAR_INFO = A.avatar.find(a => a.file === AVATAR) || null;
  
  $('avatars').innerHTML = A.avatar.length < 2 ? '' : A.avatar.map(a => a.file ? `
    <button class="av" data-file="${esc(a.file)}" aria-pressed="${a.file === AVATAR}" title="${esc(a.nome)}">
      ${a.immagine ? `<img class="foto" src="${esc(a.immagine)}" alt="">` : `<span class="foto">${esc(a.nome.slice(0, 1).toUpperCase())}</span>`}
      <span>${esc(a.nome)}</span></button>` : `
    <button class="av nondisp" data-manca="${esc(a.manca_vrm)}" aria-disabled="true"
            title="${esc(t('av_manca_tip', { nome: a.nome, file: a.manca_vrm }))}" data-nome="${esc(a.nome)}">
      <img class="foto" src="${esc(a.immagine)}" alt=""><span>${esc(a.nome)}</span></button>`).join('');
  
  $('avatars').onclick = e => {
    const b = e.target.closest('.av'); if (!b) return;
    if (b.dataset.manca) {
      avvisa(t('av_manca', { nome: b.dataset.nome, file: b.dataset.manca }) + `  (${(A.cartelle_vrm || []).join('  |  ')})`);
      return;
    }
    if (b.dataset.file === AVATAR) return;
    try { localStorage.setItem('avatar', b.dataset.file); } catch (e) {}
    vaiCon('avatar', b.dataset.file);
  };
  if (AVATAR) urlAvatar = '/avatar/' + encodeURIComponent(AVATAR);
} catch (e) {}

stato(t('car_avatar', { nome: AVATAR || '' }));

// Inizializzazione Retargeting e Animazione
const avatarData = await caricaAvatarInScena(urlAvatar, AVATAR, AVATAR_INFO);
const avatarManager = gestisciAvatarRetargeting(avatarData.vrm, avatarData.mixer, avatarData.idle, avatarData.loader);

// ---------------------------------------------------------------- Lingue
const PARAM = new URLSearchParams(location.search);
let LINGUA = PARAM.get('lingua') || 'lis', LINGUE = [], PARLATE = [], SCRITTA = 'it', SIGLA = 'LIS';

try {
  const L = await (await fetch('/api/lingue')).json();
  LINGUE = L.segni; PARLATE = L.parlate;
  
  $('lingue').innerHTML = L.segni.map(l => {
    const manca = l.disponibile === false;
    const tip = l.nome + (manca ? ` — ${motivo(l)}` : '');    return `<div data-codice="${esc(l.codice)}" class="lingua-item${manca ? ' nondisp' : ''}" title="${esc(tip)}" style="cursor:default">
	
      ${l.bandiera ? `<img src="${esc(l.bandiera)}" alt="">` : ''}
      <span><b>${esc(l.sigla)}</b><small data-nd="${esc(t('nondisp_breve'))}">${esc(l.etichetta || PAESI[l.paese] || ({cn: 'Cina', jp: 'Giappone', hk: 'Hong Kong', tw: 'Taiwan', kr: 'Corea del Sud'})[l.paese] || l.nome_lingua_scritta)}</small></span></div>`;
  }).join('');

  const s = L.segni.find(l => l.codice === LINGUA);
  if (s && s.disponibile === false) avvisa(motivo(s) + (s.abilitata === false ? '' : ' ' + t('solo_glosse')), true);
  if (s) { SCRITTA = s.lingua_scritta; SIGLA = s.sigla; }
} catch (e) {}

// La selezione della lingua principale conserva avatar, lingua UI e altri parametri.
function selezionaLinguaPrincipale(event) {
  if (event.type === 'keydown' && !['Enter', ' '].includes(event.key)) return;
  const elemento = event.target.closest('.lingua-item[data-codice]');
  if (!elemento) return;
  if (event.type === 'keydown') event.preventDefault();
  const lingua = LINGUE.find(l => l.codice === elemento.dataset.codice);
  if (!lingua) return;
  if (lingua.abilitata === false) { avvisa(motivo(lingua), true); return; }
  if (lingua.codice === LINGUA) return;
  const url = new URL(location.href);
  url.searchParams.set('lingua', lingua.codice);
  location.href = url.href;
}
//$('lingue').addEventListener('click', selezionaLinguaPrincipale);
//$('lingue').addEventListener('keydown', selezionaLinguaPrincipale);

const uiLingue = gestisciInterfacciaLingue(LINGUE, PARLATE, PAESI, t, esc, nomeLingua, motivo);
let VOCE = uiLingue.disegnaParlo(SIGLA, SCRITTA);
uiLingue.disegnaSeconda();

let versioneTraduzione = 0;
let versioneSeconda = 0;
let risultato2 = null;
let contestoRisultato2 = null;

function invalidaTraduzione() {
  versioneTraduzione++;
  versioneSeconda++;
  risultato2 = null;
  contestoRisultato2 = null;
  $('segna2').disabled = true;
}
$('segna2').disabled = true;
$('testo').addEventListener('input', invalidaTraduzione);

// Click su "scrivo / parlo in"
$('parlo').onclick = e => {
  // getParloScelto(): il pulsante premuto ('it-labiale' per "(italiano labiale)");
  // getParlo(): la lingua vera del testo ('it' anche per l'italiano labiale)
  const b = e.target.closest('.pl'); if (!b || b.dataset.codice === uiLingue.getParloScelto()) return;
  invalidaTraduzione();
  uiLingue.setParlo(b.dataset.codice);
  try { uiLingue.getParloScelto() === SCRITTA ? localStorage.removeItem('parlo') : localStorage.setItem('parlo', uiLingue.getParloScelto()); } catch (e) {}
  
  VOCE = uiLingue.disegnaParlo(SIGLA, SCRITTA);

  const scelto = uiLingue.getParloScelto();
  const codiceBase = scelto.split('-')[0];
  const segnoCorrispondente = MAPPATURA_SEGNI[scelto] || MAPPATURA_SEGNI[codiceBase] || uiLingue.getParlo();

  uiLingue.setSeconda(LINGUE.some(l => l.codice === segnoCorrispondente) ? segnoCorrispondente : uiLingue.getParlo());
  try { localStorage.setItem('seconda', uiLingue.getSeconda()); } catch (e) {}
  uiLingue.disegnaSeconda();

  // Reset campi
  $('testo').value = '';$('glosse').value = ''; $('testo1').textContent = '';$('chips').innerHTML = ''; $('glosse2').value = '';$('testo2').textContent = '';
  $('chips2').innerHTML = '';$('blocco2').hidden = true;
  stato('');
};

// Click su "traduci anche in"
$('seconda').onclick = e => {
  const b = e.target.closest('.sec'); if (!b) return;
  const l = LINGUE.find(x => x.codice === b.dataset.codice);
  const nomePaese = l => PAESI[l.paese] || nomeLingua(l.lingua_scritta);
  if (l && (l.abilitata === false || l.database === false)) { avvisa(t('nondisp', { sigla: l.sigla, paese: nomePaese(l), motivo: motivo(l) })); return; }
  
  invalidaTraduzione();
  uiLingue.setSeconda(b.dataset.codice);
  try { localStorage.setItem('seconda', uiLingue.getSeconda()); } catch (e) {}
  uiLingue.disegnaSeconda();

  if (l && l.disponibile === false) avvisa(t('sec_solo_glosse', { sigla: l.sigla, motivo: motivo(l) }));
  if ($('testo').value.trim()) traduciSeconda($('testo').value.trim());
};

async function traduciSeconda(testo) {
  const SECONDA = uiLingue.getSeconda();
  const PARTENZA = uiLingue.getParlo();
  const richiesta = ++versioneSeconda;
  const attuale = () => richiesta === versioneSeconda && uiLingue.getSeconda() === SECONDA && uiLingue.getParlo() === PARTENZA && $('testo').value.trim() === testo;
  const l = LINGUE.find(x => x.codice === SECONDA); if (!l) return;
  if (l.abilitata === false) { avvisa(motivo(l), true); return; }
  const nomePaese = PAESI[l.paese] || nomeLingua(l.lingua_scritta);

  $('blocco2').hidden = false; risultato2 = null; contestoRisultato2 = null; $('segna2').disabled = true;
  $('etglosse2').textContent = t('glosse2', { segni: l.sigla, paese: nomePaese });
  $('segna2').textContent = t('segna_in', { segni: l.sigla });$('testo2').textContent = l.lingua_scritta === uiLingue.getParlo() ? '' : t('traducendo', { lingua: nomeLingua(l.lingua_scritta) });
  $('glosse2').value = '';$('chips2').innerHTML = '';

  try {
    const r = await inviaRichiestaChunk(testo, PARTENZA, SECONDA);
    if (!attuale()) return;
    if (r.errore) { $('testo2').textContent = r.errore; return; }
    if (r.traduzione && r.traduzione.errore) {
      $('testo2').textContent = t('trad_errore', { motore: r.traduzione.motore, errore: r.traduzione.errore });
      return;
    }
    $('testo2').textContent = l.lingua_scritta === uiLingue.getParlo() ? '' :
      t('tradotto', { lingua: nomeLingua(l.lingua_scritta), frase: r.traduzione.frase });
    if (!r.segni || r.segni.errore) { $('glosse2').value = '';$('testo2').textContent += '  ' + ((r.segni && r.segni.errore) || ''); return; }
    risultato2 = r.segni;
    contestoRisultato2 = { lingua: SECONDA, partenza: PARTENZA, testo };
    $('segna2').disabled = l.disponibile === false;
    mostraGliss(r.segni, $('chips2'),$('glosse2'), t, esc, true, stato);
    return r.segni;
  } catch (e) { if (attuale()) $('testo2').textContent = t('errore', { e }); }
}

// Usa sempre la cartella associata alla lingua di destinazione.
function cartellaRisultato(risultato, codice) {
  if (risultato.lingua_segni && risultato.lingua_segni !== codice) {
    throw new Error(`Risposta per ${risultato.lingua_segni}, destinazione selezionata ${codice}.`);
  }
  const cartella = risultato.cartella_vrma ?? `${codice}/`;
  const ammesse = codice === 'lis' ? ['lis/', ''] : [`${codice}/`];
  if (!ammesse.includes(cartella)) {
    throw new Error(`Cartella animazioni incoerente per ${codice}: ${cartella}.`);
  }
  return cartella;
}

async function eseguiDestinazione(risultato, codice, box) {
  const lingua = LINGUE.find(l => l.codice === codice);
  if (!lingua) throw new Error(`Lingua di destinazione sconosciuta: ${codice}.`);
  if (lingua.abilitata === false || lingua.disponibile === false) {
    avvisa(motivo(lingua), true);
    return;
  }
  if (!risultato || !Array.isArray(risultato.sequenza)) return;
  const cartella = cartellaRisultato(risultato, codice);
  await avatarManager.esegui(risultato.sequenza, cartella, box, stato, t);
}

$('segna2').onclick = async () => {
  if (!risultato2 || !contestoRisultato2) return;
  const c = contestoRisultato2;
  if (c.lingua !== uiLingue.getSeconda() || c.partenza !== uiLingue.getParlo() || c.testo !== $('testo').value.trim()) return;
  try { await eseguiDestinazione(risultato2, c.lingua, $('chips2')); }
  catch (e) { stato(t('errore', { e })); }
};

async function traduci() {
  const testo = $('testo').value.trim(); if (!testo) return;
  const destinazione = uiLingue.getSeconda() || LINGUA;
  const partenza = uiLingue.getParlo();
  const lingua = LINGUE.find(l => l.codice === destinazione);
  if (!lingua) { stato(`Lingua di destinazione sconosciuta: ${destinazione}.`); return; }
  if (lingua.abilitata === false || lingua.database === false) { avvisa(motivo(lingua), true); return; }
  const richiesta = ++versioneTraduzione;
  const attuale = () => richiesta === versioneTraduzione && (uiLingue.getSeconda() || LINGUA) === destinazione && uiLingue.getParlo() === partenza && $('testo').value.trim() === testo;
  // Le due traduzioni aggiornano i rispettivi riquadri; viene eseguita soltanto
  // la sequenza della bandiera selezionata nella colonna delle lingue dei segni.
  if (destinazione === LINGUA) {
    versioneSeconda++;
    risultato2 = null; contestoRisultato2 = null;
    $('segna2').disabled = true; $('blocco2').hidden = true;
  }
  const [principale, seconda] = await Promise.allSettled([
    inviaRichiestaTraduci(testo, LINGUA, partenza),
    destinazione !== LINGUA ? traduciSeconda(testo) : Promise.resolve(null)
  ]);
  if (!attuale()) return;
  let r = null;
  $('testo1').textContent = '';
  if (principale.status === 'fulfilled') {
    r = principale.value;
    if (r.errore_traduzione || r.errore) {
      $('glosse').value = ''; $('chips').innerHTML = '';
      $('testo1').textContent = r.errore || t('trad_errore', { motore: r.motore, errore: r.errore_traduzione });
    } else {
      if (r.testo_tradotto) $('testo1').textContent = t('tradotto', { lingua: nomeLingua(SCRITTA), frase: r.testo_tradotto });
      mostraGliss(r, $('chips'), $('glosse'), t, esc, false, stato);
    }
  } else {
    $('glosse').value = ''; $('chips').innerHTML = '';
    $('testo1').textContent = t('errore', { e: principale.reason });
  }
  const risultato = destinazione === LINGUA ? r : (seconda.status === 'fulfilled' ? seconda.value : null);
  if (!risultato || risultato.errore || risultato.errore_traduzione) {
    stato(destinazione === LINGUA ? $('testo1').textContent : ($('testo2').textContent || t('errore', { e: seconda.reason || 'Traduzione non disponibile' })));
    return;
  }
  if (!attuale()) return;
  try {
    await eseguiDestinazione(risultato, destinazione, destinazione === LINGUA ? $('chips') : $('chips2'));
  } catch (e) { if (attuale()) stato(t('errore', { e })); }
}

$('vai').onclick = traduci;
$('testo').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); traduci(); } });$('ripeti').onclick = () => {
  const u = avatarManager.getUltima();
  if (u) avatarManager.esegui(u.sequenza, u.cartella, u.box, stato, t);
};

// Microfono a conversazione: ogni frase detta viene tradotta SUBITO (mentre l'avatar segna
// quella prima) e messa in coda; l'avatar le segna una dopo l'altra.
const codaFrasi = [];
let codaAttiva = false;

function preparaFrase(frase) {
  const destinazione = uiLingue.getSeconda() || LINGUA;
  const partenza = uiLingue.getParlo();
  const p = destinazione === LINGUA
    ? inviaRichiestaTraduci(frase, LINGUA, partenza).then(r => ({ r, principale: true }))
    : inviaRichiestaChunk(frase, partenza, destinazione).then(x => ({ r: x.segni, principale: false, tr: x.traduzione, errore: x.errore }));
  p.catch(() => {});          // l'errore viene mostrato quando tocca a questa frase
  return { frase, destinazione, p };
}

async function lavoraCoda() {
  if (codaAttiva) return;
  codaAttiva = true;
  try {
    while (codaFrasi.length) {
      const voce = codaFrasi.shift();
      let esito;
      try { esito = await voce.p; } catch (e) { stato(t('errore', { e })); continue; }
      const r = esito.r;
      if (!r || esito.errore || r.errore || r.errore_traduzione) {
        stato(`«${voce.frase}»: ` + (esito.errore || (r && (r.errore || r.errore_traduzione)) || t('errore', { e: '?' })));
        continue;
      }
      if (esito.principale) {
        $('testo1').textContent = r.testo_tradotto ? t('tradotto', { lingua: nomeLingua(SCRITTA), frase: r.testo_tradotto }) : '';
        mostraGliss(r, $('chips'), $('glosse'), t, esc, false, stato);
      } else {
        $('blocco2').hidden = false;
        $('testo2').textContent = esito.tr && esito.tr.frase ? esito.tr.frase : '';
        mostraGliss(r, $('chips2'), $('glosse2'), t, esc, true, stato);
      }
      try { await eseguiDestinazione(r, voce.destinazione, esito.principale ? $('chips') : $('chips2')); }
      catch (e) { stato(t('errore', { e })); }
      if (codaFrasi.length) stato(`in coda: ${codaFrasi.length}`);
    }
  } finally { codaAttiva = false; }
}

function nuovaFrase(frase) {
  codaFrasi.push(preparaFrase(frase));
  if (codaAttiva) stato(`in coda: ${codaFrasi.length}`);
  lavoraCoda();
}

// Riconoscimento vocale (?mic=singolo: una frase sola, come prima)
inizializzaSpeechRecognition(VOCE, t, stato, traduci,
  new URLSearchParams(location.search).get('mic') === 'singolo' ? undefined : nuovaFrase);

// Loop Render Three.js
const manuale = new URLSearchParams(location.search).has('manuale');
renderer.setAnimationLoop(() => {
  timer.update();
  if (!manuale) avatarManager.tickAnimazione(timer.getDelta(), renderer, scene, camera);
});

stato(t('pronto'));
if (PARAM.get('testo')) { $('testo').value = PARAM.get('testo'); traduci(); }

window.lis = {
  traduci,
  esegui: (seq, cart, box) => avatarManager.esegui(seq, cart, box, stato, t),
  mixer: avatarData.mixer,
  step: async dt => { avatarManager.tickAnimazione(dt, renderer, scene, camera); await new Promise(r => setTimeout(r, 0)); },
  attivo: () => !!document.querySelector('.chip.now'),
  ready: true
};

// Modalita' STUDIO (fotogramma per fotogramma): aggiungi ?studio all'indirizzo
if (new URLSearchParams(location.search).has('studio')) {
  const { avviaStudio } = await import('./studio.js');
  avviaStudio({ ...avatarData, camera, renderer, getUltima: avatarManager.getUltima });
}