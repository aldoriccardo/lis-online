// Percorsi forniti dal server (unlis/__init__.py)
const CFG = window.UNLIS_CONFIG;
// lingue visibili (unlis/lingue_unlis.json): per ora LIS e LIS italiano labiale
const LINGUE = CFG.lingue || [];
const LS_LINGUA = "unlis_lingua";
let L = LINGUE.find((x) => x.codice === new URLSearchParams(location.search).get("lingua"))
     || LINGUE.find((x) => x.codice === localStorage.getItem(LS_LINGUA)) || LINGUE[0];
const MP_VER = "0.10.14";
const MP_BASE = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${MP_VER}`;
const MODELS = CFG.modelli;
const PROC_DT = 1000 / LIS.FPS;   // elaborazione a 15 fps, come i modelli del dizionario

const $ = (id) => document.getElementById(id);
const video = $("video"), canvas = $("overlay"), ctx = canvas.getContext("2d");
const out = $("out"), statusEl = $("status");

let templates = null, rec = null, poseLm = null, handLm = null;
let userEx = [];          // esempi registrati: { id, gloss, frames, date }
let recState = null;      // registrazione in corso
let running = false, mode = null, stream = null, lastProc = -1, lastTs = 0, frames = 0, fpsT0 = 0;

function setStatus(msg, err = false) { statusEl.textContent = msg; statusEl.classList.toggle("err", err); }

// ------------------------------------------------------------- riconoscitore
let argomenti = {};       // { "colori": ["ROSSO", ...], ... } da dati/argomenti.json

function allTemplates() {
  // dizionario v2: conserva forme tipo e raggi; gli esempi registrati vengono codificati al volo
  let lista = templates.templates.concat(userEx);
  const arg = $("argomento").value;
  if (arg && argomenti[arg]) {
    // l'argomento "base" (pronomi, domande, verbi comuni) si aggiunge sempre a quello scelto:
    // senza di loro non si fanno frasi
    const ok = new Set(argomenti[arg].concat(arg !== "base" && $("conBase").checked ? (argomenti.base || []) : []).map(normGloss));
    lista = lista.filter((t) => ok.has(normGloss(t.gloss || t.id)));
  }
  return { ...templates, templates: lista };
}

async function loadArgomenti() {
  argomenti = {};
  const sel = $("argomento");
  sel.length = 1;               // resta solo "tutti i segni"
  sel.value = "";
  try {
    const r = await fetch(L.argomenti, { cache: "no-cache" });
    if (!r.ok) return;
    argomenti = await r.json();
  } catch (e) { return; }
  for (const nome of Object.keys(argomenti).sort()) {
    const o = document.createElement("option");
    o.value = nome; o.textContent = `${nome} (${argomenti[nome].length} segni)`;
    sel.appendChild(o);
  }
  // il vocabolario di riconoscimento (parole con piu' attori, creato in /unlis/attori) e' il punto di partenza
  if (argomenti.riconoscimento) { sel.value = "riconoscimento"; $("conBase").checked = false; }
}

function buildRecognizer() {
  if (!templates) return;
  rec = new LIS.Recognizer(allTemplates(), {
    threshold: parseFloat($("thr").value),
    hand: $("hand").value,
    onSign: onSign,
  });
}

function scriviGlossa(g) {
  const sep = out.value && !/\s$/.test(out.value) ? " " : "";
  out.value += sep + g;
  out.scrollTop = out.scrollHeight;
}

// dizionario_lis (piu' attori per parola): stesso PC, porta 5003. Si puo' cambiare con ?diz=http://...
const DIZ_URL = new URLSearchParams(location.search).get("diz") || CFG.dizionario_link;   // dizionario dentro l'app (solo sul PC)
function linkDizionario(gloss) {
  if (!DIZ_URL) return document.createTextNode("");
  const a = document.createElement("a");
  a.href = `${DIZ_URL}?parola=${encodeURIComponent(String(gloss).toLowerCase())}`;
  a.target = "dizionario_lis";
  a.rel = "noopener";
  a.textContent = " 📖";
  a.title = `Apri «${gloss}» nel dizionario: tutti gli attori di questo segno`;
  a.style.textDecoration = "none";
  return a;
}

function onSign(s) {
  scriviGlossa(s.gloss);
  const li = document.createElement("li");
  li.textContent = `${s.gloss}  ·  ${s.score.toFixed(2)}` + (s.second != null ? `  (2°: ${s.second.toFixed(2)})` : "");
  li.appendChild(linkDizionario(s.gloss));
  $("log").prepend(li);
}

function showCands(top) {
  const thr = rec.threshold;
  $("cands").innerHTML = top.map((c) => {
    // punteggio enorme = il confronto con quel segno non e' ancora arrivato in fondo (troppi pochi fotogrammi)
    const incompleto = !(c.score < 1e5);
    const w = incompleto ? 0 : Math.max(0, Math.min(100, (1 - c.score / (thr * 2)) * 100));
    const s = incompleto ? "—" : c.score.toFixed(2);
    return `<li class="${c.score < thr ? "ok" : ""}" data-gloss="${c.gloss}" title="Clicca per aggiungere ${c.gloss}" style="cursor:pointer"><div class="g"><i style="width:${w}%"></i><span>${c.gloss}</span></div><div class="s">${s}</div></li>`;
  }).join("");
}

async function loadTemplates(src) {
  try {
    templates = typeof src === "string" ? await (await fetch(src, { cache: "no-cache" })).json() : JSON.parse(await src.text());
    buildRecognizer();
    return true;
  } catch (e) {
    templates = null; rec = null;
    setStatus(L && L.pronta === false ? `Per ${L.sigla} il dizionario dei segni non è ancora pronto.`
      : "Dizionario dei segni non trovato: mettilo in unlis/dati/dizionario_unlis.json, oppure caricalo da Strumenti di prova.", true);
    return false;
  }
}

// ------------------------------------------------------------- MediaPipe
async function loadMediaPipe() {
  const { FilesetResolver, PoseLandmarker, HandLandmarker } = await import(`${MP_BASE}/vision_bundle.mjs`);
  const fileset = await FilesetResolver.forVisionTasks(`${MP_BASE}/wasm`);
  const make = async (delegate) => {
    poseLm = await PoseLandmarker.createFromOptions(fileset, {
      baseOptions: { modelAssetPath: MODELS.pose, delegate },
      runningMode: "VIDEO", numPoses: 1,
      minPoseDetectionConfidence: 0.5, minPosePresenceConfidence: 0.5, minTrackingConfidence: 0.5,
    });
    handLm = await HandLandmarker.createFromOptions(fileset, {
      baseOptions: { modelAssetPath: MODELS.hand, delegate },
      runningMode: "VIDEO", numHands: 2,
      minHandDetectionConfidence: 0.3, minHandPresenceConfidence: 0.3, minTrackingConfidence: 0.3,
    });
  };
  try { await make("GPU"); } catch (e) { console.warn("GPU non disponibile, uso CPU", e); await make("CPU"); }
}

// stessa logica di estrai_landmarks.py: mani assegnate con i polsi della posa
function toFrame(pose, hands, w, h) {
  const a = w / h;
  const P = (pt) => [pt.x * a, pt.y];
  const p = [...P(pose[11]), ...P(pose[12]), ...P(pose[15]), ...P(pose[16])];
  const flat = (hl) => hl.flatMap((pt) => [pt.x * a, pt.y]);
  let l = null, r = null;
  const dist = (hl, k) => Math.hypot((hl[0].x - pose[k].x) * a, hl[0].y - pose[k].y);
  if (hands.length === 1) {
    if (dist(hands[0], 15) <= dist(hands[0], 16)) l = hands[0]; else r = hands[0];
  } else if (hands.length >= 2) {
    const [x, y] = hands;
    if (dist(x, 15) + dist(y, 16) <= dist(x, 16) + dist(y, 15)) { l = x; r = y; } else { l = y; r = x; }
  }
  return { p, l: l && flat(l), r: r && flat(r) };
}

// ------------------------------------------------------------- disegno
const HAND_EDGES = [[0,1],[1,2],[2,3],[3,4],[0,5],[5,6],[6,7],[7,8],[5,9],[9,10],[10,11],[11,12],[9,13],[13,14],[14,15],[15,16],[13,17],[17,18],[18,19],[19,20],[0,17]];
const POSE_EDGES = [[11,12],[11,13],[13,15],[12,14],[14,16],[11,23],[12,24],[23,24]];

function draw(pose, hands) {
  const vw = video.videoWidth, vh = video.videoHeight;
  if (canvas.width !== vw || canvas.height !== vh) { canvas.width = vw; canvas.height = vh; }
  ctx.clearRect(0, 0, vw, vh);
  ctx.lineWidth = Math.max(2, vw / 320);
  const line = (pts, edges, col) => {
    ctx.strokeStyle = col; ctx.beginPath();
    for (const [i, j] of edges) { ctx.moveTo(pts[i].x * vw, pts[i].y * vh); ctx.lineTo(pts[j].x * vw, pts[j].y * vh); }
    ctx.stroke();
  };
  if (pose) line(pose, POSE_EDGES, "rgba(255,255,255,.65)");
  for (const h of hands) line(h, HAND_EDGES, "#FF8FA3");
}

// ------------------------------------------------------------- ciclo
function loop() {
  if (!running) return;
  const now = performance.now();
  const ready = video.readyState >= 2 && !video.paused && !video.ended;
  if (ready && now - lastProc >= PROC_DT * 0.95) {
    lastProc = now;
    const ts = Math.max(lastTs + 1, Math.round(now));
    lastTs = ts;
    const pr = poseLm.detectForVideo(video, ts);
    const hr = handLm.detectForVideo(video, ts);
    const pose = pr.landmarks && pr.landmarks[0];
    const hands = hr.landmarks || [];
    draw(pose, hands);
    const fr = pose ? toFrame(pose, hands, video.videoWidth, video.videoHeight) : null;
    if (recState) recordFrame(fr, now);
    else if (fr) showCands(rec.push(fr));
    else rec.push(null);
    frames++;
    if (now - fpsT0 > 1000) {
      setStatus(`${mode === "cam" ? (registratore ? "Registrazione" : "Telecamera") : "Video"}: ${frames} fotogrammi al secondo, ${rec.tpls.length} segni nel dizionario` + (pose ? "." : ". Nessuna persona inquadrata."));
      frames = 0; fpsT0 = now;
    }
  }
  if (mode === "file" && video.ended) { rec.flush(); stop(); setStatus("Video terminato."); return; }
  requestAnimationFrame(loop);
}

function start(m) {
  mode = m; running = true; lastProc = -1; fpsT0 = performance.now(); frames = 0;
  $("hint").style.display = "none";
  $("stage").classList.toggle("mirror", m === "cam" && facing === "user");
  $("btnStop").disabled = false;
  $("btnPause").disabled = false; $("btnPause").textContent = "Pausa";
  buildRecognizer();
  requestAnimationFrame(loop);
}

function cancelRecording() {
  if (!recState) return;
  recState = null;
  $("count").style.display = "none";
  $("btnRec").disabled = false;
  exStatus("Registrazione annullata.", true);
}

// ------------------------------------------------------------- analisi di un video caricato
/*
 * I video caricati NON vengono analizzati "in diretta": il video viene fermato e portato
 * avanti fotogramma per fotogramma a 15 fps esatti (LIS.FPS), aspettando ogni volta che
 * MediaPipe e il confronto con il dizionario abbiano finito. Cosi' il risultato non dipende
 * dalla velocita' del computer: in diretta un PC lento elaborava pochi fotogrammi al secondo
 * e nessun segno del dizionario riusciva a "completarsi" (punteggi di milioni).
 */
let filePaused = false;

/** Svuota trascrizione, candidati e segni riconosciuti (a ogni nuova analisi). */
function pulisci() {
  out.value = "";
  $("log").innerHTML = "";
  $("cands").innerHTML = "";
}

/** Rivede il video caricato, alla velocita' scelta, senza rifare il riconoscimento. */
function riproduci() {
  if (mode === "file" || mode === "cam" || !video.src) return;
  mode = "play"; running = false;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  $("hint").style.display = "none";
  $("stage").classList.remove("mirror");
  $("btnStop").disabled = false;
  $("btnPause").disabled = false; $("btnPause").textContent = "Pausa";
  video.currentTime = 0;
  video.playbackRate = parseFloat($("rate").value);
  video.onended = () => {
    if (mode !== "play") return;
    mode = null;
    $("btnPause").disabled = true; $("btnStop").disabled = true;
    setStatus("Riproduzione terminata. Puoi rivederlo o rifare il riconoscimento.");
  };
  video.play();
  setStatus("Riproduzione del video (il riconoscimento non viene rifatto).");
}

function seekTo(t) {
  return new Promise((res) => {
    const done = () => { video.removeEventListener("seeked", done); res(); };
    video.addEventListener("seeked", done);
    video.currentTime = t;
  });
}

async function analizzaVideo() {
  mode = "file"; running = true; filePaused = false;
  pulisci();
  $("btnPlay").disabled = true; $("btnAgain").disabled = true;
  $("hint").style.display = "none";
  $("stage").classList.remove("mirror");
  $("btnStop").disabled = false;
  $("btnPause").disabled = false; $("btnPause").textContent = "Pausa";
  buildRecognizer();
  video.pause();
  const dur = video.duration;
  const n = Math.max(1, Math.floor(dur * LIS.FPS));
  const step = Math.round(1000 / LIS.FPS);
  const t0 = performance.now();
  let conPersona = 0;
  for (let k = 0; k < n; k++) {
    while (filePaused && running) await new Promise((r) => setTimeout(r, 100));
    if (!running) { $("btnPlay").disabled = false; $("btnAgain").disabled = false; return; }
    await seekTo(Math.min(dur - 0.001, k / LIS.FPS + 0.001));
    const ts = lastTs + step;
    lastTs = ts;
    const pr = poseLm.detectForVideo(video, ts);
    const hr = handLm.detectForVideo(video, ts);
    const pose = pr.landmarks && pr.landmarks[0];
    const hands = hr.landmarks || [];
    draw(pose, hands);
    const fr = pose ? toFrame(pose, hands, video.videoWidth, video.videoHeight) : null;
    if (fr) { conPersona++; showCands(rec.push(fr)); } else rec.push(null);
    if (k % 5 === 0 || k === n - 1) {
      const sec = (performance.now() - t0) / 1000;
      setStatus(`Analisi del video: fotogramma ${k + 1} di ${n} (${Math.round(100 * (k + 1) / n)}%), ` +
                `${((k + 1) / sec).toFixed(1)} fotogrammi elaborati al secondo.`);
    }
    // lascia respirare la pagina (disegno, pulsanti)
    await new Promise((r) => setTimeout(r, 0));
  }
  rec.flush();   // scrive l'eventuale ultimo segno in attesa
  running = false;
  mode = null;
  $("btnStop").disabled = true;
  $("btnPause").disabled = true;
  $("btnPlay").disabled = false; $("btnAgain").disabled = false;
  setStatus(`Video analizzato: ${n} fotogrammi a ${LIS.FPS} fps, persona vista in ${conPersona}.` +
            (out.value ? "" : " Nessun segno sotto la soglia: prova ad alzare la soglia."));
}

// Pausa: blocca immagine e riconoscimento, la webcam resta accesa
function togglePause() {
  if (!mode) return;
  if (mode === "play") {
    if (video.paused) { video.play(); $("btnPause").textContent = "Pausa"; }
    else { video.pause(); $("btnPause").textContent = "Riprendi"; }
    return;
  }
  if (mode === "file") {
    filePaused = !filePaused;
    $("btnPause").textContent = filePaused ? "Riprendi" : "Pausa";
    if (filePaused) setStatus("Analisi in pausa.");
    return;
  }
  if (running) {
    running = false;
    cancelRecording();
    if (rec) rec.flush();
    video.pause();
    $("btnPause").textContent = "Riprendi";
    setStatus("In pausa.");
  } else {
    video.play();
    running = true; lastProc = -1;
    $("btnPause").textContent = "Pausa";
    requestAnimationFrame(loop);
  }
}

function stop() {
  if (registratore) fermaRegistrazione();
  running = false;
  if (rec) rec.flush();
  if (stream) { stream.getTracks().forEach((t) => t.stop()); stream = null; }
  video.pause();
  cancelRecording();
  video.srcObject = null;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  $("hint").style.display = "grid";
  $("btnStop").disabled = true;
  $("btnPause").disabled = true; $("btnPause").textContent = "Pausa";
  mode = null;
}

// ------------------------------------------------------------- telecamera (davanti / dietro)
let facing = localStorage.getItem("unlis_facing") || "user";   // "user" = davanti (selfie), "environment" = dietro

async function avviaCamera() {
  stop();
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: facing }, width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
  } catch (e) {
    setStatus("Telecamera non disponibile: " + e.message +
      (location.protocol !== "https:" && location.hostname !== "localhost" && location.hostname !== "127.0.0.1"
        ? " (il browser la permette solo con https:// o su questo PC)" : ""), true);
    return false;
  }
  // la telecamera sostituisce l'eventuale video caricato
  if (video.src && video.src.startsWith("blob:")) URL.revokeObjectURL(video.src);
  video.removeAttribute("src"); video.load();
  $("btnPlay").disabled = true; $("btnAgain").disabled = true;
  pulisci();
  video.srcObject = stream; video.playbackRate = 1;
  await video.play();
  start("cam");
  mostraFlip();
  return true;
}

// "Cambia telecamera" solo se ce n'e' piu' di una (telefono, tablet)
async function mostraFlip() {
  const b = $("btnFlip");
  if (!b || !navigator.mediaDevices.enumerateDevices) return;
  try {
    const n = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput").length;
    b.hidden = n < 2;
  } catch (e) {}
}

$("btnCam").onclick = avviaCamera;
if ($("btnFlip")) $("btnFlip").onclick = async () => {
  facing = facing === "user" ? "environment" : "user";
  localStorage.setItem("unlis_facing", facing);
  if (registratore) return;               // durante la registrazione non si cambia
  if (mode === "cam") await avviaCamera();
  setStatus(facing === "user" ? "Telecamera davanti." : "Telecamera dietro.");
};

// ------------------------------------------------------------- registrare un video (poi si analizza)
let registratore = null, pezzi = [], regT0 = 0, regTimer = null;

function tipoVideo() {
  const tipi = ["video/mp4;codecs=avc1", "video/mp4", "video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"];
  return tipi.find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || "";
}

async function avviaRegistrazione() {
  if (!window.MediaRecorder) { setStatus("Questo browser non sa registrare video: usa «Carica un video».", true); return; }
  if (!poseLm || !rec) { setStatus("Attendi il caricamento di MediaPipe e del dizionario.", true); return; }
  if (mode !== "cam" && !(await avviaCamera())) return;
  const tipo = tipoVideo();
  pezzi = [];
  registratore = new MediaRecorder(stream, tipo ? { mimeType: tipo, videoBitsPerSecond: 2500000 } : undefined);
  registratore.ondataavailable = (e) => { if (e.data && e.data.size) pezzi.push(e.data); };
  registratore.onstop = fineRegistrazione;
  registratore.start(500);
  regT0 = performance.now();
  pulisci();
  const b = $("btnRegistra");
  if (!b.dataset.off) b.dataset.off = b.textContent;
  b.classList.add("on"); b.textContent = b.dataset.on || "⏹ Ferma la registrazione";
  $("btnCam").disabled = true;
  const el = $("count");
  regTimer = setInterval(() => {
    const t = Math.floor((performance.now() - regT0) / 1000);
    el.className = "count rec"; el.style.display = "grid";
    el.innerHTML = `<span>● REC ${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}</span>`;
    if (t >= 180) fermaRegistrazione();   // al massimo 3 minuti
  }, 250);
  setStatus("Registrazione in corso: segna le frasi, poi premi «Ferma la registrazione».");
}

function fermaRegistrazione() {
  if (registratore && registratore.state !== "inactive") registratore.stop();
}

async function fineRegistrazione() {
  clearInterval(regTimer);
  $("count").style.display = "none";
  const b = $("btnRegistra");
  b.classList.remove("on"); b.textContent = b.dataset.off || "⏺ Registra un video";
  $("btnCam").disabled = false;
  const tipo = (registratore && registratore.mimeType) || "video/webm";
  registratore = null;
  const blob = new Blob(pezzi, { type: tipo });
  pezzi = [];
  if (!blob.size) { setStatus("Registrazione vuota.", true); return; }
  // il video registrato si puo' salvare (per rivederlo o mandarlo)
  const a = $("scaricaVideo");
  if (a) {
    if (a.href && a.href.startsWith("blob:")) URL.revokeObjectURL(a.href);
    a.href = URL.createObjectURL(blob);
    a.download = `frase_lis_${new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-")}.${tipo.includes("mp4") ? "mp4" : "webm"}`;
    a.hidden = false;
  }
  await analizzaFile(blob);
}

