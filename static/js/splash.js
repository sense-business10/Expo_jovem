/* Decide antes de a página aparecer se mostra o ecrã de abertura (1 vez por sessão do browser). */
(function () {
  var d = document.documentElement;
  // Tema "Automático": decide já (antes de a página aparecer) conforme o modo do telemóvel/computador
  try {
    if (d.getAttribute("data-theme") === "auto") {
      var dark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
      d.setAttribute("data-theme", dark ? "escuro" : "claro");
    }
  } catch (e) { /* fica claro */ }
  try {
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (sessionStorage.getItem("ej_splash") || reduce) {
      d.classList.add("no-splash");
    } else {
      sessionStorage.setItem("ej_splash", "1");
      d.classList.add("splash-on");
    }
  } catch (e) {
    d.classList.add("no-splash");
  }
})();
