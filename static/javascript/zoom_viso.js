/* zoom_viso.js
   Pulsante "Ingrandisci viso" (solo pagina /lis per PC).
   Ingrandisce la vista sul busto e sul viso dell'avatar per vedere meglio
   le espressioni. Ricliccando si torna alla vista normale.
   Non sposta la telecamera: ritaglia e ingrandisce una parte dell'inquadratura
   (camera.setViewOffset), quindi non disturba le animazioni. */
import * as THREE from 'three';
import { camera } from './scena3d.js';

const ZOOM = 2;                     // 2 = due volte più grande
const CHIAVE = 'zoom_viso';
const btn = document.getElementById('zoom_viso');

let attivo = false;

// Cerca l'osso della testa dentro l'avatar caricato
function trovaTesta() {
  const radice = window.lis?.mixer?.getRoot?.();
  if (!radice) return null;
  let testa = null;
  radice.traverse(o => {
    if (testa || !o.isBone) return;
    if (/(^|[_:.\s])head$/i.test(o.name)) testa = o;
  });
  return testa;
}

// Punto da mettere al centro: tra il viso e le spalle (in coordinate 0..1 dall'alto)
function centroVerticale() {
  const testa = trovaTesta();
  if (!testa) return 0.36;          // valore di riserva se non trova la testa
  const p = testa.getWorldPosition(new THREE.Vector3());
  p.y -= 0.05;                      // un po' sotto la testa: si vedono anche spalle e mani vicino al viso
  camera.updateMatrixWorld();
  const ndc = p.clone().project(camera);  // da -1 (basso) a +1 (alto)
  return (1 - ndc.y) / 2;
}

function applica() {
  camera.clearViewOffset();
  if (attivo) {
    const lato = 1 / ZOOM;
    let cy = centroVerticale() - lato / 2;
    cy = Math.min(Math.max(cy, 0), 1 - lato);   // non uscire dall'inquadratura
    camera.setViewOffset(1, 1, (1 - lato) / 2, cy, lato, lato);
  }
  camera.updateProjectionMatrix();
  btn.textContent = attivo ? '🔍 Vista normale' : '🔍 Ingrandisci viso';
  btn.setAttribute('aria-pressed', String(attivo));
}

btn.onclick = () => {
  attivo = !attivo;
  try { localStorage.setItem(CHIAVE, attivo ? '1' : '0'); } catch (e) {}
  applica();
};

// Se l'ultima volta era ingrandito, lo rimette così appena l'avatar è pronto
// (cambiando avatar la pagina si ricarica)
let tentativi = 0;
(function aspetta() {
  if (window.lis?.ready || tentativi++ > 600) {
    attivo = localStorage.getItem(CHIAVE) === '1';
    applica();
  } else setTimeout(aspetta, 100);
})();
