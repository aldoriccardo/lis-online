// Le lingue dei segni NON disponibili (bordo tratteggiato, "non disp.") non si possono scegliere:
// il clic mostra solo il motivo, invece di cambiare pagina. Vale per la riga delle lingue in alto
// (o "Traduci in:" nella v2) e per la colonna "Traduci anche in".
(function () {
  function avviso(el) {
    const box = document.getElementById("avviso");
    const motivo = (el.getAttribute("title") || "").split(" — ")[1] || "lingua dei segni non disponibile";
    const nome = (el.querySelector("b") ? el.querySelector("b").textContent : el.textContent).trim();
    const testo = nome + ": " + motivo;
    if (!box) { alert(testo); return; }
    box.textContent = testo;
    box.hidden = false;
    clearTimeout(avviso._t);
    avviso._t = setTimeout(() => { box.hidden = true; }, 6000);
  }
  function blocca(e) {
    if (e.type === "keydown" && e.key !== "Enter" && e.key !== " ") return;
    const el = e.target.closest && e.target.closest(".lingua-item.nondisp, .sec.nondisp");
    if (!el) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    avviso(el);
  }
  // fase di "cattura" sul documento: arriva prima di tutti gli altri comandi della pagina
  document.addEventListener("click", blocca, true);
  document.addEventListener("keydown", blocca, true);
})();