if ($("btnRegistra")) $("btnRegistra").onclick = () => (registratore ? fermaRegistrazione() : avviaRegistrazione());

/** I video registrati dal browser (webm) spesso non dicono quanto durano: si va in fondo per saperlo. */
async function durataVera() {
  if (isFinite(video.duration) && video.duration > 0) return;
  await new Promise((res) => {
    const ok = () => { if (isFinite(video.duration)) { video.removeEventListener("durationchange", ok); res(); } };
    video.addEventListener("durationchange", ok);
    video.currentTime = 1e101;
    setTimeout(res, 4000);
  });
  video.currentTime = 0;
}

async function analizzaFile(f) {
  if (!poseLm || !rec) { setStatus("Attendi il caricamento di MediaPipe e del dizionario.", true); return; }
  stop();
  video.srcObject = null;
  if (video.src && video.src.startsWith("blob:")) URL.revokeObjectURL(video.src);
  video.src = URL.createObjectURL(f);
  await new Promise((r) => { if (video.readyState >= 1) r(); else video.addEventListener("loadedmetadata", r, { once: true }); });
  await durataVera();
  if (!isFinite(video.duration)) { setStatus("Non riesco a leggere la durata del video: prova a salvarlo e a caricarlo.", true); return; }
  analizzaVideo().catch((err) => { console.error(err); setStatus("Errore durante l'analisi: " + err.message, true); });
}

