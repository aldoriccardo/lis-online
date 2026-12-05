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
  'ur': 'psl'        // Urdu -> PSL
};

export function gestisciInterfacciaLingue(LINGUE, PARLATE, PAESI, t, esc, nomeLingua, motivo) {
  const $ = id => document.getElementById(id);
  const PARAM = new URLSearchParams(location.search);

  let PARLO = PARAM.get('parlo');
  if (!PARLO) { try { PARLO = localStorage.getItem('parlo'); } catch (e) {} }
  if (!PARLO || !PARLATE.some(p => p.codice === PARLO)) PARLO = 'it';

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

    $('parlo').innerHTML = `<span>${esc(t('parlo'))}:</span>` + htmlBottoniParlo;

    const p = PARLATE.find(x => x.codice === PARLO) || PARLATE.find(x => x.codice === 'it') || {};
    const voce = p.voce || 'it-IT';
    if (window._rec) window._rec.lang = voce;

    $('titolo').textContent = t('titolo', { da: nomeLingua(PARLO), segni: SIGLA });
    document.title = $('titolo').textContent || 'Traduttore LIS';
	$('etichetta').textContent = t('frase', { lingua: nomeLingua(PARLO) });
    $('etglosse').textContent = t('glosse', { segni: SIGLA });$('testo').placeholder = window.ESEMPI && window.ESEMPI[PARLO] ? `${t('es')} ${window.ESEMPI[PARLO]}` : '';
    $('testo').dir = p.rtl ? 'rtl' : 'auto';

    return voce;
  }

  function disegnaSeconda() {
    const nomePaese = l => PAESI[l.paese] || nomeLingua(l.lingua_scritta);
    const linguaAttiva = LINGUE.find(l => l.codice === SECONDA) || LINGUE.find(l => l.codice === 'lis');
    const nomeDisplay = linguaAttiva ? (linguaAttiva.nome_lingua_scritta || nomeLingua(linguaAttiva.lingua_scritta || linguaAttiva.codice) || linguaAttiva.nome) : '';

    const htmlBottoni = LINGUE.map(l => {
      const tip = `${l.nome} (${nomePaese(l)})` + (l.disponibile === false ? ` — ${motivo(l)}` : '');
      const isSelected = l.codice === SECONDA;
      const img = l.bandiera ? `<img src="${esc(l.bandiera)}" alt="">` : '';
      const cls = l.disponibile === false ? ' nondisp' : '';
      return `<button class="sec${cls}" data-codice="${esc(l.codice)}" aria-pressed="${isSelected}" ${l.abilitata === false ? 'disabled aria-disabled="true"' : ''} title="${esc(tip)}">${img}${esc(l.sigla)}</button>`;
    }).join('');

    const htmlLabel = `<div class="label-seconda" style="margin-top: 15px; padding: 8px; font-size: 0.85rem; text-align: center; border-top: 1px solid rgba(0,0,0,0.1); color: var(--muted);">Traduzione<br>in lingua<br><b style="color: var(--txt, #333); font-size: 0.95rem;">${esc(nomeDisplay)}</b></div>`;

    $('seconda').innerHTML = `<h2>${esc(t('anche'))}</h2>` + htmlBottoni + htmlLabel;
  }

  return {
    getParlo: () => PARLO,
    setParlo: (v) => { PARLO = v; },
    getSeconda: () => SECONDA,
    setSeconda: (v) => { SECONDA = v; },
    disegnaParlo,
    disegnaSeconda
  };
}