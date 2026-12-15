/* Sign-in screen: posts to /auth/login (same origin, JSON), then reloads into the app.
   No inline script (strict CSP); the session lives in an HttpOnly cookie the page never reads. */
(function () {
  "use strict";
  var $ = function (s) { return document.querySelector(s); };
  var lang = "es";
  try { lang = localStorage.getItem("bp.lang") === "en" ? "en" : "es"; } catch (e) {}
  var T = {
    es: { empty: "Escribe tu usuario y contraseña.", invalid: "Usuario o contraseña incorrectos.", left: function (n) { return n === 1 ? " Te queda 1 intento." : " Te quedan " + n + " intentos."; },
          blocked: "Demasiados intentos. Por seguridad, espera ", min: " min.", locked: "Este servidor todavía no tiene credenciales configuradas.", net: "No hay conexión con el servidor. Intenta de nuevo.", ok: "Listo. Abriendo el radar…", show: "Mostrar contraseña", hide: "Ocultar contraseña" },
    en: { empty: "Type your user and password.", invalid: "Wrong user or password.", left: function (n) { return n === 1 ? " 1 try left." : " " + n + " tries left."; },
          blocked: "Too many tries. For security, wait ", min: " min.", locked: "This server has no credentials configured yet.", net: "Can't reach the server. Try again.", ok: "Done. Opening the radar…", show: "Show password", hide: "Hide password" },
  };
  var originals = new Map();
  function applyLang() {
    document.documentElement.lang = lang;
    document.title = lang === "en" ? "Clara · Sign in to the retention radar" : "Clara · Entrar al radar de retención";
    document.querySelectorAll("[data-en]").forEach(function (el) {
      if (!originals.has(el)) originals.set(el, el.textContent);
      el.textContent = lang === "en" ? el.getAttribute("data-en") : originals.get(el);
    });
    document.querySelectorAll(".lang button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.lang === lang)); });
    $("#eye").setAttribute("aria-label", $("#password").type === "text" ? T[lang].hide : T[lang].show);
  }
  document.querySelectorAll(".lang button").forEach(function (b) {
    b.addEventListener("click", function () { lang = b.dataset.lang; try { localStorage.setItem("bp.lang", lang); } catch (e) {} applyLang(); });
  });
  applyLang();

  var card = $("#card"), form = $("#login"), msg = $("#msg"), go = $("#go"), timer = null;
  $("#eye").addEventListener("click", function () {
    var p = $("#password"), show = p.type === "password";
    p.type = show ? "text" : "password";
    this.classList.toggle("on", show);
    this.setAttribute("aria-label", show ? T[lang].hide : T[lang].show);
    p.focus();
  });
  function say(text, ok) { msg.textContent = text; msg.className = "msg" + (ok ? " ok" : ""); }
  function shake() { card.classList.remove("shake"); void card.offsetWidth; card.classList.add("shake"); }
  function block(seconds) {
    card.classList.add("blocked"); go.disabled = true;
    var end = Date.now() + seconds * 1000;
    clearInterval(timer);
    var tick = function () {
      var left = Math.max(0, Math.ceil((end - Date.now()) / 60000));
      if (Date.now() >= end) { clearInterval(timer); card.classList.remove("blocked"); go.disabled = false; say(""); return; }
      say(T[lang].blocked + left + T[lang].min);
    };
    tick(); timer = setInterval(tick, 15000);
  }
  ["user", "password"].forEach(function (id) { $("#" + id).addEventListener("input", function () { card.classList.remove("error"); }); });

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var user = $("#user").value.trim(), password = $("#password").value;
    if (!user || !password) { say(T[lang].empty); shake(); return; }
    form.classList.add("busy"); go.disabled = true; say("");
    fetch("/auth/login", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ user: user, password: password }) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (b) { return { status: r.status, body: b }; }); })
      .then(function (res) {
        form.classList.remove("busy");
        if (res.status === 200) {
          form.classList.add("done"); card.classList.add("success"); document.body.classList.add("leaving"); say(T[lang].ok, true);
          setTimeout(function () { window.location.replace(window.location.pathname === "/auth/login" ? "/" : window.location.href); }, 1100);
          return;
        }
        go.disabled = false;
        card.classList.add("error"); shake();
        if (res.status === 429) return block(res.body.retry_after || 900);
        if (res.status === 503) return say(T[lang].locked);
        var left = res.body && res.body.left;
        say(T[lang].invalid + (left != null && left <= 5 ? T[lang].left(left) : ""));
        $("#password").select();
      })
      .catch(function () { form.classList.remove("busy"); go.disabled = false; say(T[lang].net); shake(); });
  });
  $("#user").focus();
})();