$("fileVideo").onchange = async (e) => {
  const f = e.target.files[0];
  e.target.value = "";
  if (f) await analizzaFile(f);
};

$("rate").onchange = () => { video.playbackRate = parseFloat($("rate").value); };
$("btnPlay").onclick = riproduci;
// clic su un candidato: lo scrive nella trascrizione (la scelta la fa la persona)
$("cands").onclick = (e) => {
  const li = e.target.closest("li[data-gloss]");
  if (!li) return;
  scriviGlossa(li.dataset.gloss);
  const v = document.createElement("li");
  v.textContent = `${li.dataset.gloss}  ·  scelto a mano`;
  v.appendChild(linkDizionario(li.dataset.gloss));
  $("log").prepend(v);
};
$("conBase").onchange = () => $("argomento").onchange();
$("argomento").onchange = () => {
  buildRecognizer();
  const n = rec ? rec.tpls.length : 0;
  setStatus($("argomento").value ? `Argomento "${$("argomento").value}": ${n} esempi di segni nel confronto.` : `Tutti i segni: ${n} nel dizionario.`);
  if ($("argomento").value && n === 0) setStatus("Nessun segno di questo argomento è nel dizionario: controlla le glosse in argomenti.json.", true);
};
$("btnAgain").onclick = () => {
  if (mode === "file" || mode === "cam" || !video.src) return;
  if (mode === "play") { video.pause(); mode = null; }
  analizzaVideo().catch((err) => { console.error(err); setStatus("Errore durante l'analisi: " + err.message, true); });
};
$("btnStop").onclick = () => { const m = mode; stop(); setStatus(m === "cam" ? "Telecamera spenta." : "Fermato."); };
$("btnPause").onclick = togglePause;
$("btnClear").onclick = () => { out.value = ""; $("log").innerHTML = ""; };
$("btnCopy").onclick = () => { navigator.clipboard && navigator.clipboard.writeText(out.value); };
$("thr").oninput = () => {
  $("thrV").textContent = parseFloat($("thr").value).toFixed(2).replace(".", ",");
  if (rec) rec.threshold = parseFloat($("thr").value);
};
$("hand").onchange = () => { if (rec) rec.hand = $("hand").value; };
$("fileTpl").onchange = async (e) => {
  if (e.target.files[0] && await loadTemplates(e.target.files[0])) refreshGlossList(), setStatus(`Dizionario caricato: ${rec.tpls.length} segni.`);
};

