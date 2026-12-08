// specchio_mano.js - fa eseguire all'avatar ogni segno con la mano dominante scelta.
//
// Ogni lingua ha in static/vrma/<lingua>/_mano.json la mano con cui e' fatto ogni segno
// (lo crea lis_avatar/crea_mappa_mano.py dai JSON di MediaPipe). Se un segno e' fatto con
// la mano opposta a quella voluta, la sua animazione viene ribaltata destra<->sinistra
// al momento, nel browser: non serve rifare ne' i JSON ne' i .vrma.
//
// Mano voluta (in ordine di priorita'):
//   1) indirizzo:   ?mano=SX  oppure  ?mano=DX   (solo per quella pagina)
//   2) MANO_PREDEFINITA qui sotto
import * as THREE from 'three';

export const MANO_PREDEFINITA = { lis: 'DX', _altre: 'DX' };

// Quando ribaltare i segni destra<->sinistra, lingua per lingua:
//   'sempre' = i video sono fatti con la mano sinistra (segnante mancino o video specchiato):
//              ogni segno viene ribaltato
//   'mai'    = i segni restano come nel video
//   'mappa'  = decide segno per segno il file _mano.json della lingua (se c'e')
// Per cambiare una lingua scrivere il suo codice e il modo, per esempio:  dgs: 'sempre',
export const RIBALTA = { lsf: 'sempre', _altre: 'mai' };
// Per provare senza cambiare questo file, aggiungere all'indirizzo della pagina:
//   ?specchia=dgs        (ribalta sempre solo il tedesco; piu' lingue: ?specchia=dgs,lse)
//   ?specchia=nessuna    (non ribalta nessuna lingua)
//   ?specchia=mappa      (tutte le lingue come prima: segno per segno con _mano.json)

const QS = new URLSearchParams(location.search);

function leggiLS(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function scriviLS(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* niente */ } }

export function linguaDaCartella(cartella) {
  const c = (cartella || '').replace(/\/+$/, '');
  return c || 'lis';
}

export function manoVoluta(lingua) {
  // La scelta NON viene piu' salvata nel browser: una vecchia prova con ?mano=SX restava
  // memorizzata e faceva segnare con la sinistra anche senza volerlo.
  const q = (QS.get('mano') || '').toUpperCase();
  if (q === 'SX' || q === 'DX') return q;
  return MANO_PREDEFINITA[lingua] || MANO_PREDEFINITA._altre;
}

export function impostaMano(lingua, mano) { scriviLS('lis_mano_' + lingua, mano); }

function modoRibalta(lingua) {
  const q = QS.get('specchia');
  if (q !== null) {
    const v = q.toLowerCase();
    if (v === 'mappa') return 'mappa';
    return v.split(/[,\s]+/).includes(lingua) ? 'sempre' : 'mai';
  }
  return RIBALTA[lingua] || RIBALTA._altre;
}

// Per le lingue 'sempre' ogni segno risulta fatto con la sinistra ('SX'): se la mano voluta e' la
// destra, retargeting_avatar.js lo ribalta.
const TUTTI_SX = new Proxy({}, { get: (o, k) => (typeof k === 'string' ? 'SX' : undefined) });

const mappe = new Map();
export async function caricaMappaMano(cartella) {
  const modo = modoRibalta(linguaDaCartella(cartella));
  if (modo === 'sempre') return TUTTI_SX;
  if (modo === 'mai') return {};
  if (!mappe.has(cartella)) {
    mappe.set(cartella, fetch(`/static/vrma/${cartella}_mano.json`, { cache: 'no-cache' })
      .then(r => (r.ok ? r.json() : {}))
      .then(j => j.segni || j || {})
      .catch(() => ({})));
  }
  return mappe.get(cartella);
}

