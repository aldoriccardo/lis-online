// Revisione delle mani: conferma o correggi la configurazione proposta per ogni mano di ogni segno.
(() => {
  const $ = id => document.getElementById(id);
  const video = $('video');
  let lingua = $('lingua').value, catalogo = {}, segno = null, mani = [], k = 0, saltati = [];
  let modo = 'tenuta', t0 = 0, t1 = 0, risposte = 0;

  const urlVideo = f => f ? `/revisione/video/${lingua}/${encodeURIComponent(f)}` : '';
  const stato = (t, err = false) => { $('stato').textContent = t; $('stato').classList.toggle('err', err); };
  const fmt = x => x == null ? '–' : x.toFixed(2).replace('.', ',');

  async function api(url, opz) {
    const r = await fetch(url, opz);
    if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
    return r.json();
  }

  async function caricaCatalogo() {
    const righe = await api(`/revisione/api/catalogo?lingua=${lingua}`);
    catalogo = {};
    for (const c of righe) catalogo[c.codice] = c;
    const g = $('griglia');
    g.innerHTML = '';
    for (const c of righe) {
      const b = document.createElement('button');
      b.dataset.codice = c.codice;
      b.title = `${c.nome || c.codice} · usata ${c.usi} volte`;
      b.innerHTML = `<video muted playsinline loop preload="none"></video><b>${c.codice}</b><small>${c.usi}</small>`;
      const v = b.querySelector('video');
      if (c.video) v.src = urlVideo(c.video);
      b.onmouseenter = () => v.play().catch(() => {});
      b.onmouseleave = () => v.pause();
      b.onclick = () => rispondi('altra', c.codice);
      g.appendChild(b);
    }
  }

  function mostraScelta(el, codice) {
    const c = catalogo[codice];
    el.disabled = !codice;
    el.dataset.codice = codice || '';
    el.querySelector('.codice').textContent = codice || '—';
    el.querySelector('.nome').textContent = c ? (c.nome || (c.fonte === 'scoperta' ? 'forma nuova (senza nome)' : '')) : '';
    const v = el.querySelector('video');
    const src = c && c.video ? urlVideo(c.video) : '';
    if (v.getAttribute('src') !== src) { if (src) v.src = src; else v.removeAttribute('src'); }
    if (src) v.play().catch(() => {});
  }

  function mostraMano() {
    const m = mani[k];
    const lato = m.mano === 'dx' ? 'destra (a sinistra nel video)' : 'sinistra (a destra nel video)';
    const fase = { tenuta: '', inizio: ' · all\'inizio', fine: ' · alla fine' }[m.fase];
    $('titoloMano').textContent = `Mano ${lato}${fase}${m.dominante ? '' : ' · non dominante'}`;
    const s = $('sicurezza');
    s.textContent = `sicurezza ${fmt(m.sicurezza)}`;
    s.className = 'sicurezza ' + (m.sicurezza >= 0.7 ? 'alta' : m.sicurezza < 0.5 ? 'bassa' : '');
    mostraScelta($('sceltaProposta'), m.proposta);
    mostraScelta($('sceltaSeconda'), m.seconda);
    const [a, b] = (m.fotogrammi || '').split('-').map(Number);
    const fps = segno.fps || 25;
    t0 = Number.isFinite(a) ? Math.max(0, a / fps - 0.2) : 0;
    t1 = Number.isFinite(b) ? (b + 1) / fps + 0.2 : 0;
    suona('tenuta');
    stato(`${k + 1} di ${mani.length} mani in questo segno`);
  }

  function suona(m) {
    modo = t1 > t0 ? m : 'tutto';
    video.playbackRate = Number($('vel').value);
    video.currentTime = modo === 'tenuta' ? t0 : 0;
    video.play().catch(() => {});
  }
  video.addEventListener('timeupdate', () => {
    if (modo === 'tenuta' && video.currentTime > t1) video.currentTime = t0;
  });

  async function prossimo() {
    $('catalogo').hidden = true;
    try {
      const r = await api(`/revisione/api/prossimo?lingua=${lingua}&ordine=${$('ordine').value}&salta=${saltati.join(',')}`);
      if (r.fine) { segno = null; stato('Non ci sono altre mani da rivedere.'); $('glossa').textContent = '—'; return; }
      segno = r.segno; mani = r.mani; k = 0;
      $('contatore').textContent = `${r.fatte} riviste su ${r.tutte}`;
      $('glossa').textContent = segno.glossa;
      video.src = urlVideo(segno.file_mp4);
      video.onerror = () => stato(`Video non trovato: ${segno.file_mp4}`, true);
      if (!mani.length) return prossimo();
      mostraMano();
    } catch (e) { stato('Errore: ' + e.message, true); }
  }

  async function rispondi(esito, codice) {
    if (!segno || !mani[k]) return;
    if (esito === 'altra' && codice === mani[k].proposta) esito = 'giusta';
    try {
      await api('/revisione/api/risposta', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lingua, id: mani[k].id, esito, configurazione: codice || null })
      });
    } catch (e) { stato('Non salvato: ' + e.message, true); return; }
    risposte++;
    if (risposte % 5 === 0) misura();
    $('catalogo').hidden = true;
    k++;
    if (k < mani.length) mostraMano(); else prossimo();
  }

  async function misura() {
    try {
      const r = await api(`/revisione/api/stato?lingua=${lingua}`);
      if (!r.fasce.length) return;
      let tg = 0, ts = 0;
      const righe = r.fasce.map(f => {
        tg += f.giuste; ts += f.sbagliate;
        const n = f.giuste + f.sbagliate;
        return `<tr><td>${fmt(f.fascia)}–${fmt(f.fascia + 0.2)}</td><td>${n}</td><td>${Math.round(100 * f.giuste / n)}%</td></tr>`;
      }).join('');
      const scambi = r.scambi.slice(0, 10).map(s => `<li>${s.proposta} → ${s.giusta} (${s.volte})</li>`).join('');
      $('misura').innerHTML = `<p>Giuste: <b>${tg}</b> su <b>${tg + ts}</b> (${Math.round(100 * tg / (tg + ts))}%)</p>
        <table class="misura"><tr><th>Sicurezza</th><th>Mani</th><th>Giuste</th></tr>${righe}</table>
        ${scambi ? `<p>Scambi più frequenti (proposta → giusta):</p><ul>${scambi}</ul>` : ''}`;
    } catch (e) { /* niente */ }
  }

  $('sceltaProposta').onclick = () => rispondi('giusta');
  $('sceltaSeconda').onclick = () => rispondi('altra', $('sceltaSeconda').dataset.codice);
  $('btnAltra').onclick = () => { $('catalogo').hidden = false; $('catalogo').scrollIntoView({ behavior: 'smooth' }); };
  $('chiudiCatalogo').onclick = () => { $('catalogo').hidden = true; };
  $('btnNonUsata').onclick = () => rispondi('non_usata');
  $('btnSalta').onclick = () => { if (segno) saltati.push(segno.id); prossimo(); };
  $('btnTenuta').onclick = () => suona('tenuta');
  $('btnTutto').onclick = () => suona('tutto');
  $('vel').onchange = () => { video.playbackRate = Number($('vel').value); };
  $('ordine').onchange = () => { saltati = []; prossimo(); };
  $('lingua').onchange = async () => { lingua = $('lingua').value; saltati = []; await caricaCatalogo(); prossimo(); misura(); };

  document.addEventListener('keydown', e => {
    if (e.target.matches('input, select, textarea')) return;
    const t = e.key.toLowerCase();
    if (t === 'enter' || t === '1') { e.preventDefault(); rispondi('giusta'); }
    else if (t === '2' && !$('sceltaSeconda').disabled) rispondi('altra', $('sceltaSeconda').dataset.codice);
    else if (t === 'a') $('btnAltra').click();
    else if (t === 'n') rispondi('non_usata');
    else if (t === 'arrowright') $('btnSalta').click();
    else if (t === 't') suona('tenuta');
    else if (t === 'v') suona('tutto');
    else if (t === 'escape') $('catalogo').hidden = true;
  });

  (async () => {
    try { await caricaCatalogo(); } catch (e) { stato('Catalogo non caricato: ' + e.message, true); return; }
    prossimo(); misura();
  })();
})();