// Prova senza webcam: riproduce JSON di estrai_landmarks.py (più file = una frase)
$("fileLm").onchange = async (e) => {
  if (!rec) { setStatus("Prima carica templates.json.", true); return; }
  stop(); buildRecognizer();
  const files = [...e.target.files].sort((a, b) => a.name.localeCompare(b.name));
  for (const f of files) {
    let d = JSON.parse(await f.text());
    if (d.metadata) d = daJsonVideo(d);      // JSON di crea_json_da_video.py
    const step = d.fps / LIS.FPS, a = d.width / d.height;
    const n = Math.round(d.frames.length / step);
    for (let k = 0; k < n; k++) {
      const fr = d.frames[Math.min(d.frames.length - 1, Math.round(k * step))];
      if (!fr.pose) { rec.push(null); continue; }
      const P = (i) => [fr.pose[i][0] * a, fr.pose[i][1]];
      const H = (h) => h && h.flatMap((pt) => [pt[0] * a, pt[1]]);
      showCands(rec.push({ p: [...P(11), ...P(12), ...P(15), ...P(16)], l: H(fr.left), r: H(fr.right) }));
    }
    // pausa a mani basse tra un file e l'altro
    const last = d.frames[d.frames.length - 1].pose;
    if (last) {
      const P = (i) => [last[i][0] * a, last[i][1]];
      const sw = Math.hypot(P(11)[0] - P(12)[0], P(11)[1] - P(12)[1]);
      const cy = (P(11)[1] + P(12)[1]) / 2;
      for (let k = 0; k < 6; k++) rec.push({ p: [...P(11), ...P(12), P(11)[0], cy + 1.5 * sw, P(12)[0], cy + 1.5 * sw], l: null, r: null });
    }
  }
  rec.flush();
  setStatus(`Prova completata su ${files.length} file.`);
  e.target.value = "";
};

