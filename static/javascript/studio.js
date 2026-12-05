// ==========================================================================================
// studio.js  -  Modalita' STUDIO: un segno alla volta, fotogramma per fotogramma.
// Si attiva aggiungendo ?studio all'indirizzo della pagina (es. http://localhost:5000/?studio).
//
//  - clic su un segno (chip) dopo una traduzione  -> lo carica nello studio
//  - oppure scrivi il nome del file .vrma e premi "Carica"
//  - ◀ ▶ (o frecce ← →) un fotogramma alla volta, spazio = play/pausa, rallentatore
//  - vista di fronte / di lato / dall'alto, oppure trascina col mouse per ruotare
//  - "Video originale": scegli l'.mp4 dal tuo PC e lo vedi accanto, sincronizzato
// ==========================================================================================
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { createVRMAnimationClip } from '@pixiv/three-vrm-animation';

export function avviaStudio({ vrm, mixer, loader, camera, renderer, getUltima }) {
  const $ = id => document.getElementById(id);
  const css = `
  #studio{position:fixed;left:12px;bottom:12px;z-index:9999;background:rgba(255,255,255,.97);
    border:1px solid #bbb;border-radius:10px;padding:10px 12px;font:13px system-ui,sans-serif;
    box-shadow:0 4px 18px rgba(0,0,0,.18);width:min(560px,calc(100vw - 24px));color:#222}
  #studio h3{margin:0 0 6px;font-size:14px}
  #studio .riga{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:5px 0}
  #studio button{padding:3px 9px;border:1px solid #999;border-radius:6px;background:#f4f4f4;cursor:pointer}
  #studio button.on{background:#2b6cb0;color:#fff;border-color:#2b6cb0}
  #studio input[type=text]{width:150px;padding:3px 5px}
  #studio input[type=range]{flex:1;min-width:160px}
  #studio .info{font-variant-numeric:tabular-nums;min-width:170px}
  #studio video{width:100%;max-height:240px;background:#000;border-radius:6px;margin-top:4px;display:none}
  #studio .att{color:#2b6cb0;font-weight:600}`;
  document.head.insertAdjacentHTML('beforeend', `<style>${css}</style>`);
  document.body.insertAdjacentHTML('beforeend', `
  <div id="studio">
    <h3>Studio segni <small style="font-weight:normal;color:#666">— clic su un segno tradotto, oppure scrivi il nome</small></h3>
    <div class="riga">
      <input type="text" id="st_file" placeholder="es. andare">
      <input type="text" id="st_cart" value="lis/" style="width:50px" title="cartella in static/vrma">
      <button id="st_car">Carica</button>
      <span id="st_nome" class="att"></span>
    </div>
    <div class="riga">
      <button id="st_prima" title="primo fotogramma">⏮</button>
      <button id="st_meno" title="fotogramma precedente (←)">◀</button>
      <button id="st_play" title="play / pausa (spazio)">▶</button>
      <button id="st_piu" title="fotogramma successivo (→)">▶|</button>
      <select id="st_vel" title="velocità">
        <option value="1">1×</option><option value="0.5">½×</option>
        <option value="0.25" selected>¼×</option><option value="0.1">1/10×</option>
      </select>
      <span class="info" id="st_info">—</span>
    </div>
    <div class="riga"><input type="range" id="st_slider" min="0" max="0" value="0" step="1"></div>
    <div class="riga">
      Vista: <button data-v="fronte" class="on">di fronte</button><button data-v="lato">di lato</button>
      <button data-v="alto">dall'alto</button><span style="color:#666">(o trascina col mouse; rotella = zoom)</span>
    </div>
    <div class="riga">
      <label>Video originale: <input type="file" id="st_video" accept="video/*"></label>
      <label><input type="checkbox" id="st_tutto"> anche fuori dalla parte utile</label>
    </div>
    <video id="st_vid" muted playsinline></video>
  </div>`);

  // --- telecamera orbitale (trascina per ruotare) -----------------------------------------
  const ctrl = new OrbitControls(camera, renderer.domElement);
  const centro = () => {
    const h = vrm.humanoid.getNormalizedBoneNode('upperChest') || vrm.humanoid.getNormalizedBoneNode('hips');
    return h.getWorldPosition(new THREE.Vector3());
  };
  ctrl.target.copy(centro());
  ctrl.update();
  const dist0 = camera.position.distanceTo(ctrl.target);
  function vista(v) {
    const c = centro(); ctrl.target.copy(c);
    const d = dist0 * 0.8;
    // VRM 1.0 guarda verso +Z, VRM 0.x verso -Z
    const av = vrm.meta && vrm.meta.metaVersion === '0' ? -1 : 1;
    if (v === 'fronte') camera.position.set(c.x, c.y, c.z + av * d);
    if (v === 'lato') camera.position.set(c.x - d, c.y, c.z);          // lato destro dell'avatar
    if (v === 'alto') camera.position.set(c.x, c.y + d, c.z + av * 0.001);
    ctrl.update();
    document.querySelectorAll('#studio [data-v]').forEach(b => b.classList.toggle('on', b.dataset.v === v));
  }
  document.querySelectorAll('#studio [data-v]').forEach(b => b.onclick = () => vista(b.dataset.v));

  // --- stato --------------------------------------------------------------------------------
  let act = null, fps = 25, nFrame = 0, a0 = 0, a1 = 0, frame = 0, play = false, acc = 0;
  const cache = new Map();

  async function carica(file, cartella) {
    const chiave = cartella + file;
    if (!cache.has(chiave)) {
      const g = await loader.loadAsync(`/static/vrma/${cartella}${encodeURIComponent(file)}.vrma`);
      const ex = g.parser.json.extras || {};
      const clip = createVRMAnimationClip(g.userData.vrmAnimations[0], vrm);
      const f = ex.fps || 25;
      const [x0, x1] = ex.attivo || [0, clip.duration];
      cache.set(chiave, { clip, fps: f, n: Math.round(clip.duration * f) + 1, a0: x0, a1: x1 });
    }
    const d = cache.get(chiave);
    mixer.stopAllAction();
    act = mixer.clipAction(d.clip);
    act.setLoop(THREE.LoopOnce); act.clampWhenFinished = true;
    act.reset(); act.play(); act.paused = true;
    fps = d.fps; nFrame = d.n; a0 = Math.round(d.a0 * fps); a1 = Math.round(d.a1 * fps);
    $('st_slider').max = nFrame - 1;
    $('st_nome').textContent = `${file}  (${nFrame} fotogrammi, ${fps} fps)`;
    $('st_file').value = file; $('st_cart').value = cartella;
    play = false; $('st_play').textContent = '▶';
    vai($('st_tutto').checked ? 0 : a0);
  }

  function limiti() { return $('st_tutto').checked ? [0, nFrame - 1] : [a0, a1]; }

  function vai(f) {
    if (!act) return;
    const [lo, hi] = limiti();
    frame = Math.max(lo, Math.min(hi, f));
    act.time = frame / fps;
    mixer.update(0);                       // applica subito la posa
    $('st_slider').value = frame;
    const utile = frame >= a0 && frame <= a1 ? '' : '  (fuori parte utile)';
    $('st_info').textContent = `fotogramma ${frame + 1}/${nFrame}   ${(frame / fps).toFixed(3)} s${utile}`;
    const v = $('st_vid');
    if (v.src && !play) v.currentTime = (frame + 0.3) / fps;   // stesso fotogramma del video
  }

  // --- comandi ------------------------------------------------------------------------------
  $('st_car').onclick = () => $('st_file').value.trim() && carica($('st_file').value.trim(), $('st_cart').value)
    .catch(e => alert('Non trovo il file: ' + e));
  $('st_file').onkeydown = e => { if (e.key === 'Enter') $('st_car').onclick(); };
  $('st_prima').onclick = () => { play = false; $('st_play').textContent = '▶'; vai(limiti()[0]); };
  $('st_meno').onclick = () => vai(frame - 1);
  $('st_piu').onclick = () => vai(frame + 1);
  $('st_slider').oninput = e => vai(+e.target.value);
  $('st_tutto').onchange = () => vai(frame);
  $('st_play').onclick = () => {
    if (!act) return;
    play = !play; acc = 0;
    if (play && frame >= limiti()[1]) vai(limiti()[0]);
    $('st_play').textContent = play ? '⏸' : '▶';
    if (!play) vai(frame);
  };
  $('st_video').onchange = e => {
    const f = e.target.files[0]; if (!f) return;
    const v = $('st_vid'); v.src = URL.createObjectURL(f); v.style.display = 'block';
    v.onloadeddata = () => vai(frame);
  };
  addEventListener('keydown', e => {
    if (e.target.tagName === 'INPUT' && e.target.type === 'text') return;
    if (e.target.id === 'testo') return;
    if (e.key === 'ArrowLeft') { vai(frame - 1); e.preventDefault(); }
    if (e.key === 'ArrowRight') { vai(frame + 1); e.preventDefault(); }
    if (e.key === ' ') { $('st_play').onclick(); e.preventDefault(); }
  });

  // clic su un segno della traduzione -> lo apre nello studio
  document.addEventListener('click', e => {
    const c = e.target.closest('#chips .chip, #chips2 .chip');
    if (!c) return;
    const u = getUltima();
    const voce = u && u.sequenza[+c.dataset.i];
    if (voce && voce.file) carica(voce.file, u.cartella).catch(err => alert(err));
  });

  // play al rallentatore: avanza di un fotogramma quando e' passato il tempo giusto
  let tPrec = performance.now();
  (function ciclo(now) {
    const dt = (now - tPrec) / 1000; tPrec = now;
    if (play && act) {
      acc += dt * parseFloat($('st_vel').value);
      while (acc >= 1 / fps) {
        acc -= 1 / fps;
        if (frame >= limiti()[1]) { play = false; $('st_play').textContent = '▶'; break; }
        vai(frame + 1);
      }
      const v = $('st_vid'); if (v.src) v.currentTime = (frame + 0.3) / fps;
    }
    requestAnimationFrame(ciclo);
  })(tPrec);

  window.lis = Object.assign(window.lis || {}, { studio: (file, cartella = 'lis/') => carica(file, cartella) });
}
