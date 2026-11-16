// Statistiche anonime (Umami sul nostro server), per la mappa e per la pagina dei 15 minuti:
// build.py inlina questo file nella testata di tutte e due (marker TRACCIA_JS), subito prima
// del tag #rq-statistiche, che c'e' solo se il build le accende (STATISTICHE_WEBSITE_ID) e
// manda dati solo dal dominio di produzione. MAPPA_TRACCIA(nome, dati) e' l'unica porta, per
// 2D, 3D, intro e pagina dei 15 minuti:
// mai un'eccezione, mai un'attesa. Finche' lo script (async) non e' arrivato gli eventi
// aspettano in coda, al piu' 20; all'arrivo parte la sola pagina vista, poi la coda. La
// pagina vista e' una per caricamento (auto-track spento: la mappa riscrive l'hash a ogni
// scelta) e l'URL inviato e' solo il percorso: mai l'hash (#via=, #15=) ne' la query.
// Global Privacy Control acceso: niente, come Do Not Track (che lo script di Umami legge da
// se', ma Safari non lo espone piu').
(function () {
  var gpc = false;
  try { gpc = navigator.globalPrivacyControl === true; } catch (e) {}
  var coda = [], stato = gpc ? "spento" : "attesa";   // attesa | pronto | spento
  function nostro(ev) { return !!(ev && ev.target && ev.target.id === "rq-statistiche"); }
  function invia(nome, dati) {
    try {
      var u = window.umami;
      if (!u || typeof u.track !== "function") return;
      u.track(function (base) {
        var p = {}, k;
        for (k in base) if (Object.prototype.hasOwnProperty.call(base, k)) p[k] = base[k];
        p.url = location.pathname;
        if (nome) { p.name = nome; if (dati) p.data = dati; }
        return p;
      });
    } catch (e) {}
  }
  window.MAPPA_TRACCIA = function (nome, dati) {
    try {
      if (stato === "pronto") invia(nome, dati);
      else if (stato === "attesa" && coda.length < 20) coda.push([nome, dati]);
    } catch (e) {}
  };
  // load ed error non risalgono, ma passano dal document in cattura
  document.addEventListener("load", function (ev) {
    if (!nostro(ev) || stato !== "attesa") return;
    stato = "pronto";
    invia();
    coda.splice(0).forEach(function (e) { invia(e[0], e[1]); });
  }, true);
  document.addEventListener("error", function (ev) { if (nostro(ev)) { stato = "spento"; coda = []; } }, true);
  document.addEventListener("DOMContentLoaded", function () {
    if (!document.getElementById("rq-statistiche")) { stato = "spento"; coda = []; }
  });
})();