// JSON di crea_json_da_video.py (procedura LIS) -> formato di estrai_landmarks.py
const POSE_NOMI = ["nose","left_eye_inner","left_eye","left_eye_outer","right_eye_inner","right_eye","right_eye_outer",
  "left_ear","right_ear","mouth_left","mouth_right","left_shoulder","right_shoulder","left_elbow","right_elbow",
  "left_wrist","right_wrist"];
const MANO_NOMI = ["wrist","thumb_cmc","thumb_mcp","thumb_ip","thumb_tip","index_mcp","index_pip","index_dip","index_tip",
  "middle_mcp","middle_pip","middle_dip","middle_tip","ring_mcp","ring_pip","ring_dip","ring_tip","pinky_mcp","pinky_pip",
  "pinky_dip","pinky_tip"];
function daJsonVideo(d) {
  const m = d.metadata, a = m.width / m.height;
  const frames = d.frames.map((fr) => {
    if (!fr.pose) return { pose: null };
    const pose = POSE_NOMI.map((n) => [fr.pose[n].x, fr.pose[n].y]);
    const mano = (h) => h && MANO_NOMI.map((n) => [h[n].x, h[n].y]);
    // mani assegnate ai polsi della posa, come in crea_dizionario_unlis.py
    const cand = [fr.left_hand, fr.right_hand].filter(Boolean).map(mano);
    const dist = (h, k) => Math.hypot((h[0][0] - pose[k][0]) * a, h[0][1] - pose[k][1]);
    let left = null, right = null;
    if (cand.length === 1) { if (dist(cand[0], 15) <= dist(cand[0], 16)) left = cand[0]; else right = cand[0]; }
    else if (cand.length === 2) {
      const [x, y] = cand;
      if (dist(x, 15) + dist(y, 16) <= dist(x, 16) + dist(y, 15)) { left = x; right = y; } else { left = y; right = x; }
    }
    return { pose, left, right };
  });
  return { fps: m.fps, width: m.width, height: m.height, frames };
}