const OSSA_STANDARD = ['Shoulder', 'UpperArm', 'LowerArm', 'Hand', 'UpperLeg', 'LowerLeg', 'Foot', 'Toes', 'Eye',
  'ThumbMetacarpal', 'ThumbProximal', 'ThumbDistal', 'IndexProximal', 'IndexIntermediate', 'IndexDistal',
  'MiddleProximal', 'MiddleIntermediate', 'MiddleDistal', 'RingProximal', 'RingIntermediate', 'RingDistal',
  'LittleProximal', 'LittleIntermediate', 'LittleDistal'].flatMap(n => ['left' + n, 'right' + n]);

const scambia = s => s.replace(/left|Left|right|Right/g,
  m => ({ left: 'right', Left: 'Right', right: 'left', Right: 'Left' })[m]);

// Coppie di nomi dei nodi dell'avatar: osso sinistro <-> osso destro, espressioni ...Left <-> ...Right
// cache per avatar: l'oggetto VRM di three-vrm NON ha userData, quindi si usa una WeakMap
const _cacheCoppie = new WeakMap();

function coppie(vrm) {
  if (_cacheCoppie.has(vrm)) return _cacheCoppie.get(vrm);
  const nodi = new Map();
  const h = vrm.humanoid;
  const ossa = Object.keys(h.humanBones || {}).length ? Object.keys(h.humanBones) : OSSA_STANDARD;
  for (const osso of ossa) {
    const a = h.getNormalizedBoneNode(osso);
    const b = h.getNormalizedBoneNode(scambia(osso));
    if (a && b) nodi.set(a.name, b.name);
  }
  const espr = new Map();
  const em = vrm.expressionManager;
  if (em && em.getExpressionTrackName) {
    for (const e of em.expressions || []) {
      const nome = e.expressionName;
      const altro = scambia(nome);
      if (altro !== nome && em.getExpression(altro)) {
        espr.set(em.getExpressionTrackName(nome), em.getExpressionTrackName(altro));
      }
    }
  }
  const r = { nodi, espr };
  _cacheCoppie.set(vrm, r);
  return r;
}

// Ribalta un clip destra<->sinistra. Le ossa "normalizzate" di three-vrm hanno la posa di riposo
// senza rotazioni, quindi lo specchio sul piano x=0 e':
//   rotazione (x, y, z, w) -> (x, -y, -z, w)   sull'osso opposto
//   posizione (x, y, z)    -> (-x, y, z)
export function specchiaClip(clip, vrm) {
  const { nodi, espr } = coppie(vrm);
  const tracce = clip.tracks.map(t => {
    const i = t.name.lastIndexOf('.');
    const nodo = t.name.slice(0, i), prop = t.name.slice(i + 1);
    const v = Float32Array.from(t.values);
    let nome = t.name;
    if (prop === 'quaternion') {
      for (let k = 0; k < v.length; k += 4) { v[k + 1] = -v[k + 1]; v[k + 2] = -v[k + 2]; }
      if (nodi.has(nodo)) nome = nodi.get(nodo) + '.quaternion';
    } else if (prop === 'position') {
      for (let k = 0; k < v.length; k += 3) v[k] = -v[k];
      if (nodi.has(nodo)) nome = nodi.get(nodo) + '.position';
    } else if (espr.has(nodo)) {
      nome = espr.get(nodo) + '.' + prop;
    }
    const nuova = t.clone();
    nuova.name = nome;
    nuova.values = v;
    return nuova;
  });
  return new THREE.AnimationClip(clip.name + '_specchio', clip.duration, tracce);
}

// Mano con cui e' fatto un segno, secondo la mappa: 'SX', 'DX' oppure null (a due mani / incerto / sconosciuto)
export function manoDelSegno(mappa, file, fiduciaMinima = 0.3) {
  const r = mappa && mappa[file];
  if (!r) return null;
  const mano = typeof r === 'string' ? r : r.mano;
  const fid = typeof r === 'string' ? 1 : (r.fiducia ?? 1);
  return (mano === 'SX' || mano === 'DX') && fid >= fiduciaMinima ? mano : null;
}
