import * as THREE from 'three';

// Impedisce a gomito, avambraccio e mano di entrare nel busto.
// Il busto è approssimato con un cilindro ellittico agganciato all'osso
// chest/upperChest (normalizzato). Va chiamato DOPO mixer.update()
// e PRIMA di vrm.update(), perché lavora sulle ossa normalizzate.
//
// opzioni (frazioni della distanza tra le due spalle):
//   larghezza  semiasse laterale del busto      (default 0.42)
//   profondita semiasse avanti/dietro del busto (default 0.30)
//   margine    distanza minima dalla superficie (default 0.05)
//   debug      true = mostra il cilindro in wireframe
export function creaAntiCompenetrazione(vrm, opz = {}) {
  const h = vrm.humanoid;
  const N = n => h.getNormalizedBoneNode(n);
  const torso = N('upperChest') || N('chest') || N('spine');
  const hips = N('hips');
  const collo = N('neck') || N('head');
  if (!torso || !hips || !collo || !N('leftUpperArm') || !N('rightUpperArm')) {
    return { correggi() {}, attivo: false };
  }

  const radice = hips.parent;
  vrm.scene.updateMatrixWorld(true);

  // Misure in coordinate locali del busto (indipendenti dalla scala dell'avatar)
  const inv = new THREE.Matrix4().copy(torso.matrixWorld).invert();
  const loc = o => o.getWorldPosition(new THREE.Vector3()).applyMatrix4(inv);
  const spalle = loc(N('leftUpperArm')).distanceTo(loc(N('rightUpperArm')));
  const A = spalle * (opz.larghezza ?? 0.42);
  const B = spalle * (opz.profondita ?? 0.30);
  const M = opz.margine ?? 0.05;
  const yMin = loc(hips).y - spalle * 0.15;
  const yMax = loc(collo).y;
  // VRM 0.x guarda verso -Z, VRM 1.0 verso +Z
  const avanti = vrm.meta && vrm.meta.metaVersion === '0' ? -1 : 1;

  if (opz.debug) {
    const alt = yMax - yMin;
    const cil = new THREE.Mesh(
      new THREE.CylinderGeometry(1, 1, alt, 24, 1, true),
      new THREE.MeshBasicMaterial({ color: 0xff0044, wireframe: true })
    );
    cil.scale.set(A, 1, B);
    cil.position.y = (yMin + yMax) / 2;
    torso.add(cil);
  }

  const lati = ['left', 'right'].map(s => ({
    spalla: N(s + 'UpperArm'),
    gomito: N(s + 'LowerArm'),
    mano: N(s + 'Hand'),
    dito: N(s + 'MiddleDistal') || N(s + 'IndexDistal') || null
  })).filter(l => l.spalla && l.gomito && l.mano);

  const p = new THREE.Vector3(), t = new THREE.Vector3(), s = new THREE.Vector3();
  const v1 = new THREE.Vector3(), v2 = new THREE.Vector3();
  const qW = new THREE.Quaternion(), qP = new THREE.Quaternion(), qPi = new THREE.Quaternion();
  const peggiore = new THREE.Vector3(), bersaglio = new THREE.Vector3();

  // Restituisce la penetrazione (0 = fuori) e scrive il punto corretto in `out`
  function penetrazione(pl, out) {
    if (pl.y < yMin || pl.y > yMax) return 0;
    const d = (pl.x / A) ** 2 + (pl.z / B) ** 2;
    const lim = (1 + M) ** 2;
    if (d >= lim) return 0;
    if (d < 1e-6) {
      out.set(pl.x, pl.y, avanti * B * (1 + M));
    } else {
      const k = (1 + M) / Math.sqrt(d);
      out.set(pl.x * k, pl.y, pl.z * k);
    }
    return 1 - d / lim;
  }

  function correggi() {
    radice.updateMatrixWorld(true);
    for (const l of lati) {
      for (let iter = 0; iter < 3; iter++) {
        inv.copy(torso.matrixWorld).invert();
        let max = 0;
        const punti = [l.gomito, null, l.mano, l.dito];
        for (const o of punti) {
          if (o) o.getWorldPosition(p);
          else p.copy(l.gomito.getWorldPosition(v1)).lerp(l.mano.getWorldPosition(v2), 0.5);
          p.applyMatrix4(inv);
          const pen = penetrazione(p, t);
          if (pen > max) { max = pen; peggiore.copy(p); bersaglio.copy(t); }
        }
        if (max === 0) break;

        // Ruota la spalla in modo che il punto peggiore finisca sulla superficie
        peggiore.applyMatrix4(torso.matrixWorld);
        bersaglio.applyMatrix4(torso.matrixWorld);
        l.spalla.getWorldPosition(s);
        v1.subVectors(peggiore, s).normalize();
        v2.subVectors(bersaglio, s).normalize();
        qW.setFromUnitVectors(v1, v2);

        l.spalla.parent.getWorldQuaternion(qP);
        qPi.copy(qP).invert();
        // locale_nuovo = P⁻¹ · qW · P · locale
        l.spalla.quaternion.premultiply(qPi.multiply(qW).multiply(qP));
        l.spalla.updateMatrixWorld(true);
      }
    }
  }

  return { correggi, attivo: true };
}