// ------------------------------------------------------------- esempi registrati
const LS_KEY0 = "unlis_esempi_v1";
const lsKey = () => (!L || L.chiave === "." ? LS_KEY0 : `${LS_KEY0}_${L.chiave}`);
const exStatus = (m, err = false) => { $("exStatus").textContent = m; $("exStatus").classList.toggle("err", err); };
const normGloss = (g) => g.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase().trim().replace(/[^A-Z0-9]+/g, "_").replace(/^_|_$/g, "");

function refreshGlossList() {
  const gl = [...new Set(templates.templates.map((t) => t.gloss))].sort();
  $("glossList").innerHTML = gl.map((g) => `<option value="${g}">`).join("");
}

function renderExamples() {
  const byG = {};
  userEx.forEach((e, i) => (byG[e.gloss] = byG[e.gloss] || []).push(i));
  $("exList").innerHTML = userEx.map((e, i) =>
    `<li><span><b>${e.gloss}</b> <span class="meta">${e.frames.length} frame · ${e.date || ""}</span></span><button data-del="${i}">Elimina</button></li>`).reverse().join("");
  $("exList").querySelectorAll("button[data-del]").forEach((b) => (b.onclick = () => {
    userEx.splice(+b.dataset.del, 1); saveExamples(); renderExamples(); buildRecognizer();
  }));
}

