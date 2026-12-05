import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { VRMLoaderPlugin } from '@pixiv/three-vrm';
import { VRMAnimationLoaderPlugin, createVRMAnimationClip } from '@pixiv/three-vrm-animation';
import { scene, camera, renderer } from './scena3d.js';

const $ = id => document.getElementById(id);
const stato = x => $('stato').textContent = x;
const esc = t => String(t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

export async function caricaAvatarInScena(urlAvatar, avatarNome, avatarInfo) {
  const loader = new GLTFLoader();
  loader.register(p => new VRMLoaderPlugin(p));
  loader.register(p => new VRMAnimationLoaderPlugin(p));

  const gltf = await loader.loadAsync(urlAvatar);
  const vrm = gltf.userData.vrm;
  scene.add(vrm.scene);
  const mixer = new THREE.AnimationMixer(vrm.scene);

  // Panangrukod ken panangbaliw ti kadakkel ti avatar no nairana nga adayo iti standard
  const osso = n => vrm.humanoid.getNormalizedBoneNode(n);
  const pos = n => osso(n) ? osso(n).getWorldPosition(new THREE.Vector3()) : null;
  
  function misura() {
    vrm.scene.updateMatrixWorld(true);
    const testa = pos('head'), anca = pos('hips');
    const piedi = [pos('leftFoot'), pos('rightFoot')].filter(Boolean);
    const terra = piedi.length ? Math.min(...piedi.map(p => p.y)) : anca.y - (testa.y - anca.y) * 1.6;
    return { testa, anca, terra, altezza: testa.y - terra };
  }

  let m = misura();
  if (m.altezza > 2.2 || m.altezza < 1.0) {
    vrm.scene.scale.multiplyScalar(1.6 / m.altezza);
    m = misura();
  }

  const head = m.testa, hips = m.anca;
  const cy = (head.y + hips.y) / 2 + 0.15, dist = 2.7 * Math.max(1, m.altezza / 1.6);
  camera.position.set(hips.x, cy, hips.z + dist);
  camera.lookAt(hips.x, cy, hips.z);

  // Posa ti riposo (braccia abbassate)
  function idleClip() {
    const tracks = [];
    const rot = (bone, axis, deg) => {
      const node = vrm.humanoid.getNormalizedBoneNode(bone); if (!node) return;
      const q = new THREE.Quaternion().setFromAxisAngle(axis, THREE.MathUtils.degToRad(deg));
      tracks.push(new THREE.QuaternionKeyframeTrack(node.name + '.quaternion', [0], q.toArray()));
    };
    const Z = new THREE.Vector3(0, 0, 1), Y = new THREE.Vector3(0, 1, 0);
    rot('leftUpperArm', Z, -72); rot('rightUpperArm', Z, 72);
    rot('leftLowerArm', Y, -15);  rot('rightLowerArm', Y, 15);
    return new THREE.AnimationClip('riposo', -1, tracks);
  }

  attivaSguardo(vrm);

  const idle = mixer.clipAction(idleClip());
  idle.play();

  // Pannakaaramid ti miniatura no awan pay
  if (avatarNome && avatarInfo && !avatarInfo.immagine) {
    setTimeout(async () => {
      try {
        const r2 = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
        r2.setSize(160, 160);
        const c2 = new THREE.PerspectiveCamera(24, 1, 0.05, 10);
        const testaPos = vrm.humanoid.getNormalizedBoneNode('head').getWorldPosition(new THREE.Vector3());
        c2.position.set(testaPos.x, testaPos.y + 0.03, testaPos.z + 0.75);
        c2.lookAt(testaPos.x, testaPos.y + 0.02, testaPos.z);
        r2.render(scene, c2);
        const png = r2.domElement.toDataURL('image/png');
        r2.dispose();
        r2.forceContextLoss();
        await fetch('/api/avatar/miniatura', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ file: avatarNome, png })
        });
        const b = document.querySelector(`.av[data-file="${CSS.escape(avatarNome)}"] .foto`);
        if (b) b.outerHTML = `<img class="foto" src="${png}" alt="">`;
      } catch (e) {
        console.log('miniatura non creata', e);
      }
    }, 800);
  }

  return { vrm, mixer, idle, loader };
}

