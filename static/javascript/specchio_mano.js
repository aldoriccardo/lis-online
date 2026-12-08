// specchio_mano.js - fa eseguire all'avatar ogni segno con la mano dominante scelta.
//
// Ogni lingua ha in static/vrma/<lingua>/_mano.json la mano con cui e' fatto ogni segno
// (lo crea lis_avatar/crea_mappa_mano.py dai JSON di MediaPipe). Se un segno e' fatto con
// la mano opposta a quella voluta, la sua animazione viene ribaltata destra<->sinistra
// al momento, nel browser: non serve rifare ne' i JSON ne' i .vrma.
//
// Mano voluta (in ordine di priorita'):
//   1) indirizzo:   ?mano=SX  oppure  ?mano=DX   (resta salvata nel browser)
//   2) scelta salvata nel browser (localStorage "lis_mano_<lingua>")
//   3) MANO_PREDEFINITA qui sotto
import * as THREE from 'three';

export const MANO_PREDEFINITA = { lis: 'DX', _altre: 'DX' };

// Lingue i cui video sono TUTTI fatti con la mano sinistra (segnante mancino o video specchiato):
// per queste ogni segno viene ribaltato, senza guardare _mano.json.
// Per aggiungere una lingua scrivere il suo codice tra apici, per esempio: ['lsf', 'dgs']
export const LINGUE_MANCINE = ['lsf'];
// Per provare senza cambiare questo file, aggiungere all'indirizzo della pagina:
//   ?specchia=dgs        (ribalta solo il tedesco; piu' lingue: ?specchia=dgs,lse)
//   ?specchia=nessuna    (non ribalta nessuna lingua)

const QS = new URLSearchParams(location.search);

function leggiLS(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function scriviLS(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* niente */ } }

export function linguaDaCartella(cartella) {
  const c = (cartella || '').replace(/\/+$/, '');
  return c || 'lis';
}

export function manoVoluta(lingua) {
  const q = (QS.get('mano') || '').toUpperCase();
  if (q === 'SX' || q === 'DX') { scriviLS('lis_mano_' + lingua, q); return q; }
  const s = leggiLS('lis_mano_' + lingua);
  if (s === 'SX' || s === 'DX') return s;
  return MANO_PREDEFINITA[lingua] || MANO_PREDEFINITA._altre;
}

export function impostaMano(lingua, mano) { scriviLS('lis_mano_' + lingua, mano); }

function linguaMancina(lingua) {
  const q = QS.get('specchia');
  const elenco = q !== null ? q.toLowerCase().split(/[,\s]+/) : LINGUE_MANCINE;
  return elenco.includes(lingua);
}

// Per le lingue mancine ogni segno risulta fatto con la sinistra ('SX'): se la mano voluta e' la
// destra, retargeting_avatar.js lo ribalta.
const TUTTI_SX = new Proxy({}, { get: (o, k) => (typeof k === 'string' ? 'SX' : undefined) });

const mappe = new Map();
export async function caricaMappaMano(cartella) {
  if (linguaMancina(linguaDaCartella(cartella))) return TUTTI_SX;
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
