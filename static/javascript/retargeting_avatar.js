import * as THREE from 'three';
import { createVRMAnimationClip } from '@pixiv/three-vrm-animation';
import { creaAntiCompenetrazione } from './anticompenetrazione.js';
import { caricaMappaMano, manoVoluta, manoDelSegno, specchiaClip, linguaDaCartella } from './specchio_mano.js';

export function gestisciAvatarRetargeting(vrm, mixer, idle, loader) {
  const cache = new Map();
  let CARTELLA = '';
  const waiters = [];
  const waitUntil = cond => new Promise(res => waiters.push({ cond, res }));

  let runId = 0;
  let ultimaSeguenza = null;
  let ATTIVI = null;
  const volto = { espressione: null, testa: null, peso: 0, t: 0 };
  const FADE = 0.2;
  const TENUTA = 0.35;   // secondi minimi in cui ogni segno resta visibile per intero

  // ?nocollisioni = disattiva la correzione (per confronto)
  // ?debugcorpo   = mostra il volume del busto usato per la correzione
  const QS = new URLSearchParams(location.search);
  const anti = QS.has('nocollisioni') ? { correggi() {} }
    : creaAntiCompenetrazione(vrm, { debug: QS.has('debugcorpo') });

  // Ogni segno viene eseguito con la mano dominante scelta per la lingua (vedi specchio_mano.js):
  // se nel video originale era fatto con l'altra mano, l'animazione viene ribaltata qui.
  async function caricaSegno(file, cartella) {
    const voluta = manoVoluta(linguaDaCartella(cartella));
    const mappa = await caricaMappaMano(cartella);
    const mano = manoDelSegno(mappa, file);
    const ribalta = mano !== null && mano !== voluta;
    const chiave = cartella + file + (ribalta ? '|specchio' : '');
    if (!cache.has(chiave)) {
      const g = await loader.loadAsync(`/static/vrma/${cartella}${encodeURIComponent(file)}.vrma`);
      const ex = g.parser.json.extras || {};
      let clip = createVRMAnimationClip(g.userData.vrmAnimations[0], vrm);
      if (ribalta) clip = specchiaClip(clip, vrm);
      rinforzaBocca(clip);
      const [a0, a1] = ex.attivo || [0, clip.duration];
      cache.set(chiave, { clip, a0, a1, ribalta });
    }
    return cache.get(chiave);
  }

  // Bocca: nelle animazioni ricavate dai video l'apertura e' debole (circa 0,2 su 1).
  // Qui si moltiplica per GUADAGNO_BOCCA (indirizzo con ?bocca=3 per provare altri valori).
  // Funziona solo con avatar che hanno le forme della bocca (es. Stefania); sugli altri non cambia nulla.
  const GUADAGNO_BOCCA = parseFloat(QS.get('bocca')) || 2.5;
  const em0 = vrm.expressionManager;
  const BOCCA = new Set(['aa', 'ih', 'ou', 'ee', 'oh'].map(n => em0 && em0.getExpressionTrackName(n)).filter(Boolean));
  function rinforzaBocca(clip) {
    for (const tr of clip.tracks) {
      if (!BOCCA.has(tr.name)) continue;
      for (let i = 0; i < tr.values.length; i++) tr.values[i] = Math.min(1, tr.values[i] * GUADAGNO_BOCCA);
    }
  }

  // Battito di ciglia naturale: ogni 2-6 secondi gli occhi si chiudono per circa 0,2 s.
  // Se l'animazione del segno ha gia' le palpebre chiuse, non si aggiunge altro.
  // Indirizzo con ?nociglia = disattivato.
  const ciglia = { prossimo: 1 + Math.random() * 3, t: -1 };
  function battitoCiglia(dt, em) {
    if (QS.has('nociglia') || !em || !em.getExpression('blink')) return;
    ciglia.prossimo -= dt;
    if (ciglia.prossimo <= 0 && ciglia.t < 0) { ciglia.t = 0; ciglia.prossimo = 2 + Math.random() * 4; }
    let w = 0;
    if (ciglia.t >= 0) {
      ciglia.t += dt;
      const t = ciglia.t;
      if (t < 0.07) w = t / 0.07;                       // si chiudono
      else if (t < 0.11) w = 1;                         // chiuse
      else if (t < 0.25) w = 1 - (t - 0.11) / 0.14;     // si riaprono
      else ciglia.t = -1;
    }
    const giaChiuse = Math.max(em.getValue('blinkLeft') || 0, em.getValue('blinkRight') || 0);
    em.setValue('blink', Math.max(0, w - giaChiuse));
  }

  function evidenzia(i) {
    document.querySelectorAll('#chips .chip, #chips2 .chip').forEach(c =>
      c.classList.toggle('now', c.parentElement === ATTIVI && +c.dataset.i === i));
  }

  async function esegui(sequenza, cartella = CARTELLA, box = document.getElementById('chips'), stato, t) {
    const mio = ++runId;
    ultimaSeguenza = { sequenza, cartella, box };
    CARTELLA = cartella;
    ATTIVI = box;

    const voci = sequenza.map((v, i) => ({ ...v, i })).filter(v => v.file);
    if (stato && t) stato(t('car_segni'));

    const dati = await Promise.all(voci.map(v => caricaSegno(v.file, cartella)));
    if (mio !== runId) return;
    if (stato) stato('');

    const vel = parseFloat(document.getElementById('vel').value) || 1;
    let prec = idle;

    for (let k = 0; k < voci.length; k++) {
      const { clip, a0, a1 } = dati[k];
      const act = mixer.clipAction(clip.clone());
      act.setLoop(THREE.LoopOnce);
      act.clampWhenFinished = true;
      act.timeScale = vel * (voci[k].velocita || 1);
      act.reset(); act.time = a0; act.play();
      prec.crossFadeTo(act, FADE, false);

      evidenzia(voci[k].i);
      volto.espressione = voci[k].espressione || null;
      volto.testa = voci[k].testa || null;

      // Segni molto brevi (es. "io": 0,36 s): la posa deve restare visibile per intero
      // almeno TENUTA secondi dopo la dissolvenza d'ingresso. Arrivato alla fine della parte
      // utile (a1) il segno si ferma sull'ultima posa invece di proseguire.
      const inizio = mixer.time;
      const minimo = FADE + TENUTA / vel;
      await waitUntil(() => {
        if (mio !== runId) return true;
        if (act.time >= a1 && !act.paused) { act.time = a1; act.paused = true; }
        return act.time >= a1 - FADE * act.timeScale && mixer.time - inizio >= minimo;
      });
      if (prec !== idle) setTimeout(((a) => () => { a.stop(); mixer.uncacheAction(a.getClip()); })(prec), 600);
      if (mio !== runId) return;
      prec = act;
    }

    idle.reset().play();
    prec.crossFadeTo(idle, 0.45, false);
    volto.espressione = null;
    volto.testa = null;
    evidenzia(-1);
  }

  const ESPRESSIONI = ['surprised', 'angry'];
  const qTesta = new THREE.Quaternion(), asseY = new THREE.Vector3(0, 1, 0);

  function tickAnimazione(dt, renderer, scene, camera) {
    mixer.update(dt);
    const em = vrm.expressionManager;
    volto.peso += ((volto.espressione ? 1 : 0) - volto.peso) * Math.min(1, dt * 6);

    if (em) {
      for (const e of ESPRESSIONI) {
        if (em.getExpression(e)) em.setValue(e, e === volto.espressione ? volto.peso : 0);
      }
    }

    battitoCiglia(dt, em);

    volto.t += dt;
    if (volto.testa === 'no') {
      const head = vrm.humanoid.getNormalizedBoneNode('head');
      if (head) head.quaternion.multiply(qTesta.setFromAxisAngle(asseY, 0.22 * Math.sin(volto.t * 11)));
    }

    anti.correggi();

    vrm.update(dt);
    for (let j = waiters.length - 1; j >= 0; j--) {
      if (waiters[j].cond()) { waiters[j].res(); waiters.splice(j, 1); }
    }

    renderer.render(scene, camera);
  }

  return {
    esegui,
    tickAnimazione,
    getUltima: () => ultimaSeguenza
  };
}