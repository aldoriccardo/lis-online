// Mappatura tra lingua parlata/scritta e corrispondente lingua dei segni
export const MAPPATURA_SEGNI = {
  'it': 'lis',       // Italiano -> LIS
  'fr': 'lsf',       // Francese -> LSF
  'de': 'dgs',       // Tedesco -> DGS
  'pt': 'lgp',       // Portoghese -> LGP
  'pt-PT': 'lgp',    // Portoghese (Portogallo) -> LGP
  'pt-BR': 'libras', // Portoghese (Brasile) -> LIBRAS
  'nl': 'ngt',       // Olandese -> NGT
  'ru': 'rsl',       // Russo -> RSL
  'en': 'bsl',       // Inglese generico -> BSL
  'en-US': 'asl',    // Inglese USA -> ASL
  'en-GB': 'bsl',    // Inglese UK -> BSL
  'ar': 'arsl',      // Arabo -> ArSL
  'zh': 'csl',
  'zh-CN': 'csl',
  'zh-Hans': 'csl',
  'zh-TW': 'tsl',     // Cinese tradizionale (Taiwan) -> TSL
  'zh-HK': 'hksl',    // Cinese (Hong Kong) -> HKSL
  'ja': 'jsl',
  'ja-JP': 'jsl',
  'ko': 'ksl',        // Coreano -> KSL
  'ko-KR': 'ksl',
  'ur': 'psl',       // Urdu -> PSL
  'it-labiale': 'lis_ch'   // (italiano labiale) -> LIS con labiale ed espressioni (static/vrma/lis_ch)
};

// "(italiano labiale)": bandiera in piu' in "Scrivo / parlo in". Il testo e' italiano
// (stessa traduzione e stesse glosse dell'italiano), ma i segni vengono da lis_ch.
export const LABIALE = 'it-labiale';
export const ETICHETTA_LABIALE = '(italiano labiale)';
// la vera lingua scritta/parlata da mandare al server e al microfono
export const linguaReale = c => (c === LABIALE ? 'it' : c);

export function gestisciInterfacciaLingue(LINGUE, PARLATE, PAESI, t, esc, nomeLingua, motivo) {
  const $ = id => document.getElementById(id);
  const PARAM = new URLSearchParams(location.search);

  let PARLO = PARAM.get('parlo');
  if (!PARLO) { try { PARLO = localStorage.getItem('parlo'); } catch (e) {} }
  const labialeOk = () => LINGUE.some(l => l.codice === MAPPATURA_SEGNI[LABIALE]);
  if (PARLO === LABIALE && !labialeOk()) PARLO = 'it';
  if (!PARLO || (PARLO !== LABIALE && !PARLATE.some(p => p.codice === PARLO))) PARLO = 'it';

  let SECONDA = PARAM.get('seconda');
  if (SECONDA === null) { try { SECONDA = localStorage.getItem('seconda'); } catch (e) {} }
  if (!SECONDA || !LINGUE.some(l => l.codice === SECONDA)) {
    SECONDA = MAPPATURA_SEGNI[PARLO] || 'lis';
  }

  function disegnaParlo(SIGLA, SCRITTA) {
    const htmlBottoniParlo = PARLATE.map(p => {
      const img = p.bandiera ? `<img src="${esc(p.bandiera)}" alt="">` : '';
      const rtlAttr = p.rtl ? 'dir="rtl"' : '';
      return `<button class="pl" data-codice="${esc(p.codice)}" aria-pressed="${p.codice === PARLO}" title="${esc(nomeLingua(p.codice))}" ${rtlAttr}>${img}${esc(p.nome)}</button>`;
    }).join('');

    // bandiera italiana "(italiano labiale)", subito dopo l'italiano (solo se lis_ch esiste)
    const it = PARLATE.find(x => x.codice === 'it');
    const htmlLabiale = it && labialeOk() ? `<button class="pl labiale" data-codice="${LABIALE}" aria-pressed="${PARLO === LABIALE}" title="${esc(ETICHETTA_LABIALE)}">${it.bandiera ? `<img src="${esc(it.bandiera)}" alt="">` : ''}${esc(ETICHETTA_LABIALE)}</button>` : '';
    const html = htmlLabiale && htmlBottoniParlo.includes('data-codice="it"')
      ? htmlBottoniParlo.replace(/(<button class="pl" data-codice="it"[^>]*>.*?<\/button>)/, `$1${htmlLabiale}`)
      : htmlBottoniParlo + htmlLabiale;

    $('parlo').innerHTML = `<span>${esc(t('parlo'))}:</span>` + html;

    const REALE = linguaReale(PARLO);
    const p = PARLATE.find(x => x.codice === REALE) || PARLATE.find(x => x.codice === 'it') || {};
    const voce = p.voce || 'it-IT';
    if (window._rec) window._rec.lang = voce;

    $('titolo').textContent = t('titolo', { da: nomeLingua(REALE), segni: SIGLA });
    document.title = $('titolo').textContent || 'Traduttore LIS';
	$('etichetta').textContent = t('frase', { lingua: nomeLingua(REALE) });
    $('etglosse').textContent = t('glosse', { segni: SIGLA });$('testo').placeholder = window.ESEMPI && window.ESEMPI[REALE] ? `${t('es')} ${window.ESEMPI[REALE]}` : '';
    $('testo').dir = p.rtl ? 'rtl' : 'auto';

    return voce;
  }

  function disegnaSeconda() {
    const nomePaese = l => PAESI[l.paese] || nomeLingua(l.lingua_scritta);
    const linguaAttiva = LINGUE.find(l => l.codice === SECONDA) || LINGUE.find(l => l.codice === 'lis');
    const nomeDisplay = linguaAttiva && linguaAttiva.etichetta ? linguaAttiva.etichetta
      : linguaAttiva ? (linguaAttiva.nome_lingua_scritta || nomeLingua(linguaAttiva.lingua_scritta || linguaAttiva.codice) || linguaAttiva.nome) : '';

    const htmlBottoni = LINGUE.map(l => {
      const tip = `${l.nome} (${nomePaese(l)})` + (l.disponibile === false ? ` — ${motivo(l)}` : '');
      const isSelected = l.codice === SECONDA;
      const img = l.bandiera ? `<img src="${esc(l.bandiera)}" alt="">` : '';
      const cls = l.disponibile === false ? ' nondisp' : '';
      const sotto = l.etichetta ? `<br><small>${esc(l.etichetta)}</small>` : '';
      return `<button class="sec${cls}" data-codice="${esc(l.codice)}" aria-pressed="${isSelected}" ${l.abilitata === false ? 'disabled aria-disabled="true"' : ''} title="${esc(tip)}">${img}${esc(l.sigla)}${sotto}</button>`;
    }).join('');

    const htmlLabel = `<div class="label-seconda" style="margin-top: 15px; padding: 8px; font-size: 0.85rem; text-align: center; border-top: 1px solid rgba(0,0,0,0.1); color: var(--muted);">Traduzione<br>in lingua<br><b style="color: var(--txt, #333); font-size: 0.95rem;">${esc(nomeDisplay)}</b></div>`;

    $('seconda').innerHTML = `<h2>${esc(t('anche'))}</h2>` + htmlBottoni + htmlLabel;
  }

  return {
    getParlo: () => linguaReale(PARLO),     // lingua vera (it anche per "italiano labiale")
    getParloScelto: () => PARLO,            // il pulsante premuto (anche 'it-labiale')
    setParlo: (v) => { PARLO = v; },
    getSeconda: () => SECONDA,
    setSeconda: (v) => { SECONDA = v; },
    disegnaParlo,
    disegnaSeconda
  };
}