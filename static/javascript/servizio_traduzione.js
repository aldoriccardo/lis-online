export async function inviaRichiestaTraduci(testo, linguaSegni, parlo) {
  const res = await fetch('/api/traduci', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ testo, lingua_segni: linguaSegni, da: parlo })
  });
  return await res.json();
}

export async function inviaRichiestaChunk(testo, parlo, seconda) {
  const res = await fetch('/api/chunk_traduci', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ testo, da: parlo, a: seconda })
  });
  return await res.json();
}

export function mostraGliss(r, box = document.getElementById('chips'), campo = document.getElementById('glosse'), t, esc, secondo = false, stato) {
  const tipo = { INTERROGATIVA: t('domanda'), INTERROGATIVA_APERTA: t('domanda_aperta') }[r.tipo_frase];
  campo.value = r.glosse + (tipo ? `    [${tipo}]` : '');
  box.innerHTML = r.sequenza.map((v, i) => {
    const cls = v.senza_animazione ? 'noanim' : v.tipo === 'mancante' ? 'miss' : v.tipo === 'dattilologia' ? 'dl' : '';
    const tip = t(v.senza_animazione ? 'tip_noanim' : v.tipo === 'mancante' ? 'tip_miss' : 'tip_anim');
    return `<span class="chip ${cls}" data-i="${i}" title="${esc(v.parola)}: ${esc(tip)}">${esc(v.glossa)}</span>`;
  }).join('');

  if (secondo) return;
  const msg = [];
  if (r.mancanti.length) msg.push(t('msg_miss', { x: r.mancanti.join(', ') }));
  if (r.senza_animazione && r.senza_animazione.length) msg.push(t('msg_noanim', { x: r.senza_animazione.join(', ') }));
  stato(msg.join(' · '));
}

export function inizializzaSpeechRecognition(VOCE, t, stato, traduciCallback, suFrase) {
  // suFrase(frase): modalita' conversazione - il microfono resta acceso e ogni frase finita
  // viene passata a suFrase (che la traduce e la mette in coda). Senza suFrase: come prima.
  const $ = id => document.getElementById(id);
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    $('mic').disabled = true;
    $('mic').title = t('mic_no');
    return;
  }
  const continua = typeof suFrase === 'function';
  const rec = new SR();
  rec.lang = VOCE;
  rec.interimResults = true;
  rec.continuous = continua;
  window._rec = rec;

  let attivo = false;
  rec.onresult = e => {
    if (!continua) {
      let txt = '';
      let finale = false;
      for (const r of e.results) { txt += r[0].transcript; finale = r.isFinal; }
      $('testo').value = txt;
      if (finale) traduciCallback();
      return;
    }
    let provvisorio = '';
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const r = e.results[i];
      if (r.isFinal) {
        const frase = r[0].transcript.trim();
        if (frase) { $('testo').value = frase; suFrase(frase); }
      } else {
        provvisorio += r[0].transcript;
      }
    }
    if (provvisorio.trim()) $('testo').value = provvisorio.trim();
  };
  const spegni = () => { attivo = false; $('mic').classList.remove('on'); $('mic').textContent = t('parla'); };
  // Chrome chiude il microfono da solo dopo un po' di silenzio: in conversazione lo riapre
  rec.onend = () => {
    if (attivo && continua) {
      try { rec.start(); return; } catch (e) { /* gia' avviato o non permesso */ }
    }
    spegni();
  };
  rec.onerror = e => {
    if (continua && (e.error === 'no-speech' || e.error === 'aborted')) return;   // silenzio: si riparte
    if (e.error === 'not-allowed' || e.error === 'service-not-allowed') attivo = false;
    stato(t('microfono', { e: e.error }));
  };
  $('mic').onclick = () => {
    if (attivo) { attivo = false; rec.stop(); return; }
    attivo = true;
    $('mic').classList.add('on'); $('mic').textContent = t('stop');
    rec.lang = window._rec.lang || VOCE;
    try { rec.start(); } catch (e) { /* era gia' acceso */ }
  };
}