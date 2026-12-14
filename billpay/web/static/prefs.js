/* Applied before first paint: saved theme and language (no inline scripts under the CSP). */
(function () {
  var d = document.documentElement;
  try {
    var t = localStorage.getItem("bp.theme");
    var l = localStorage.getItem("bp.lang");
    if (t === "dark" || t === "light") d.setAttribute("data-theme", t);
    if (l === "en" || l === "es") d.setAttribute("lang", l);
  } catch (e) { /* storage blocked: defaults stay (light, es) */ }
})();