async function saveExamples() {
  const data = JSON.stringify({ version: 1, fps: LIS.FPS, templates: userEx });
  try { localStorage.setItem(lsKey(), data); } catch (e) {}
  // salva anche sul server in unlis/dati/esempi_utente.json (online no: restano in questo browser)
  if (CFG.online) return false;
  try {
    const r = await fetch(L.salva, { method: "POST", headers: { "Content-Type": "application/json" }, body: data });
    return r.ok;
  } catch (e) { return false; }
}

async function loadExamples() {
  let list = null, mie = null;
  try {
    const r = await fetch(L.esempi, { cache: "no-cache" });
    if (r.ok) list = (await r.json()).templates;
  } catch (e) {}
  try { const s = localStorage.getItem(lsKey()); if (s) mie = JSON.parse(s).templates; } catch (e) {}
  if (CFG.online && Array.isArray(mie)) {
    // online: quelli del sito + quelli registrati in questo browser
    const ids = new Set((list || []).map((x) => x.id));
    list = (list || []).concat(mie.filter((x) => !ids.has(x.id)));
  } else if (!list) list = mie;
  userEx = Array.isArray(list) ? list : [];
}

// frame "attivo": una mano vista da MediaPipe e alzata, oppure un polso ben sopra la vita.
// (il solo polso della posa non basta: con le mani fuori inquadratura "balla" e sembra alzato)
function isActive(f) {
  const x = f && LIS.frameFeatures(f);
  if (!x) return false;
  const yR = x[0].d[1], yL = x[0].n[1];
  return (f.r && yR < 1.0) || (f.l && yL < 1.0) || yR < 0.6 || yL < 0.6;
}

// tiene solo la parte con le mani alzate (piu' 2 frame prima e dopo) e controlla la qualita'
function trimSign(frames) {
  const active = frames.map(isActive);
  const a = active.indexOf(true), b = active.lastIndexOf(true);
  if (a < 0 || b - a < 2) return { err: "Non ho visto il segno: fai il segno dopo la scritta REC, con le mani ben visibili davanti al petto." };
  const out = frames.slice(Math.max(0, a - 2), Math.min(frames.length, b + 3));
  const withHand = out.filter((f) => f.l || f.r).length;
  if (withHand < out.length * 0.4) {
    return { err: `Mani viste solo in ${withHand} frame su ${out.length}: allontanati un po' dalla telecamera (le mani devono restare nell'inquadratura) e controlla la luce. Riprova.` };
  }
  return { frames: out };
}

function startRecording() {
  const gloss = normGloss($("exGloss").value);
  if (!gloss) { exStatus("Scrivi prima il lemma.", true); return; }
  if (!running) { exStatus("Avvia prima la telecamera (o un video).", true); return; }
  recState = { gloss, phase: "count", t0: performance.now(), buf: [], wasActive: false, restRun: 0 };
  $("btnRec").disabled = true;
}

function recordFrame(fr, now) {
  const el = $("count"), s = recState;
  if (s.phase === "count") {
    const left = 3 - Math.floor((now - s.t0) / 1000);
    el.className = "count"; el.style.display = "grid"; el.textContent = left > 0 ? left : "Via!";
    if (now - s.t0 >= 3000) { s.phase = "rec"; s.t0 = now; }
    return;
  }
  el.className = "count rec"; el.style.display = "grid"; el.innerHTML = "<span>● REC " + s.gloss + "</span>";
  if (fr) {
    s.buf.push(fr);
    const up = isActive(fr);
    if (up) { s.wasActive = true; s.restRun = 0; } else if (s.wasActive) s.restRun++;
  }
  // fine: mani riabbassate per ~0,4 s dopo il segno, oppure 5 secondi al massimo
  if ((s.wasActive && s.restRun >= 6) || now - s.t0 > 5000) finishRecording();
}