// ------------------------------------------------------------------------------------------
// Sguardo: le pupille guardano chi osserva (la telecamera), come fa il segnante nei video,
// anche quando la testa gira.
// Calcolo fatto qui, senza il lookAt di three-vrm (con questi avatar dava risultati diversi da
// un avatar all'altro): a ogni fotogramma, DOPO l'animazione, si misura dove sta la telecamera
// rispetto alla testa (destra/sinistra = yaw, su/giu' = pitch) e si muovono gli occhi:
//   - avatar con le ossa degli occhi (Luca): si ruotano le ossa;
//   - gli altri: espressioni lookLeft / lookRight / lookUp / lookDown (forme del viso).
// Indirizzo con ?occhi=inverti : inverte destra/sinistra (avatar con le forme a specchio).
// Indirizzo con ?occhi=prova  : scrive nella console (F12) gli angoli calcolati.
// ------------------------------------------------------------------------------------------
const OCCHI_MAX = 30;          // gradi: a questo angolo gli occhi sono al massimo
const OCCHI_OSSA_MAX = 25;     // rotazione massima delle ossa degli occhi
function attivaSguardo(vrm) {
  const la = vrm.lookAt;
  const par = new URLSearchParams(location.search).get('occhi');
  const segno = par === 'inverti' ? -1 : 1;
  const h = vrm.humanoid;
  const testa = h.getNormalizedBoneNode('head');
  if (!testa) return;
  const occhi = ['leftEye', 'rightEye'].map(n => h.getNormalizedBoneNode(n)).filter(Boolean);
  const espr = vrm.expressionManager;
  const haForme = espr && ['lookLeft', 'lookRight'].some(n => espr.getExpression(n));
  const modo = occhi.length === 2 ? 'ossa degli occhi' : haForme ? 'espressioni' : null;
  console.log('sguardo:', modo || 'questo avatar non puo\' muovere gli occhi');
  if (!modo) return;

  if (la) { la.autoUpdate = false; la.target = null; }     // il lookAt di three-vrm resta spento
  const qT = new THREE.Quaternion(), pT = new THREE.Vector3(), cam = new THREE.Vector3();
  const offset = new THREE.Vector3(0, 0.07, 0.08);         // tra gli occhi, rispetto all'osso testa
  const clamp = (x, a) => Math.max(-a, Math.min(a, x));
  let conta = 0;

  function aggiorna() {
    testa.getWorldQuaternion(qT);
    testa.getWorldPosition(pT);
    pT.add(offset.clone().applyQuaternion(qT));
    camera.getWorldPosition(cam);
    // direzione della telecamera nel sistema della testa: +x = sinistra dell'avatar, +y = su,
    // +z = davanti (avatar VRM 1.0)
    const d = cam.sub(pT).applyQuaternion(qT.clone().invert());
    const yaw = segno * THREE.MathUtils.radToDeg(Math.atan2(d.x, d.z));    // >0 = a sinistra
    const pitch = THREE.MathUtils.radToDeg(Math.atan2(d.y, Math.hypot(d.x, d.z)));  // >0 = su
    if (par === 'prova' && conta++ % 30 === 0) console.log('sguardo yaw', yaw.toFixed(1), 'pitch', pitch.toFixed(1));
    if (modo === 'ossa degli occhi') {
      const e = new THREE.Euler(THREE.MathUtils.degToRad(-clamp(pitch, OCCHI_OSSA_MAX)),
                                THREE.MathUtils.degToRad(clamp(yaw, OCCHI_OSSA_MAX)), 0, 'YXZ');
      for (const o of occhi) o.quaternion.setFromEuler(e);
    } else {
      const w = x => Math.min(1, Math.max(0, x / OCCHI_MAX));
      espr.setValue('lookLeft', w(yaw));
      espr.setValue('lookRight', w(-yaw));
      if (espr.getExpression('lookUp')) espr.setValue('lookUp', w(pitch));
      if (espr.getExpression('lookDown')) espr.setValue('lookDown', w(-pitch));
    }
  }
  // va eseguito dopo l'animazione e prima che le espressioni vengano applicate: si aggancia
  // a vrm.update(), che fa  ossa -> lookAt -> espressioni
  const orig = vrm.update.bind(vrm);
  vrm.update = (dt) => {
    try { vrm.scene.updateMatrixWorld(true); aggiorna(); } catch (e) { /* niente */ }
    orig(dt);
  };
}
