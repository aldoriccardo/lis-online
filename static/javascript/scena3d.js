import * as THREE from 'three';

const $ = id => document.getElementById(id);
const canvas = $('stage');

export const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

export const scene = new THREE.Scene();
export const camera = new THREE.PerspectiveCamera(22, 4 / 3, 0.1, 20);

// Illuminazione
scene.add(new THREE.HemisphereLight(0xffffff, 0x667788, 2.2));
const key = new THREE.DirectionalLight(0xffffff, 2.5);
key.position.set(1, 2, 3);
scene.add(key);

const fill = new THREE.DirectionalLight(0xffffff, 1.5);
fill.position.set(0, 1, 3);
scene.add(fill);

export const timer = new THREE.Timer();

export function resize() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2)); // Mantiene l'avatar nitido
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
addEventListener('resize', resize);
resize();

// ---------------------------------------------------------------- Gestione dello Sfondo
export function inizializzaSfondo() {
  const selectSfondo = $('scelta_sfondo');
  if (!selectSfondo || !canvas) return;

  const sfondoSalvato = localStorage.getItem('sfondo_scelto') || 'finestra_piccola.png';
  selectSfondo.value = sfondoSalvato;
  canvas.style.backgroundImage = `url('/static/sfondi/${sfondoSalvato}')`;

  selectSfondo.onchange = () => {
    const nuovoSfondo = selectSfondo.value;
    canvas.style.backgroundImage = `url('/static/sfondi/${nuovoSfondo}')`;
    try { localStorage.setItem('sfondo_scelto', nuovoSfondo); } catch (e) {}
  };
}

// Inizializza lo sfondo all'avvio della scena
inizializzaSfondo();