function finishRecording() {
  const s = recState;
  recState = null;
  $("count").style.display = "none";
  $("btnRec").disabled = false;
  const tr = trimSign(s.buf);
  if (tr.err) { exStatus(tr.err, true); buildRecognizer(); return; }
  const frames = tr.frames;
  // come lo riconosceva il dizionario prima di questo esempio?
  const test = new LIS.Recognizer(allTemplates(), { threshold: 99 });
  let best = null;
  const feed = frames.concat(Array(6).fill(frames[frames.length - 1]));
  for (const f of feed) for (const c of test.push(f)) if (!best || c.score < best.score) best = c;
  const before = best ? `prima veniva riconosciuto come ${best.gloss} (${best.score.toFixed(2)})` : "";
  const n = userEx.filter((e) => e.gloss === s.gloss).length + 1;
  userEx.push({ id: `${s.gloss}#U${Date.now()}`, gloss: s.gloss, frames, date: new Date().toLocaleString("it-IT") });
  renderExamples();
  buildRecognizer();
  saveExamples().then((ok) => exStatus(`Salvato ${s.gloss} (esempio n. ${n}, ${frames.length} frame)` + (before ? ` · ${before}` : "") +
    (ok ? ". Salvato sul server." : ". Salvato solo in questo browser: usa Scarica gli esempi per conservarlo.")));
}

$("btnRec").onclick = startRecording;
$("btnExDl").onclick = () => {
  const blob = new Blob([JSON.stringify({ version: 1, fps: LIS.FPS, templates: userEx })], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = "esempi_utente.json"; a.click();
};
$("fileEx").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  try {
    const d = JSON.parse(await f.text());
    const ids = new Set(userEx.map((x) => x.id));
    for (const t of d.templates || []) if (!ids.has(t.id)) userEx.push(t);
    renderExamples(); buildRecognizer(); await saveExamples();
    exStatus(`Esempi caricati: ${userEx.length} in totale.`);
  } catch (err) { exStatus("File non valido.", true); }
  e.target.value = "";
};

// aggancio per i test automatici (solo con ?debug nell'indirizzo)
if (location.search.includes("debug")) {
  window.unlisDebug = { setRunning: (v) => (running = v), start: startRecording, frame: recordFrame,
                        state: () => recState, examples: () => userEx, recognizer: () => rec };
}

// ------------------------------------------------------------- avvio
const nomeLingua = (l) => l.sigla + (l.etichetta && !l.sigla.includes(l.etichetta) ? " " + l.etichetta : "");

function mostraLingue() {
  const sel = $("lingua");
  if (!sel) return;
  sel.innerHTML = LINGUE.map((l) => `<option value="${l.codice}">${nomeLingua(l)}</option>`).join("");
  if (L) sel.value = L.codice;
  sel.closest(".ctl-lingua") && (sel.closest(".ctl-lingua").hidden = LINGUE.length < 2);
}

async function caricaLingua() {
  setStatus(`Caricamento del dizionario ${nomeLingua(L)}…`);
  await loadExamples();
  await loadArgomenti();
  const ok = await loadTemplates(L.dizionario);
  if (ok) { refreshGlossList(); renderExamples(); }
  return ok;
}

if ($("lingua")) $("lingua").onchange = async () => {
  const nuova = LINGUE.find((x) => x.codice === $("lingua").value);
  if (!nuova) return;
  const stessa = L && nuova.chiave === L.chiave && templates;
  L = nuova;
  localStorage.setItem(LS_LINGUA, L.codice);
  if (stessa) { setStatus(`${nomeLingua(L)}: stessi segni delle mani, stesso dizionario (${templates.templates.length} segni).`); return; }
  stop();
  const ok = await caricaLingua();
  if (ok) setStatus(`${nomeLingua(L)}: ${templates.templates.length} segni nel dizionario.`);
};

(async () => {
  mostraLingue();
  if (!L) { setStatus("Nessuna lingua visibile in unlis/lingue_unlis.json.", true); return; }
  const ok = await caricaLingua();
  if (ok) setStatus(`Dizionario caricato: ${templates.templates.length} segni e ${userEx.length} esempi registrati. Avvio il riconoscimento…`);
  try {
    await loadMediaPipe();
    $("btnCam").disabled = false;
    $("btnRec").disabled = false;
    if ($("btnRegistra")) $("btnRegistra").disabled = false;
    mostraFlip();
    if (ok) setStatus(`Pronto. ${templates.templates.length} segni nel dizionario e ${userEx.length} esempi registrati.`);
  } catch (e) {
    console.error(e);
    setStatus("Il riconoscimento non è partito (serve la connessione a Internet per MediaPipe): " + e.message, true);
  }
})();
