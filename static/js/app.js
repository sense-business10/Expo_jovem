/* Expo Empodera+ — comportamento da interface (sem scripts inline, por causa da CSP). */
(function () {
  "use strict";
  // Liga comportamentos a elementos; volta a ligar nas publicações que chegam ao carregar mais
  var binders = [];
  var bindAll = function (sel, fn) {
    binders.push([sel, fn]);
    document.querySelectorAll(sel).forEach(function (el) { el.__b = el.__b || {}; el.__b[sel] = 1; fn(el); });
  };
  var rebind = function (root) {
    binders.forEach(function (b) {
      root.querySelectorAll(b[0]).forEach(function (el) {
        if (el.__b && el.__b[b[0]]) return;
        el.__b = el.__b || {}; el.__b[b[0]] = 1; b[1](el);
      });
    });
  };
  // Textos do JavaScript em inglês quando o idioma escolhido é English (dicionário vem do servidor)
  var I18N = {};
  try { I18N = JSON.parse((document.body && document.body.getAttribute("data-i18n")) || "{}"); } catch (e) { I18N = {}; }
  function T(s) { return Object.prototype.hasOwnProperty.call(I18N, s) ? I18N[s] : s; }

  // ------------------------------------------------ Seta de voltar nas páginas abertas pelo menu: volta ao ecrã anterior
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-back]");
    if (!b) return;
    try {
      if (document.referrer && new URL(document.referrer).origin === location.origin && history.length > 1) {
        e.preventDefault();
        history.back();
      }
    } catch (err) { /* segue o link normal */ }
  });

  // ------------------------------------------------ Menu de três barras (telemóvel)
  (function () {
    var drawer = document.getElementById("menu");
    if (!drawer) return;
    var panel = drawer.querySelector(".drawer-panel");
    var opener = null, closeTimer = null;
    function focusables() {
      var v = panel.querySelector(".mn-view.is-on") || panel;  // só o ecrã visível do menu
      return Array.prototype.filter.call(v.querySelectorAll("a[href], button:not([disabled])"), function (el) { return el.offsetParent !== null; });
    }
    // Ecrãs do menu (como no TikTok): primeiro um resumo curto, depois o detalhe de cada entrada
    var views = panel.querySelector("[data-mn-views]");
    var maxH = function () { return Math.round(window.innerHeight * 0.88); };
    function fit(v) {
      if (!views || !v) return;
      var body = v.querySelector(".mn-body"), head = v.querySelector(".mn-head");
      var h = (head ? head.offsetHeight : 0) + (body ? body.scrollHeight : v.scrollHeight);
      views.style.height = Math.min(h, maxH() - 22) + "px";
    }
    function show(name, back) {
      if (!views) return;
      var cur = views.querySelector(".mn-view.is-on"), next = views.querySelector('[data-mn-view="' + name + '"]');
      if (!next || next === cur) return;
      views.classList.toggle("is-back", !!back);
      if (cur) { cur.classList.remove("is-on"); cur.classList.add(back ? "is-out-right" : "is-out-left"); cur.setAttribute("inert", ""); }
      next.classList.remove("is-out-left", "is-out-right"); next.classList.add(back ? "is-in-left" : "is-in-right");
      next.removeAttribute("inert");
      requestAnimationFrame(function () { next.classList.remove("is-in-left", "is-in-right"); next.classList.add("is-on"); fit(next); });
      var mb = next.querySelector(".mn-body"); if (mb) mb.scrollTop = 0;
      setTimeout(function () { var f = next.querySelector(back ? ".mn-go" : ".mn-back") || next.querySelector("a[href], button"); if (f) f.focus({ preventScroll: true }); }, 60);
    }
    function reset() {
      if (!views) return;
      views.querySelectorAll(".mn-view").forEach(function (v) {
        var root = v.getAttribute("data-mn-view") === "root";
        v.classList.remove("is-out-left", "is-out-right", "is-in-left", "is-in-right");
        v.classList.toggle("is-on", root);
        if (root) v.removeAttribute("inert"); else v.setAttribute("inert", "");
      });
    }
    if (views) {
      panel.addEventListener("click", function (e) {
        var g = e.target.closest("[data-mn-go]"); if (g) { show(g.getAttribute("data-mn-go"), false); return; }
        if (e.target.closest("[data-mn-back]")) show("root", true);
      });
      window.addEventListener("resize", function () { if (!drawer.hidden) fit(views.querySelector(".mn-view.is-on")); });
    }
    function setExpanded(v) {
      document.querySelectorAll("[data-menu-open]").forEach(function (b) { b.setAttribute("aria-expanded", v ? "true" : "false"); });
    }
    function open(btn) {
      clearTimeout(closeTimer);
      opener = btn || document.activeElement;
      drawer.hidden = false;
      reset(); fit(views && views.querySelector(".mn-view.is-on"));
      document.documentElement.classList.add("menu-open");
      requestAnimationFrame(function () { requestAnimationFrame(function () {
        drawer.classList.add("is-open");
        document.documentElement.classList.add("menu-push");  // o ecrã desliza para a esquerda
      }); });
      setExpanded(true);
      panel.focus({ preventScroll: true });
    }
    function close() {
      if (drawer.hidden) return;
      drawer.classList.remove("is-open");
      document.documentElement.classList.remove("menu-open", "menu-push");
      setExpanded(false);
      closeTimer = setTimeout(function () { drawer.hidden = true; }, 320);
      if (opener && opener.focus) opener.focus({ preventScroll: true });
    }
    document.addEventListener("click", function (e) {
      var o = e.target.closest("[data-menu-open]");
      if (o) { e.preventDefault(); open(o); return; }
      if (e.target.closest("[data-menu-close]")) { close(); return; }
      if (!drawer.hidden && e.target.closest(".drawer-panel a[href]")) { drawer.classList.remove("is-open"); document.documentElement.classList.remove("menu-push"); }
    });
    document.addEventListener("keydown", function (e) {
      if (drawer.hidden) return;
      if (e.key === "Escape") { var on = views && views.querySelector(".mn-view.is-on"); if (on && on.getAttribute("data-mn-view") !== "root") { show("root", true); return; } close(); return; }
      if (e.key === "Tab") {
        var f = focusables(); if (!f.length) return;
        var first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    });
    // voltar atrás (botão do Android ou gesto) com o menu aberto: fecha
    window.addEventListener("pageshow", function () { drawer.classList.remove("is-open"); drawer.hidden = true; document.documentElement.classList.remove("menu-open", "menu-push"); setExpanded(false); });
  })();

  // ------------------------------------------------ Administração: painéis e motivos rápidos
  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-panel]");
    if (t) {
      var panel = document.getElementById(t.getAttribute("data-panel"));
      if (!panel) return;
      var open = panel.hasAttribute("hidden");
      if (open) panel.removeAttribute("hidden"); else panel.setAttribute("hidden", "");
      document.querySelectorAll('[data-panel="' + panel.id + '"][aria-expanded]').forEach(function (b) {
        b.setAttribute("aria-expanded", open ? "true" : "false");
      });
      if (open) { var f = panel.querySelector("textarea, input:not([type=hidden])"); if (f) f.focus(); }
      return;
    }
    var r = e.target.closest("[data-reason]");
    if (r) {
      var box = document.getElementById(r.getAttribute("data-target"));
      if (!box) return;
      box.value = r.getAttribute("data-reason");
      r.parentElement.querySelectorAll(".adm-chip").forEach(function (c) { c.classList.toggle("on", c === r); });
      box.dispatchEvent(new Event("input", { bubbles: true }));
      box.focus();
    }
  });

  // ------------------------------------------------ Código de confirmação (6 dígitos)
  document.addEventListener("DOMContentLoaded", function () {
    var otp = document.querySelector("[data-otp]");
    if (otp) {
      otp.addEventListener("input", function () {
        var v = otp.value.replace(/\D/g, "").slice(0, 6);
        if (v !== otp.value) otp.value = v;
        if (v.length === 6 && !otp.dataset.sent) {
          otp.dataset.sent = "1";
          var f = otp.form; var b = f.querySelector("button[type=submit]");
          if (b) b.classList.add("is-loading");
          f.requestSubmit ? f.requestSubmit() : f.submit();
        }
        if (v.length < 6) delete otp.dataset.sent;
      });
    }
    var wait = document.querySelector("[data-wait]");
    var left = wait && parseInt(wait.getAttribute("data-wait"), 10);
    if (wait && left > 0) {
      var span = wait.querySelector("[data-wait-left]");
      var t = setInterval(function () {
        left -= 1;
        if (left <= 0) { clearInterval(t); wait.disabled = false; wait.textContent = T("Reenviar código"); }
        else if (span) span.textContent = left;
      }, 1000);
    }
  });

  // ------------------------------------------------ Erros junto ao campo
  // Em vez dos balões do navegador ou de avisos no topo, cada erro aparece por baixo do campo certo.
  var fieldMsg = function (el) {
    var v = el.validity;
    if (v.valueMissing) {
      if (el.type === "checkbox") return T("Tens de aceitar para continuar.");
      if (el.type === "radio" || el.tagName === "SELECT") return T("Escolhe uma opção.");
      if (el.type === "file") return T("Escolhe um ficheiro.");
      if (el.type === "date") return T("Indica a data.");
      return T("Preenche este campo.");
    }
    if (v.typeMismatch) {
      if (el.type === "email") return T("Escreve um email válido, por exemplo nome@exemplo.ao.");
      if (el.type === "url") return T("Escreve um link completo, a começar por https://");
    }
    if (v.tooShort) return T("Escreve pelo menos ") + el.minLength + T(" caracteres (tens ") + el.value.length + ").";
    if (v.tooLong) return T("Máximo de ") + el.maxLength + T(" caracteres.");
    if (v.rangeUnderflow || v.rangeOverflow) return T("Valor fora do intervalo permitido.");
    if (v.patternMismatch) return el.getAttribute("title") || T("Formato inválido.");
    return el.validationMessage || T("Verifica este campo.");
  };
  var errAnchor = function (el) {
    if (el.type === "radio" || el.type === "checkbox") {
      return el.closest(".terms, .remember, fieldset, .kind-pick, .chips-pick") || el.parentElement;
    }
    var p = el.parentElement;
    if (p && /\b(fx-pw|field-x|input-icon)\b/.test(p.className)) return p;
    return el;
  };
  var clearFieldError = function (el) {
    el.removeAttribute("aria-invalid");
    var a = errAnchor(el);
    var next = a.nextElementSibling;
    while (next && next.classList && next.classList.contains("fx-error")) { var n = next.nextElementSibling; next.remove(); next = n; }
    var box = el.closest(".is-invalid"); if (box) box.classList.remove("is-invalid");
  };
  var showFieldError = function (el, msg) {
    clearFieldError(el);
    var a = errAnchor(el);
    var p = document.createElement("p");
    p.className = "fx-error"; p.setAttribute("role", "alert");
    p.id = "err-js-" + (el.name || el.id || Math.random().toString(36).slice(2));
    p.textContent = msg;
    a.insertAdjacentElement("afterend", p);
    el.setAttribute("aria-invalid", "true");
    el.setAttribute("aria-describedby", p.id);
  };
  var checkFields = function (fields) {
    var first = null, seenRadio = {};
    fields.forEach(function (el) {
      if (el.disabled || el.type === "hidden" || el.closest("[hidden], .hidden")) return;
      if (el.type === "radio") { if (seenRadio[el.name]) return; seenRadio[el.name] = true; }
      if (!el.checkValidity()) { showFieldError(el, fieldMsg(el)); if (!first) first = el; }
    });
    if (first) {
      first.focus({ preventScroll: true });
      var r = first.getBoundingClientRect();
      if (r.top < 80 || r.bottom > window.innerHeight - 120) window.scrollBy({ top: r.top - window.innerHeight / 3, behavior: "smooth" });
    }
    return !first;
  };
  document.querySelectorAll("form").forEach(function (f) { if (f.querySelector("[required], [minlength], [type=email], [type=url]")) f.noValidate = true; });
  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!form.noValidate || e.submitter && e.submitter.hasAttribute("formnovalidate")) return;
    if (e.submitter && e.submitter.name === "action" && e.submitter.value === "draft") return;
    if (!checkFields(Array.prototype.slice.call(form.querySelectorAll("input, select, textarea")))) {
      e.preventDefault(); e.stopImmediatePropagation();
    }
  }, true);
  document.addEventListener("input", function (e) {
    var el = e.target;
    if (el.matches && el.matches("[aria-invalid=true]") && el.checkValidity()) clearFieldError(el);
  });
  document.addEventListener("change", function (e) {
    var el = e.target;
    if (!el.matches || !el.matches("input, select, textarea")) return;
    if (el.type === "radio") {
      var group = el.form ? el.form.querySelectorAll("input[type=radio][name='" + el.name + "']") : [el];
      group.forEach(function (r) { if (r.getAttribute("aria-invalid")) clearFieldError(r); });
      var anchor = errAnchor(el); var nx = anchor.nextElementSibling;
      if (nx && nx.classList.contains("fx-error")) nx.remove();
    } else if (el.getAttribute("aria-invalid") && el.checkValidity()) clearFieldError(el);
  });
  window.EJ = { checkFields: checkFields };

  // Menu móvel
  var toggle = document.querySelector(".nav-toggle");
  if (toggle) {
    toggle.addEventListener("click", function () {
      var nav = document.querySelector(".nav");
      var open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // Avisos rápidos, como nas redes sociais: aparecem e somem sozinhos, sem botão para fechar
  document.querySelectorAll(".flash .close").forEach(function (btn) {
    btn.addEventListener("click", function () { btn.closest(".flash").remove(); });
  });
  // ficam presos ao ecrã e não ao painel onde foram escritos
  document.querySelectorAll(".flashes.toasts").forEach(function (t) { if (t.parentNode !== document.body) document.body.appendChild(t); });
  document.querySelectorAll(".toasts .flash:not(.flash-dev)").forEach(function (f, i) {
    var bad = /flash-(danger|warning)/.test(f.className);
    setTimeout(function () {
      f.classList.add("is-out");
      setTimeout(function () { f.remove(); }, 300);
    }, (bad ? 4000 : 2600) + i * 400);
  });

  // Painel: copiar o código de recuperação
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-copy-code]"); if (!b) return;
    var code = b.getAttribute("data-copy-code");
    var done = function () { b.textContent = T("Copiado"); setTimeout(function () { b.textContent = T("Copiar"); }, 1600); };
    if (navigator.clipboard) navigator.clipboard.writeText(code).then(done, function () { window.prompt(T("Copia o código:"), code); });
    else window.prompt(T("Copia o código:"), code);
  });

  // Confirmação antes de ações irreversíveis: <form data-confirm="...">
  bindAll("form[data-confirm]", function (form) {
    form.addEventListener("submit", function (e) {
      if (!window.confirm(form.getAttribute("data-confirm"))) e.preventDefault();
    });
  });

  // Contagem decrescente para o evento
  var cd = document.querySelector("[data-countdown]");
  if (cd) {
    var target = new Date(cd.getAttribute("data-countdown")).getTime();
    var tick = function () {
      var diff = Math.max(0, target - Date.now());
      var parts = {
        d: Math.floor(diff / 864e5),
        h: Math.floor(diff / 36e5) % 24,
        m: Math.floor(diff / 6e4) % 60,
        s: Math.floor(diff / 1e3) % 60
      };
      Object.keys(parts).forEach(function (k) {
        var el = cd.querySelector("[data-" + k + "]");
        if (el) el.textContent = String(parts[k]).padStart(2, "0");
      });
    };
    tick();
    setInterval(tick, 1000);
  }

  // Contador de caracteres: <textarea data-max="300">
  document.querySelectorAll("textarea[data-max], input[data-max]").forEach(function (field) {
    var max = parseInt(field.getAttribute("data-max"), 10);
    var counter = document.createElement("div");
    counter.className = "counter";
    field.insertAdjacentElement("afterend", counter);
    var update = function () { counter.textContent = field.value.length + " / " + max; };
    field.addEventListener("input", update);
    update();
  });

  // Registo: mostrar campos do encarregado se o jovem tiver menos de 18 anos
  var birth = document.querySelector("#birth_date");
  var guardian = document.querySelector("#guardian-fields");
  if (birth && guardian) {
    var check = function () {
      var v = birth.value;
      if (!v) { guardian.classList.add("hidden"); return; }
      var b = new Date(v), t = new Date();
      var age = t.getFullYear() - b.getFullYear() - ((t.getMonth() < b.getMonth() || (t.getMonth() === b.getMonth() && t.getDate() < b.getDate())) ? 1 : 0);
      guardian.classList.toggle("hidden", age >= 18);
      var dirF = document.getElementById("dir-field"); if (dirF) dirF.hidden = age < 18;
      guardian.querySelectorAll("input").forEach(function (i) { i.required = false; }); // encarregado opcional
    };
    birth.addEventListener("change", check);
    check();
  }

  // Registo: instituição só para estudantes
  var occ = document.querySelector("#occupation");
  var inst = document.querySelector("#institution-field");
  if (occ && inst) {
    var sync = function () { inst.classList.toggle("hidden", occ.value !== "estudante" && occ.value !== "investigador"); };
    occ.addEventListener("change", sync);
    sync();
  }

  // Ecrã de abertura: remover no fim da animação
  var root = document.documentElement;
  if (root.classList.contains("splash-on")) {
    setTimeout(function () {
      root.classList.add("splash-done");
      var sp = document.getElementById("splash");
      if (sp) sp.remove();
    }, 3600);
  }

  // Mostrar / esconder palavra-passe
  document.querySelectorAll("[data-toggle-password]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var input = document.getElementById(btn.getAttribute("data-toggle-password"));
      if (!input) return;
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.setAttribute("aria-pressed", show ? "true" : "false");
      btn.setAttribute("aria-label", show ? T("Esconder palavra-passe") : T("Mostrar palavra-passe"));
    });
  });

  // Login: lembrar só o email (nunca a palavra-passe) neste dispositivo
  var loginForm = document.getElementById("login-form");
  if (loginForm) {
    var emailInput = loginForm.querySelector("#email");
    var remember = loginForm.querySelector("#remember");
    try {
      var saved = localStorage.getItem("ej_email");
      if (saved && !emailInput.value) { emailInput.value = saved; remember.checked = true; }
      if (saved) remember.checked = true;
      loginForm.addEventListener("submit", function () {
        if (remember.checked) localStorage.setItem("ej_email", emailInput.value.trim());
        else localStorage.removeItem("ej_email");
      });
    } catch (e) { /* armazenamento indisponível: ignora */ }
    // Só foca automaticamente com rato: no telemóvel o teclado tapava o ecrã
    if (window.matchMedia && window.matchMedia("(pointer: fine)").matches) {
      if (!emailInput.value) emailInput.focus(); else loginForm.querySelector("#password").focus();
    }
    loginForm.addEventListener("submit", function () {
      var b = loginForm.querySelector(".login-btn");
      if (b) { b.classList.add("is-loading"); b.setAttribute("aria-busy", "true"); }
    });
  }

  // Registo em 3 passos (sem JavaScript, o formulário aparece inteiro)
  var reg = document.getElementById("reg-form");
  if (reg) {
    var steps = Array.prototype.slice.call(reg.querySelectorAll(".reg-step"));
    var bars = reg.querySelectorAll(".reg-bar span");
    var count = document.getElementById("reg-count");
    var btnBack = document.getElementById("reg-back");
    var btnExit = document.getElementById("reg-exit");
    var btnNext = document.getElementById("reg-next");
    var btnSubmit = document.getElementById("reg-submit");
    var current = parseInt(reg.getAttribute("data-start"), 10) || 1;

    var applyType = function () {
      var checked = reg.querySelector("input[name=tipo]:checked");
      var tipo = checked ? checked.value : "jovem";
      reg.querySelectorAll(".for-type").forEach(function (block) {
        var on = block.getAttribute("data-for").split(" ").indexOf(tipo) !== -1;
        block.hidden = !on;
        block.querySelectorAll("input, select").forEach(function (el) { el.disabled = !on; });
      });
    };
    var visibleFields = function (step) {
      return Array.prototype.slice.call(step.querySelectorAll("input, select")).filter(function (el) {
        return !el.disabled && el.type !== "hidden" && !el.closest("[hidden], .hidden");
      });
    };
    var valid = function (step) { return checkFields(visibleFields(step)); };
    var show = function (n, focus) {
      current = n;
      steps.forEach(function (s) { s.hidden = parseInt(s.getAttribute("data-step"), 10) !== n; });
      var total = steps.length;
      bars.forEach(function (b, i) { b.classList.toggle("on", i < n); });
      if (count) count.textContent = n + " " + T("de") + " " + total;
      if (btnBack) btnBack.hidden = n === 1;
      if (btnExit) btnExit.hidden = n !== 1;
      btnNext.hidden = n === total;
      btnSubmit.hidden = n !== total;
      reg.setAttribute("data-current", String(n));
      window.scrollTo(0, 0);
      if (focus && n > 1) {
        var first = visibleFields(steps[n - 1]).filter(function (el) { return !el.value; })[0];
        if (first && window.matchMedia("(pointer: fine)").matches) first.focus({ preventScroll: true });
      }
    };
    reg.addEventListener("input", function (e) {
      var box = e.target.closest(".is-invalid");
      if (box && e.target.checkValidity()) box.classList.remove("is-invalid");
    });
    reg.querySelectorAll("input[name=tipo]").forEach(function (r) { r.addEventListener("change", applyType); });
    // Tocar num tipo de conta avança logo (no teclado, usa-se o botão Continuar)
    reg.querySelectorAll("label.kind").forEach(function (l) {
      l.addEventListener("click", function (e) {
        if (e.detail === 0 || current !== 1) return;
        setTimeout(function () { applyType(); show(2, true); }, 220);
      });
    });
    btnNext.addEventListener("click", function () { if (valid(steps[current - 1])) show(current + 1, true); });
    if (btnBack) btnBack.addEventListener("click", function () { show(current - 1); });
    reg.addEventListener("submit", function (e) {
      for (var j = 0; j < steps.length; j++) {
        steps[j].hidden = false;
        if (!valid(steps[j])) { e.preventDefault(); show(j + 1); valid(steps[j]); return; }
      }
      btnSubmit.classList.add("is-loading"); btnSubmit.setAttribute("aria-busy", "true");
    });

    // Enter num passo que não é o último avança (não envia o formulário a meio)
    reg.addEventListener("keydown", function (e) {
      if (e.key !== "Enter" || current === steps.length || e.target.tagName === "TEXTAREA" || e.target.tagName === "BUTTON") return;
      e.preventDefault(); btnNext.click();
    });
    var pw = reg.querySelector("#password") || document.createElement("input");
    var rules = reg.querySelectorAll(".pw-rules li");
    var checkPw = function () {
      var v = pw.value;
      rules.forEach(function (li) {
        var r = li.getAttribute("data-rule");
        var ok = r === "len" ? v.length >= 10 : (/[a-z]/i.test(v) && /\d/.test(v));
        li.classList.toggle("ok", ok);
      });
    };
    pw.addEventListener("input", checkPw);
    checkPw();

    var inst2 = document.getElementById("institution-field");
    var syncOcc = function () {
      var o = reg.querySelector("input[name=occupation]:checked");
      if (inst2) inst2.classList.toggle("hidden", !o || (o.value !== "estudante" && o.value !== "investigador"));
    };
    reg.querySelectorAll("input[name=occupation]").forEach(function (r) { r.addEventListener("change", syncOcc); });
    syncOcc();

    applyType();
    show(current);
  }

  // Publicar: os tipos e os campos de oportunidade dependem de onde se publica
  var pub = document.getElementById("pub-form");
  if (pub) {
    var syncExpo = function () {
      var c = pub.querySelector("input[name=category]:checked");
      var expo = c ? c.value : "";
      var opp = expo === "oportunidades";
      pub.querySelectorAll(".cmp-sub").forEach(function (g) {
        var on = g.getAttribute("data-expo") === expo;
        g.hidden = !on;
        var radios = g.querySelectorAll("input");
        radios.forEach(function (i) { i.disabled = !on; });
        if (on && !g.querySelector("input:checked") && radios[0]) radios[0].checked = true;
      });
      pub.querySelectorAll(".for-opp").forEach(function (el) {
        el.hidden = !opp; el.querySelectorAll("input,select,textarea").forEach(function (i) { i.disabled = !opp; });
      });
      pub.querySelectorAll(".for-nonopp").forEach(function (el) {
        el.hidden = opp; el.querySelectorAll("input,select,textarea").forEach(function (i) { i.disabled = opp; });
      });
    };
    pub.querySelectorAll("input[name=category]").forEach(function (r) { r.addEventListener("change", syncExpo); });
    syncExpo();
    // a caixa de texto cresce com o que se escreve
    pub.querySelectorAll("textarea[data-autogrow]").forEach(function (t) {
      var grow = function () { t.style.height = "auto"; t.style.height = (t.scrollHeight + 2) + "px"; };
      t.addEventListener("input", grow); grow();
    });
    // o botão não deixa enviar duas vezes
    pub.addEventListener("submit", function (e) {
      var b = pub.querySelector(".cmp-bar button");
      if (b) setTimeout(function () { if (!e.defaultPrevented) b.disabled = true; }, 0);
    });
  }

  // Filtros: enviar ao mudar
  document.querySelectorAll("form[data-autosubmit] input[type=radio]").forEach(function (r) {
    r.addEventListener("change", function () { r.form.requestSubmit ? r.form.requestSubmit() : r.form.submit(); });
  });
  document.querySelectorAll("form[data-autosubmit] select").forEach(function (s) {
    s.addEventListener("change", function () { s.form.submit(); });
  });

  // Início: o seletor de expo da pesquisa ajusta a largura ao texto escolhido
  document.querySelectorAll(".hm-chip select").forEach(function (sel) {
    var fit = function () {
      var t = sel.options[sel.selectedIndex] ? sel.options[sel.selectedIndex].text : "";
      sel.style.width = (t.length * 0.6 + 1.5) + "em";
    };
    sel.addEventListener("change", fit);
    fit();
  });

  // Regras da palavra-passe fora do registo (ex.: página de segurança)
  document.querySelectorAll("ul.pw-rules[data-for]").forEach(function (ul) {
    var input = document.getElementById(ul.getAttribute("data-for"));
    if (!input) return;
    var check = function () {
      var v = input.value;
      ul.querySelectorAll("li").forEach(function (li) {
        var r = li.getAttribute("data-rule");
        li.classList.toggle("ok", r === "len" ? v.length >= 10 : (/[a-z]/i.test(v) && /\d/.test(v)));
      });
    };
    input.addEventListener("input", check);
  });

  // Interruptores que guardam sozinhos (Definições → notificações)
  var toast = function (text, bad, link, linkText) {
    var t = document.createElement("div");
    t.className = "toast" + (bad ? " is-bad" : "") + (link ? " has-link" : "");
    t.setAttribute("role", "status");
    var sp = document.createElement("span"); sp.textContent = text; t.appendChild(sp);
    if (link) { var a = document.createElement("a"); a.href = link; a.textContent = linkText; t.appendChild(a); }
    document.body.appendChild(t);
    requestAnimationFrame(function () { t.classList.add("in"); });
    setTimeout(function () { t.classList.remove("in"); setTimeout(function () { t.remove(); }, 300); }, link ? 4000 : 2200);
  };
  // Entrar com Google pelo Firebase (como no Império Muambumba e na Townly): abre a janela do Google com as contas
  // do aparelho; depois o servidor confirma o token e entra na Expo Empodera+.
  var fbMeta = document.querySelector('meta[name="ej-firebase"]');
  if (fbMeta) {
    var fbCfg = null; try { fbCfg = JSON.parse(fbMeta.getAttribute("content")); } catch (e) {}
    var fbBusy = false;
    document.addEventListener("click", function (e) {
      var a = e.target.closest && e.target.closest('a[data-social][href*="/entrar/google"]');
      if (!a || !fbCfg || !window.EJ_firebase) return;
      e.preventDefault();
      if (fbBusy) return;
      fbBusy = true; a.classList.add("is-busy"); a.setAttribute("aria-busy", "true");
      var done = function () { fbBusy = false; a.classList.remove("is-busy"); a.removeAttribute("aria-busy"); };
      window.EJ_firebase.google(fbCfg).then(function (token) {
        var fd = new FormData(); fd.append("csrf_token", csrfValue()); fd.append("token", token);
        return fetch("/entrar/google/firebase", { method: "POST", body: fd, credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
          .then(function (r) { return r.json().catch(function () { return {}; }); })
          .then(function (d) {
            if (d && d.go) { location.href = d.go; return; }
            done(); toast((d && d.error) || T("Não foi possível entrar com Google. Tenta de novo."), true);
          });
      }).catch(function (err) {
        done();
        var code = (err && err.code) || "";
        if (code === "auth/popup-closed-by-user" || code === "auth/cancelled-popup-request" || code === "auth/user-cancelled") return;
        if (code === "auth/popup-blocked") { toast(T("O navegador bloqueou a janela do Google. Permite janelas para este site e tenta de novo."), true); return; }
        if (code === "auth/network-request-failed") { toast(T("Sem ligação à Internet. Tenta de novo."), true); return; }
        if (code === "auth/unauthorized-domain") { toast(T("Este endereço ainda não está autorizado no Firebase."), true); return; }
        if (code === "auth/operation-not-allowed") { toast(T("A entrada com Google ainda não está ligada no Firebase."), true); return; }
        toast(T("Não foi possível entrar com Google. Tenta de novo."), true);
      });
    });
  }
  document.querySelectorAll("form[data-autosave]").forEach(function (form) {
    form.addEventListener("change", function () {
      fetch(form.action, { method: "POST", body: new FormData(form), credentials: "same-origin", redirect: "follow" })
        .then(function (r) { if (!r.ok) throw new Error(r.status); toast(T("Preferências guardadas")); })
        .catch(function () { form.submit(); });
    });
  });

  // Publicações: gostar sem recarregar a página e partilhar como nas redes sociais
  bindAll("form[data-like]", function (form) {
    form.addEventListener("submit", function (e) {
      if (!window.fetch) return;
      e.preventDefault();
      var btn = form.querySelector(".post-like");
      var n = form.querySelector("[data-like-count]");
      var wasOn = btn.classList.contains("is-on");
      btn.classList.toggle("is-on", !wasOn);
      btn.setAttribute("aria-pressed", String(!wasOn));
      n.textContent = String(Math.max(0, parseInt(n.textContent || "0", 10) + (wasOn ? -1 : 1)));
      if (!wasOn) { btn.classList.remove("pop"); void btn.offsetWidth; btn.classList.add("pop"); }
      fetch(form.action, { method: "POST", body: new FormData(form), credentials: "same-origin",
                           headers: { "X-Requested-With": "fetch" } })
        .then(function (r) {
          if (r.redirected && r.url.indexOf("/login") !== -1) { window.location.href = r.url; return null; }
          if (!r.ok) throw new Error(r.status);
          return r.json();
        })
        .then(function (d) {
          if (!d) return;
          btn.classList.toggle("is-on", d.liked);
          btn.setAttribute("aria-pressed", String(d.liked));
          n.textContent = String(d.count);
        })
        .catch(function () {
          btn.classList.toggle("is-on", wasOn);
          btn.setAttribute("aria-pressed", String(wasOn));
          n.textContent = String(Math.max(0, parseInt(n.textContent, 10) + (wasOn ? 1 : -1)));
          if (typeof toast === "function") toast(T("Não foi possível guardar o gosto"), true);
        });
    });
  });
  // Guardar publicações (fica em Perfil › Guardados)
  bindAll("form[data-save]", function (form) {
    form.addEventListener("submit", function (e) {
      if (!window.fetch) return;
      e.preventDefault();
      var btn = form.querySelector(".post-save"), label = btn.querySelector(".post-n");
      var id = form.action.match(/projetos\/(\d+)\//)[1];
      var set = function (on) {
        document.querySelectorAll('form[data-save][action*="/projetos/' + id + '/"] .post-save').forEach(function (b) {
          b.classList.toggle("is-on", on); b.setAttribute("aria-pressed", String(on));
          b.setAttribute("aria-label", T(on ? "Remover dos guardados" : "Guardar"));
          var l = b.querySelector(".post-n"); if (l) l.textContent = T(on ? "Guardado" : "Guardar");
        });
      };
      var was = btn.classList.contains("is-on");
      set(!was);
      if (!was) { btn.classList.remove("pop"); void btn.offsetWidth; btn.classList.add("pop"); }
      fetch(form.action, { method: "POST", body: new FormData(form), credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
        .then(function (r) {
          if (r.redirected && r.url.indexOf("/login") !== -1) { window.location.href = r.url; return null; }
          if (!r.ok) throw new Error(r.status); return r.json();
        })
        .then(function (d) {
          if (!d) return;
          set(d.saved);
          toast(T(d.saved ? "Guardado" : "Removido dos guardados"), false, d.saved ? "/painel/?tab=guardados" : null, T("Ver"));
        })
        .catch(function () { set(was); toast(T("Não foi possível guardar"), true); });
    });
  });
  var copyLink = function (url, title) {
    if (navigator.share && !window.matchMedia("(pointer: fine)").matches) { navigator.share({ title: title || "Expo Empodera+", url: url }).catch(function () {}); return; }
    if (navigator.clipboard) {
      navigator.clipboard.writeText(url).then(function () { toast(T("Link copiado")); }, function () { window.prompt(T("Copia o link:"), url); });
    } else { window.prompt(T("Copia o link:"), url); }
  };
  var shareSheet = document.getElementById("s-sheet");
  bindAll("[data-share]", function (b) {
    b.addEventListener("click", function () {
      var url = b.getAttribute("data-share"), title = b.getAttribute("data-share-title") || "Expo Empodera+";
      var sheetUrl = b.getAttribute("data-share-sheet");
      if (sheetUrl && shareSheet && window.fetch) { openShare(sheetUrl, url, title, b); return; }
      copyLink(url, title);
    });
  });
  // Partilhar com quem sigo
  var openShare = function () {};
  if (shareSheet) {
    var sList = document.getElementById("s-list"), sForm = document.getElementById("s-form");
    var sSend = sForm.querySelector("button[type=submit]"), sNote = document.getElementById("s-note");
    var sCopy = shareSheet.querySelector("[data-s-copy]");
    var sPost = null, sLink = null, sTitle = null, sBack = null;
    var sClose = function () {
      shareSheet.classList.remove("is-open"); document.documentElement.classList.remove("sheet-lock");
      setTimeout(function () { shareSheet.hidden = true; }, 260); if (sBack) sBack.focus();
    };
    shareSheet.querySelectorAll("[data-sheet-close]").forEach(function (x) { x.addEventListener("click", sClose); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !shareSheet.hidden) sClose(); });
    var sSync = function () { sSend.disabled = !sList.querySelector("input:checked"); };
    sList.addEventListener("change", sSync);
    openShare = function (sheetUrl, link, title, from) {
      sLink = link; sTitle = title; sBack = from; sNote.value = "";
      sList.innerHTML = '<div class="c-loading"><span></span><span></span><span></span></div>';
      shareSheet.hidden = false; requestAnimationFrame(function () { shareSheet.classList.add("is-open"); });
      document.documentElement.classList.add("sheet-lock");
      fetch(sheetUrl, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } }).then(function (r) { return r.json(); }).then(function (d) {
        sPost = d.post_url; sList.innerHTML = d.html; sSync();
        sForm.querySelector(".s-foot").hidden = !d.count;
      }).catch(function () { sClose(); copyLink(link, title); });
    };
    sCopy.addEventListener("click", function () { sClose(); copyLink(sLink, sTitle); });
    sForm.addEventListener("submit", function (e) {
      e.preventDefault();
      if (!sPost) return;
      sSend.disabled = true;
      fetch(sPost, { method: "POST", body: new FormData(sForm), credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
        .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.error); return d; }); })
        .then(function (d) {
          sClose();
          toast(d.sent === 1 ? T("Enviado") : T("Enviado para ") + d.sent + T(" conversas"), false, d.chat_url, T("Ver conversa"));
        })
        .catch(function (err) { toast(err.message || T("Não foi possível partilhar"), true); sSync(); });
    });
  }

  // Seguir / A seguir: muda todos os botões da mesma pessoa na página
  document.addEventListener("submit", function (e) {
    var f = e.target.closest && e.target.closest("form[data-follow]");
    if (!f || !window.fetch) return;
    e.preventDefault();
    var uid = f.getAttribute("data-follow");
    fetch(f.action, { method: "POST", body: new FormData(f), credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { if (r.redirected) { window.location.href = r.url; throw new Error("login"); } return r.json(); })
      .then(function (d) {
        document.querySelectorAll('form[data-follow="' + uid + '"] button').forEach(function (btn) {
          btn.classList.toggle("is-on", d.following); btn.setAttribute("aria-pressed", String(d.following));
          btn.textContent = d.following ? T("A seguir") : T("Seguir");
        });
        document.querySelectorAll('[data-followers="' + uid + '"]').forEach(function (n) { n.textContent = String(d.followers); });
      }).catch(function () {});
  });

  // Menu ⋯ das publicações: fecha ao tocar fora
  document.addEventListener("click", function (e) {
    document.querySelectorAll("details.post-menu[open]").forEach(function (d) { if (!d.contains(e.target)) d.removeAttribute("open"); });
  });

  // Ver fotos em ecrã inteiro (no Início, nos comentários e na galeria)
  var lb = null;
  var openViewer = function (urls, start) {
    if (!lb) {
      lb = document.createElement("div"); lb.className = "lb"; lb.setAttribute("role", "dialog"); lb.setAttribute("aria-modal", "true");
      lb.setAttribute("aria-label", T("Foto"));
      lb.innerHTML = '<div class="lb-track"></div><button type="button" class="lb-x" aria-label="' + T("Fechar") + '">×</button><span class="lb-n"></span>';
      document.body.appendChild(lb);
      var track = lb.querySelector(".lb-track");
      lb.querySelector(".lb-x").addEventListener("click", closeViewer);
      track.addEventListener("click", function (e) { if (e.target === track || e.target.classList.contains("lb-slide")) closeViewer(); });
      track.addEventListener("scroll", function () {
        var i = Math.round(track.scrollLeft / Math.max(1, track.clientWidth));
        var total = track.children.length;
        lb.querySelector(".lb-n").textContent = total > 1 ? (i + 1) + " / " + total : "";
      }, { passive: true });
      document.addEventListener("keydown", function (e) {
        if (!lb || !lb.classList.contains("is-open")) return;
        if (e.key === "Escape") closeViewer();
        if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
          track.scrollBy({ left: (e.key === "ArrowRight" ? 1 : -1) * track.clientWidth, behavior: "smooth" });
        }
      });
    }
    document.querySelectorAll("video[data-autoplay]").forEach(function (v) { v.pause(); });
    var tr = lb.querySelector(".lb-track"); tr.innerHTML = "";
    urls.forEach(function (u) {
      var sl = document.createElement("div"); sl.className = "lb-slide";
      var vid = /\.(mp4|mov|m4v|webm)$/i.test(u);
      var im = document.createElement(vid ? "video" : "img"); im.src = u;
      if (vid) { im.controls = true; im.playsInline = true; im.preload = "metadata"; } else { im.alt = ""; }
      sl.appendChild(im); tr.appendChild(sl);
    });
    lb.hidden = false; document.documentElement.classList.add("sheet-lock");
    requestAnimationFrame(function () {
      lb.classList.add("is-open");
      tr.scrollLeft = (start || 0) * tr.clientWidth;
      lb.querySelector(".lb-n").textContent = urls.length > 1 ? ((start || 0) + 1) + " / " + urls.length : "";
    });
    lb.querySelector(".lb-x").focus();
  };
  var closeViewer = function () {
    if (!lb) return;
    lb.classList.remove("is-open"); document.documentElement.classList.remove("sheet-lock");
    setTimeout(function () { lb.hidden = true; lb.querySelector(".lb-track").innerHTML = ""; }, 220);
  };
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-lightbox]");
    if (!b) return;
    e.preventDefault();
    openViewer(b.getAttribute("data-lightbox").split("|"), parseInt(b.getAttribute("data-index") || "0", 10));
  });

  // ---------------------------------------------------------------- Fotos
  // Reduz fotos do telemóvel antes de enviar (mais rápido e sem erros de tamanho)
  var loadImage = function (file) {
    return new Promise(function (res, rej) {
      var url = URL.createObjectURL(file), img = new Image();
      img.onload = function () { res({ img: img, url: url }); };
      img.onerror = function () { URL.revokeObjectURL(url); rej(new Error("img")); };
      img.src = url;
    });
  };
  var compress = function (file, max, square) {
    if (!file.type || !/^image\//.test(file.type) || !window.HTMLCanvasElement) return Promise.resolve(file);
    return loadImage(file).then(function (o) {
      var sw = o.img.naturalWidth, sh = o.img.naturalHeight, sx = 0, sy = 0;
      if (square) { var m = Math.min(sw, sh); sx = (sw - m) / 2; sy = (sh - m) / 2; sw = sh = m; }
      var scale = Math.min(1, max / Math.max(sw, sh));
      var w = Math.round(sw * scale), h = Math.round(sh * scale);
      var c = document.createElement("canvas"); c.width = w; c.height = h;
      var ctx = c.getContext("2d"); ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, w, h);
      ctx.drawImage(o.img, sx, sy, sw, sh, 0, 0, w, h);
      URL.revokeObjectURL(o.url);
      return new Promise(function (r) {
        c.toBlob(function (b) {
          r(b && b.size < file.size * 1.2 ? new File([b], (file.name.replace(/\.[^.]+$/, "") || "foto") + ".jpg", { type: "image/jpeg" }) : file);
        }, "image/jpeg", 0.85);
      });
    }).catch(function () { return file; });
  };
  var canSetFiles = (function () { try { return !!new DataTransfer(); } catch (e) { return false; } })();
  var setFiles = function (input, files) {
    if (!canSetFiles) return;
    var dt = new DataTransfer(); files.forEach(function (f) { dt.items.add(f); }); input.files = dt.files;
  };


  // ---------------------------------------------------------------- Curso ou profissão (registo e perfil)
  var fold = function (t) { return (t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim(); };
  document.querySelectorAll("[data-area-pick]").forEach(function (box) {
    var inp = box.querySelector("input[name=area]"), opts = Array.prototype.slice.call(box.querySelectorAll(".ap-opt[data-area]"));
    var own = box.querySelector("[data-ap-own]"), none = box.querySelector("[data-ap-none]"), cap = box.querySelector("[data-ap-cap]");
    var clear = box.querySelector("[data-ap-clear]");
    var render = function () {
      var q = fold(inp.value), shown = 0, exact = false;
      opts.forEach(function (b) {
        var name = b.getAttribute("data-area"), f = fold(name), on;
        if (f === q) exact = true;
        if (!q) on = b.classList.contains("is-pop") || b.getAttribute("aria-selected") === "true";
        else on = shown < 12 && (f.indexOf(q) !== -1 || fold(b.getAttribute("data-group")).indexOf(q) !== -1);
        b.hidden = !on; if (on) shown++;
        b.setAttribute("aria-selected", f === q && q ? "true" : "false");
      });
      cap.hidden = !!q;
      var custom = q.length >= 2 && !exact;
      own.hidden = !custom;
      if (custom) own.textContent = T("Usar") + " «" + inp.value.trim() + "»";
      none.hidden = !(q && !shown && !custom);
      clear.hidden = !inp.value;
      fit();
    };
    // ecrã fixo (registo): mostra só as opções que cabem inteiras, sem precisar de deslizar
    var list = box.querySelector(".ap-list");
    var fit = function () {
      opts.forEach(function (b) { b.classList.remove("is-cut"); });
      if (list.scrollHeight <= list.clientHeight + 1) return;
      var limit = list.clientHeight;
      opts.forEach(function (b) { if (!b.hidden && b.offsetTop + b.offsetHeight > limit + 1) b.classList.add("is-cut"); });
    };
    var refit = function () { requestAnimationFrame(fit); };
    window.addEventListener("resize", refit);
    if (window.visualViewport) window.visualViewport.addEventListener("resize", refit);
    var stepEl = box.closest(".reg-step");
    if (stepEl && window.MutationObserver) new MutationObserver(refit).observe(stepEl, { attributes: true, attributeFilter: ["hidden"] });
    box.addEventListener("click", function (e) {
      var b = e.target.closest(".ap-opt");
      if (b) {
        inp.value = b.hasAttribute("data-ap-own") ? inp.value.trim() : b.getAttribute("data-area");
        inp.dispatchEvent(new Event("input", { bubbles: true }));
        render(); box.classList.add("is-picked"); setTimeout(function () { box.classList.remove("is-picked"); }, 400);
        return;
      }
      if (e.target.closest("[data-ap-clear]")) { inp.value = ""; render(); inp.focus(); }
    });
    inp.addEventListener("input", render);
    render();
  });

  // ---------------------------------------------------------------- Municípios: sugere os que já existem na província
  var muni = document.querySelector("input[data-muni]"), muniProv = document.querySelector("[data-muni-province]");
  if (muni && muniProv && window.fetch) {
    var dl = document.getElementById(muni.getAttribute("list"));
    var loadMuni = function () {
      if (!muniProv.value || !dl) return;
      fetch("/profissionais/municipios?todos=1&provincia=" + encodeURIComponent(muniProv.value), { credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.json() : { municipios: [] }; })
        .then(function (d) {
          dl.innerHTML = "";
          (d.municipios || []).forEach(function (m) { var o = document.createElement("option"); o.value = m.name; dl.appendChild(o); });
        }).catch(function () {});
    };
    muniProv.addEventListener("change", loadMuni); loadMuni();
  }

  // ---------------------------------------------------------------- Fotos do trabalho: escolher várias, ver e tirar
  // (só as caixas de fotos do perfil; o campo de fotos de Publicar também tem data-photos e tem o seu próprio código)
  document.querySelectorAll("div[data-photos]").forEach(function (wrap) {
    var max = parseInt(wrap.getAttribute("data-photos"), 10) || 6;
    var grid = wrap.querySelector("[data-photos-grid]"), input = wrap.querySelector("[data-photos-input]");
    if (!grid || !input) return;
    var add = input.closest(".sp-add");
    var picked = [];
    var kept = function () { return Array.prototype.slice.call(grid.querySelectorAll("[data-kept]")).filter(function (k) { return !k.classList.contains("is-removed"); }).length; };
    var sync = function () {
      grid.querySelectorAll("[data-new]").forEach(function (n) { n.remove(); });
      picked.forEach(function (f, i) {
        var it = document.createElement("span"); it.className = "sp-item"; it.setAttribute("data-new", "");
        var im = document.createElement("img"); im.alt = ""; im.src = URL.createObjectURL(f); it.appendChild(im);
        var x = document.createElement("button"); x.type = "button"; x.className = "sp-x"; x.setAttribute("aria-label", T("Tirar esta foto"));
        x.innerHTML = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" aria-hidden="true"><path d="M7 7l10 10M17 7L7 17"/></svg>';
        x.addEventListener("click", function () { picked.splice(i, 1); setFiles(input, picked); sync(); });
        it.appendChild(x); grid.insertBefore(it, add);
      });
      add.hidden = kept() + picked.length >= max;
    };
    input.addEventListener("change", function () {
      var files = Array.prototype.slice.call(input.files || []);
      var room = max - kept() - picked.length;
      if (files.length > room) toast(T("Só podes ter ") + max + T(" fotos. Ficaram as primeiras ") + Math.max(0, room) + ".");
      Promise.all(files.slice(0, Math.max(0, room)).map(function (f) { return compress(f, 1600, false); })).then(function (out) {
        picked = picked.concat(out);
        if (canSetFiles) setFiles(input, picked); else picked = out;
        sync();
      });
    });
    grid.querySelectorAll("[data-photo-remove]").forEach(function (cb) {
      cb.addEventListener("change", function () { cb.closest("[data-kept]").classList.toggle("is-removed", cb.checked); sync(); });
    });
    sync();
  });

  // ---------------------------------------------------------------- Pesquisa de profissionais: filtros e «Ver mais»
  var dirForm = document.querySelector("[data-dir-form]");
  if (dirForm) {
    var dProv = dirForm.querySelector("[data-dir-province]"), dMuni = dirForm.querySelector("[data-dir-muni]");
    dirForm.querySelectorAll("select").forEach(function (sel) {
      sel.addEventListener("change", function () {
        if (sel === dProv) { dMuni.value = ""; dMuni.disabled = true; }
        if (dirForm.requestSubmit) dirForm.requestSubmit(); else dirForm.submit();
      });
    });
    document.addEventListener("click", function (e) {
      var more = e.target.closest("[data-dir-more]"); if (!more) return;
      more.disabled = true; more.classList.add("is-loading");
      var params = new URLSearchParams(new FormData(dirForm)); params.set("mais", more.getAttribute("data-dir-more"));
      fetch(dirForm.action + "?" + params.toString(), { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
        .then(function (r) { return r.text(); })
        .then(function (html) {
          var tpl = document.createElement("template"); tpl.innerHTML = html;
          var grid = document.querySelector("[data-dir-results]");
          more.remove(); grid.appendChild(tpl.content); rebind(grid);
        }).catch(function () { more.disabled = false; more.classList.remove("is-loading"); });
    });
  }

  // Perfil: tocar na foto redonda ou na câmara da capa troca logo a imagem (mostra-a já e envia)
  document.querySelectorAll("input[data-quick-photo]").forEach(function (inp) {
    inp.addEventListener("change", function () {
      var f = inp.files && inp.files[0]; if (!f) return;
      var isAvatar = inp.getAttribute("data-quick-photo") === "avatar", frm = inp.form;
      var show = function (file) {
        var url = URL.createObjectURL(file);
        if (isAvatar) {
          var av = frm.querySelector(".pf-avatar");
          av.innerHTML = ""; var im = document.createElement("img"); im.alt = ""; im.src = url; av.appendChild(im); av.classList.add("has-photo");
        } else {
          var band = frm.closest(".pf-band"), cv = band.querySelector(".pf-cover");
          if (!cv) { cv = document.createElement("img"); cv.className = "pf-cover"; cv.alt = ""; band.insertBefore(cv, band.firstChild); }
          cv.src = url; band.classList.add("has-cover");
        }
      };
      (isAvatar ? frm.querySelector(".pf-av-pick") : frm.querySelector(".pf-cover-btn")).classList.add("is-loading");
      compress(f, isAvatar ? 640 : 1600, isAvatar).then(function (out) {
        if (out !== f) setFiles(inp, [out]);
        show(out);
        frm.submit();
      });
    });
  });

  // Foto do grupo (conversas): escolher, reduzir a um quadrado e enviar logo
  var giPhoto = document.querySelector("input[data-gi-photo]");
  if (giPhoto) {
    document.querySelectorAll("[data-gi-pick]").forEach(function (b) { b.addEventListener("click", function () { giPhoto.click(); }); });
    giPhoto.addEventListener("change", function () {
      var f = giPhoto.files && giPhoto.files[0]; if (!f) return;
      var frm = giPhoto.form, av = frm.querySelector(".gi-av");
      if (av) av.classList.add("is-loading");
      compress(f, 800, true).then(function (out) { if (out !== f) setFiles(giPhoto, [out]); frm.submit(); });
    });
  }

  // Publicar: escolher fotos e vídeos como no WhatsApp. Cada foto escolhida fica marcada com o seu número (1, 2, 3…);
  // tocar numa foto tira-a ou volta a pô-la. Só as marcadas são enviadas, pela ordem dos números.
  var phInput = document.querySelector("input[data-photos]");
  var strip = document.getElementById("ph-strip");
  if (phInput && strip) {
    var addTile = strip.querySelector(".ph-add");
    var max = parseInt(strip.getAttribute("data-limit"), 10) || 10;
    var existing = parseInt(strip.getAttribute("data-existing"), 10) || 0;
    var existingVids = strip.querySelectorAll(".ph-tile.is-video:not(.is-new)").length;
    var count = document.querySelector("[data-ph-count]");
    var items = [], busy = 0, waitSubmit = false, form = phInput.form;
    var isVid = function (f) { return /^video\//.test(f.type || "") || /\.(mp4|mov|m4v|webm)$/i.test(f.name || ""); };
    var chosen = function () { return items.filter(function (it) { return it.on; }); };
    var vidsOn = function () { return existingVids + chosen().filter(function (it) { return it.vid; }).length; };
    var sync = function () {
      var on = chosen();
      setFiles(phInput, on.map(function (it) { return it.file; }));
      var order = 0;
      items.forEach(function (it) {
        var t = it.tile; t.classList.toggle("is-off", !it.on);
        t.setAttribute("aria-checked", it.on ? "true" : "false");
        var n = it.on ? ++order : 0;
        t.querySelector(".ph-num").textContent = n ? String(n) : "";
        var cv = t.querySelector(".ph-cover"); if (cv) cv.hidden = !(existing === 0 && n === 1);
        t.setAttribute("aria-label", (it.vid ? T("Vídeo") : T("Foto")) + " " + (items.indexOf(it) + 1) + (it.on ? T(", escolhida") + " (" + n + ")" : T(", por escolher")));
      });
      if (addTile) addTile.hidden = existing + on.length >= max && items.every(function (it) { return it.on; });
      if (count) {
        count.hidden = !items.length;
        var total = existing + on.length;
        count.querySelector("b").textContent = on.length === 1 ? T("1 escolhida") : on.length + " " + T("escolhidas");
        count.querySelector("small").textContent = total + " / " + max;
        count.classList.toggle("is-full", total >= max);
      }
    };
    var tileFor = function (it) {
      var t = document.createElement("button"); t.type = "button";
      t.className = "ph-tile is-new is-pick" + (it.vid ? " is-video" : ""); t.setAttribute("role", "checkbox");
      var media = document.createElement(it.vid ? "video" : "img");
      media.src = URL.createObjectURL(it.file);
      if (it.vid) { media.muted = true; media.playsInline = true; media.preload = "metadata"; } else { media.alt = ""; media.decoding = "async"; }
      media.addEventListener("error", function () { t.classList.add("is-noprev"); });
      t.appendChild(media);
      var ph = document.createElement("span"); ph.className = "ph-noprev"; ph.setAttribute("aria-hidden", "true");
      ph.innerHTML = '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-9 9"/></svg>';
      t.appendChild(ph);
      var cv = document.createElement("span"); cv.className = "ph-cover"; cv.textContent = T("Capa"); cv.hidden = true; t.appendChild(cv);
      var num = document.createElement("span"); num.className = "ph-num"; num.setAttribute("aria-hidden", "true"); t.appendChild(num);
      t.addEventListener("click", function () {
        if (!it.on) {
          if (existing + chosen().length >= max) { toast(T("Já escolheste o máximo de ") + max + T(". Tira uma para pôr esta."), true); return; }
          if (it.vid && vidsOn() >= 2) { toast(T("Só podes ter 2 vídeos por publicação."), true); return; }
        }
        it.on = !it.on; sync();
        t.classList.remove("pop"); void t.offsetWidth; t.classList.add("pop");
        if (navigator.vibrate) try { navigator.vibrate(8); } catch (e) {}
      });
      return t;
    };
    var setBusy = function (d) {
      busy += d;
      if (addTile) addTile.classList.toggle("is-busy", busy > 0);
      strip.classList.toggle("is-busy", busy > 0);
      if (!busy && waitSubmit && form) { waitSubmit = false; if (form.requestSubmit) form.requestSubmit(); else form.submit(); }
    };
    phInput.addEventListener("change", function () {
      var incoming = Array.prototype.slice.call(phInput.files || []);
      if (!incoming.length) { sync(); return; }
      if (!canSetFiles) {  // navegadores muito antigos: envia o que foi escolhido, sem marcar
        items.forEach(function (it) { it.tile.remove(); }); items = [];
        incoming.slice(0, max - existing).forEach(function (f) { var it = { file: f, on: true, vid: isVid(f) }; it.tile = tileFor(it); items.push(it); strip.insertBefore(it.tile, addTile); });
        if (count) { count.hidden = false; count.querySelector("b").textContent = items.length + " " + T("escolhidas"); }
        return;
      }
      var over = 0;
      var fresh = incoming.map(function (f) {
        var it = { file: f, vid: isVid(f), on: true };
        if (it.vid && f.size > 50 * 1024 * 1024) { toast(T("O vídeo é demasiado grande (máx. 50 MB)."), true); return null; }
        return it;
      }).filter(Boolean);
      fresh.forEach(function (it) {
        // entram marcadas enquanto houver lugar; as que passam do limite ficam à vista, por marcar
        if (existing + chosen().length >= max || (it.vid && vidsOn() >= 2)) { it.on = false; over++; }
        it.tile = tileFor(it); items.push(it); strip.insertBefore(it.tile, addTile);
      });
      if (over) toast(T("Podes publicar até ") + max + T(" fotos e 2 vídeos. Toca nas fotos para escolher quais vão."), true);
      sync();
      // reduz as fotos no telemóvel antes de enviar (mais rápido com rede fraca); o servidor aceita também as originais
      fresh.filter(function (it) { return !it.vid; }).forEach(function (it) {
        setBusy(1);
        compress(it.file, 1600, false).then(function (out) { it.file = out; }).catch(function () {}).then(function () { sync(); setBusy(-1); });
      });
    });
    if (form) form.addEventListener("submit", function (e) {
      if (busy > 0) {  // ainda a preparar as fotos: envia sozinho quando acabar
        e.preventDefault(); e.stopImmediatePropagation(); waitSubmit = true;
        toast(T("Um instante: estamos a preparar as fotos…"));
      }
    }, true);
  }
  document.querySelectorAll("[data-confirm-click]").forEach(function (b) {
    b.addEventListener("click", function (e) { if (!window.confirm(b.getAttribute("data-confirm-click"))) e.preventDefault(); });
  });

  // Foto de perfil: recorta ao centro, reduz e mostra logo
  var avInput = document.querySelector("input[data-avatar]");
  if (avInput) {
    var prev = document.getElementById("av-preview");
    var rm = avInput.form.querySelector("input[name=remove_avatar]");
    avInput.addEventListener("change", function () {
      var f = avInput.files && avInput.files[0];
      if (!f) return;
      compress(f, 640, true).then(function (out) {
        setFiles(avInput, [out]);
        prev.innerHTML = ""; var im = document.createElement("img"); im.alt = ""; im.src = URL.createObjectURL(out); prev.appendChild(im);
        prev.classList.add("has-photo"); if (rm) rm.value = "0";
      });
    });
    var rbtn = document.querySelector("[data-remove-avatar]");
    if (rbtn) rbtn.addEventListener("click", function () {
      rm.value = "1"; avInput.value = ""; prev.innerHTML = ""; prev.textContent = prev.getAttribute("data-initials"); prev.classList.remove("has-photo");
      rbtn.hidden = true; toast(T("A foto é removida quando guardares"));
    });
  }

  // Foto de capa do perfil: pré-visualização antes de guardar
  var cvInput = document.querySelector("input[data-cover]");
  if (cvInput) {
    var cvPrev = document.getElementById("cv-preview");
    var cvRm = cvInput.form.querySelector("input[name=remove_cover]");
    cvInput.addEventListener("change", function () {
      var f = cvInput.files && cvInput.files[0];
      if (!f) return;
      compress(f, 1600, false).then(function (out) {
        setFiles(cvInput, [out]);
        var im = cvPrev.querySelector("img") || document.createElement("img"); im.alt = ""; im.src = URL.createObjectURL(out);
        cvPrev.insertBefore(im, cvPrev.firstChild); cvPrev.classList.add("has-photo"); if (cvRm) cvRm.value = "0";
      });
    });
    var cvRbtn = document.querySelector("[data-remove-cover]");
    if (cvRbtn) cvRbtn.addEventListener("click", function () {
      cvRm.value = "1"; cvInput.value = ""; var im = cvPrev.querySelector("img"); if (im) im.remove();
      cvPrev.classList.remove("has-photo"); cvRbtn.hidden = true; toast(T("A foto é removida quando guardares"));
    });
  }

  // ------------------------------------------------------------ Comentários
  // Um só comportamento para a página da publicação e para a folha que abre no Início.
  var csrfValue = function () { var i = document.querySelector("input[name=csrf_token]"); return i ? i.value : ""; };
  var send = function (url, fd) {
    return fetch(url, { method: "POST", body: fd, credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) {
        if (r.redirected && r.url.indexOf("/login") !== -1) { window.location.href = r.url; return Promise.reject(); }
        return r.json().then(function (d) { if (!r.ok) { toast(d.error || T("Não foi possível comentar"), true); return Promise.reject(); } return d; });
      });
  };
  var htmlToNode = function (html) { var t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstElementChild; };
  var setCount = function (n) {
    document.querySelectorAll("[data-comment-count]").forEach(function (c) { c.textContent = String(n); });
    if (activeCount) activeCount.textContent = String(n);
  };
  var activeCount = null;
  var emptyNote = function () { var e = document.createElement("p"); e.className = "c-empty"; e.setAttribute("data-comment-empty", ""); e.textContent = T("Ainda não há comentários. Sê o primeiro a dar feedback."); return e; };

  // escrever: texto, foto, resposta
  var setupComposer = function (f) {
    if (f.getAttribute("data-ready")) return;
    f.setAttribute("data-ready", "1");
    var input = f.querySelector("input[name=body]"), btn = f.querySelector(".c-send");
    var parent = f.querySelector("input[name=parent_id]"), replying = f.querySelector(".c-replying");
    var photo = f.querySelector("input[data-c-photo]"), attach = f.querySelector(".c-attach");
    var picked = null;
    var sync = function () { btn.disabled = !(input.value.trim().length || picked); };
    input.addEventListener("input", sync);
    var clearPhoto = function () {
      picked = null; photo.value = ""; attach.hidden = true;
      var im = attach.querySelector("img"); if (im) im.remove(); sync();
    };
    photo.addEventListener("change", function () {
      var file = photo.files && photo.files[0]; if (!file) return;
      compress(file, 1600, false).then(function (out) {
        picked = out;
        var im = attach.querySelector("img") || document.createElement("img"); im.alt = ""; im.src = URL.createObjectURL(out);
        attach.insertBefore(im, attach.firstChild); attach.hidden = false; sync();
      });
    });
    attach.querySelector("[data-c-unattach]").addEventListener("click", clearPhoto);
    var cancelReply = function () { parent.value = ""; replying.hidden = true; };
    f.querySelector("[data-c-cancel]").addEventListener("click", cancelReply);
    f.startReply = function (id, name) {
      parent.value = id; replying.hidden = false; replying.querySelector("[data-c-to]").textContent = name;
      if (!input.value.trim()) input.value = "@" + name + " ";
      input.focus(); sync();
    };
    f.addEventListener("submit", function (e) {
      if (!window.fetch) return;
      e.preventDefault();
      if (btn.disabled || !f.action) return;
      var fd = new FormData(); fd.append("csrf_token", csrfValue()); fd.append("body", input.value.trim()); fd.append("parent_id", parent.value);
      if (picked) fd.append("image", picked, picked.name || "foto.jpg");
      btn.disabled = true;
      send(f.action, fd).then(function (d) {
        var scope = f.closest(".c-scope"), list = scope.querySelector(".c-list");
        var em = list.querySelector(".c-empty"); if (em) em.remove();
        var node = htmlToNode(d.html);
        if (d.parent_id) {
          var th = list.querySelector('[data-thread="' + d.parent_id + '"] .c-replies');
          if (th) { th.hidden = false; th.appendChild(node); }
        } else {
          var wrap = document.createElement("div"); wrap.className = "c-thread"; wrap.setAttribute("data-thread", d.id);
          var reps = document.createElement("div"); reps.className = "c-replies"; reps.hidden = true;
          wrap.appendChild(node); wrap.appendChild(reps); list.appendChild(wrap);
        }
        node.classList.add("is-new"); node.scrollIntoView({ block: "nearest", behavior: "smooth" });
        input.value = ""; cancelReply(); clearPhoto(); setCount(d.count);
      }).catch(function () {}).then(sync);
    });
  };
  document.querySelectorAll("form[data-c-form]").forEach(setupComposer);

  document.addEventListener("click", function (e) {
    var t = e.target.closest && e.target.closest("[data-c-reply], [data-c-edit]");
    if (!t) return;
    var scope = t.closest(".c-scope"), f = scope && scope.querySelector("form[data-c-form]");
    if (t.hasAttribute("data-c-reply")) {
      if (f && f.startReply) f.startReply(t.getAttribute("data-c-reply"), t.getAttribute("data-name"));
      return;
    }
    // editar o próprio comentário, no sítio
    var item = t.closest(".c-item"); if (!item || item.querySelector(".c-editing")) return;
    var said = item.querySelector("[data-c-body]"), text = said ? said.textContent : "";
    var box = document.createElement("form"); box.className = "c-editing";
    box.innerHTML = '<textarea rows="2" maxlength="500"></textarea><div><button type="button" class="c-act" data-x>' + T("Cancelar") + '</button><button type="submit" class="c-save">' + T("Guardar") + "</button></div>";
    var ta = box.querySelector("textarea"); ta.value = text;
    var textP = item.querySelector(".c-text"); textP.after(box); if (said) said.hidden = true;
    ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length);
    box.querySelector("[data-x]").addEventListener("click", function () { box.remove(); if (said) said.hidden = false; });
    box.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var fd = new FormData(); fd.append("csrf_token", csrfValue()); fd.append("body", ta.value.trim());
      send(t.getAttribute("data-c-edit"), fd).then(function (d) { item.replaceWith(htmlToNode(d.html)); }).catch(function () {});
    });
  });

  document.addEventListener("submit", function (e) {
    var f = e.target;
    if (!window.fetch || !f.matches) return;
    if (f.matches("form[data-c-like]")) {
      e.preventDefault();
      var b = f.querySelector("button"), was = b.classList.contains("is-on");
      var item = f.closest(".c-item"), likes = item.querySelector("[data-c-likes]");
      b.classList.toggle("is-on", !was); b.setAttribute("aria-pressed", String(!was));
      send(f.action, new FormData(f)).then(function (d) {
        b.classList.toggle("is-on", d.liked); b.setAttribute("aria-pressed", String(d.liked));
        likes.textContent = d.count ? String(d.count) : "";
        likes.classList.remove("is-bump"); void likes.offsetWidth; if (d.liked) likes.classList.add("is-bump");
      }).catch(function () { b.classList.toggle("is-on", was); });
    } else if (f.matches("form[data-c-delete]")) {
      e.preventDefault();
      if (!window.confirm(T("Apagar este comentário?"))) return;
      send(f.action, new FormData(f)).then(function (d) {
        var item = f.closest(".c-item"), th = item.closest(".c-thread"), list = item.closest(".c-list");
        if (th && !item.classList.contains("is-reply")) th.remove(); else item.remove();
        if (th && item.classList.contains("is-reply")) { var r = th.querySelector(".c-replies"); if (r && !r.children.length) r.hidden = true; }
        if (list && !list.querySelector(".c-thread")) list.appendChild(emptyNote());
        setCount(d.count);
      }).catch(function () { toast(T("Não foi possível apagar"), true); });
    }
  }, true);

  // Folha de comentários a partir do Início
  var sheet = document.getElementById("c-sheet");
  if (sheet) {
    var list = document.getElementById("c-list");
    var sheetForm = sheet.querySelector("form[data-c-form]");
    var login = document.getElementById("c-login");
    var lastFocus = null;
    var close = function () {
      sheet.classList.remove("is-open");
      document.documentElement.classList.remove("sheet-lock");
      setTimeout(function () { sheet.hidden = true; }, 260);
      if (lastFocus) lastFocus.focus();
    };
    sheet.querySelectorAll("[data-sheet-close]").forEach(function (b) { b.addEventListener("click", close); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !sheet.hidden) close(); });
    bindAll("[data-comments]", function (a) {
      a.addEventListener("click", function (e) {
        if (!window.fetch) return;
        e.preventDefault();
        lastFocus = a; activeCount = a.querySelector("[data-comment-count]");
        list.innerHTML = '<div class="c-loading"><span></span><span></span><span></span></div>';
        sheet.hidden = false;
        requestAnimationFrame(function () { sheet.classList.add("is-open"); });
        document.documentElement.classList.add("sheet-lock");
        fetch(a.getAttribute("data-comments"), { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
          .then(function (r) { return r.json(); })
          .then(function (d) {
            list.innerHTML = d.html;
            if (sheetForm) sheetForm.action = d.post_url;
            if (login) login.href = d.login_url;
            list.scrollTop = list.scrollHeight;
            var inp = sheetForm && sheetForm.querySelector("input[name=body]");
            if (inp && window.matchMedia("(pointer: fine)").matches) inp.focus();
          })
          .catch(function () { window.location.href = a.href; });
      });
    });
  }

  // Início e Expos: quando chegas ao fim, as publicações seguintes aparecem sozinhas
  var more = document.querySelector("a[data-more]");
  if (more && window.fetch && "IntersectionObserver" in window) {
    var feedEl = document.querySelector(".post-feed"), loading = false;
    var io = new IntersectionObserver(function (entries) {
      if (!entries[0].isIntersecting || loading || !more.href) return;
      loading = true; more.classList.add("is-busy");
      fetch(more.href, { credentials: "same-origin" }).then(function (r) { return r.text(); }).then(function (html) {
        var doc = new DOMParser().parseFromString(html, "text/html");
        doc.querySelectorAll(".post-feed > article").forEach(function (a) {
          if (document.getElementById(a.id)) return;
          var node = document.importNode(a, true); feedEl.appendChild(node); rebind(node);
        });
        var next = doc.querySelector("a[data-more]");
        if (next) { more.href = next.getAttribute("href"); } else { io.disconnect(); more.remove(); }
      }).catch(function () {}).then(function () { loading = false; if (more) more.classList.remove("is-busy"); });
    }, { rootMargin: "600px 0px" });
    io.observe(more);
  }

  // Publicação aberta: fotos que deslizam, com contador e pontos
  document.querySelectorAll("[data-pd-track]").forEach(function (tr) {
    var box = tr.parentNode, dots = box.querySelectorAll(".pd-dots i"), count = box.querySelector("[data-pd-count]");
    if (!dots.length) return;
    tr.addEventListener("scroll", function () {
      var i = Math.round(tr.scrollLeft / Math.max(1, tr.clientWidth));
      dots.forEach(function (d, k) { d.classList.toggle("on", k === i); });
      if (count) count.textContent = (i + 1) + "/" + dots.length;
    }, { passive: true });
  });
  // O ícone de comentários leva à caixa de escrever
  document.querySelectorAll("[data-focus-comment]").forEach(function (a) {
    a.addEventListener("click", function () {
      var inp = document.getElementById("cm-input");
      if (inp) setTimeout(function () { inp.focus({ preventScroll: true }); }, 350);
    });
  });

  // Pesquisa do Início: simples, como no Instagram (Cancelar ao lado, × para limpar)
  var sForm2 = document.querySelector("form[data-search]");
  if (sForm2) {
    var sq = sForm2.querySelector("input[name=q]"), sClr = sForm2.querySelector("[data-search-clear]");
    var sSyncQ = function () { sClr.hidden = !sq.value; };
    sq.addEventListener("focus", function () { sForm2.classList.add("is-active"); });
    sq.addEventListener("blur", function () { if (!sq.value) sForm2.classList.remove("is-active"); });
    // ao vivo: a cada letra aparecem as pessoas, áreas, Expos e publicações que começam por ela
    var srp = document.getElementById("srp"), hm = sForm2.closest(".hm") || document.body;
    var srT = null, srCtl = null, srLast = "";
    var srShow = function (on) { srp.hidden = !on; hm.classList.toggle("is-searching", on); };
    var srRun = function () {
      var v = sq.value.trim();
      if (!srp) return;
      if (!v) { srLast = ""; srShow(false); srp.innerHTML = ""; return; }
      if (v === srLast) return;
      srLast = v;
      if (srCtl && srCtl.abort) srCtl.abort();
      srCtl = window.AbortController ? new AbortController() : null;
      srp.classList.add("is-loading"); srShow(true);
      fetch(srp.getAttribute("data-live-results") + "?q=" + encodeURIComponent(v),
            { credentials: "same-origin", headers: { "X-Requested-With": "fetch" }, signal: srCtl ? srCtl.signal : undefined })
        .then(function (r) { return r.text(); })
        .then(function (html) { if (sq.value.trim() !== v) return; srp.innerHTML = html; srp.classList.remove("is-loading"); })
        .catch(function () {});
    };
    sq.addEventListener("input", function () { sSyncQ(); clearTimeout(srT); srT = setTimeout(srRun, 110); });
    sClr.addEventListener("click", function () { sq.value = ""; sSyncQ(); srRun(); sq.focus(); });
    sForm2.querySelector("[data-search-cancel]").addEventListener("click", function () {
      sq.value = ""; sSyncQ(); srRun(); sq.blur(); sForm2.classList.remove("is-active");
    });
    sForm2.addEventListener("submit", function (e) { if (!sq.value.trim()) e.preventDefault(); });
    // fila das áreas: desliza com o dedo, com o rato (arrastar) e com a roda; o esbatido à direita mostra que há mais
    document.querySelectorAll("[data-hscroll]").forEach(function (row) {
      var edge = function () { row.classList.toggle("is-end", row.scrollLeft + row.clientWidth >= row.scrollWidth - 4); };
      row.addEventListener("scroll", edge, { passive: true }); window.addEventListener("resize", edge); edge();
      row.addEventListener("wheel", function (e) {
        if (Math.abs(e.deltaY) > Math.abs(e.deltaX) && row.scrollWidth > row.clientWidth) { row.scrollLeft += e.deltaY; e.preventDefault(); }
      }, { passive: false });
      var dr = null;
      row.addEventListener("pointerdown", function (e) { if (e.pointerType !== "mouse") return; dr = { x: e.clientX, l: row.scrollLeft, moved: false }; });
      window.addEventListener("pointermove", function (e) {
        if (!dr) return;
        var dx = e.clientX - dr.x;
        if (Math.abs(dx) > 4) { dr.moved = true; row.classList.add("is-drag"); }
        row.scrollLeft = dr.l - dx;
      });
      window.addEventListener("pointerup", function () { if (!dr) return; setTimeout(function () { row.classList.remove("is-drag"); }, 0); dr = null; });
    });
    // «Outra»: a área não está nos cartões — escreve-se o que se procura
    var other = document.querySelector("[data-sug-other]");
    if (other) other.addEventListener("click", function () {
      sq.placeholder = T("Escreve a área ou o que procuras…");
      sForm2.classList.add("is-active", "is-hint");
      sForm2.scrollIntoView({ block: "center", behavior: "smooth" });
      sq.focus({ preventScroll: true });
      setTimeout(function () { sForm2.classList.remove("is-hint"); }, 1400);
    });
  }

  // Carrossel de fotos e vídeos: pontinhos como no Instagram (no máximo 5; os das pontas encolhem quando há mais)
  var MAXD = 5;
  var paintDots = function (box, n, i) {
    var vis = Math.min(n, MAXD);
    if (box.children.length !== vis) { box.innerHTML = ""; for (var k = 0; k < vis; k++) box.appendChild(document.createElement("i")); }
    var start = n <= MAXD ? 0 : Math.min(Math.max(i - 2, 0), n - MAXD);
    for (var j = 0; j < vis; j++) {
      var idx = start + j, d = box.children[j], cls = idx === i ? "on" : "";
      if (n > MAXD) {
        if ((j === 0 && start > 0) || (j === vis - 1 && start + MAXD < n)) cls += " sm";
        else if ((j === 1 && start > 0) || (j === vis - 2 && start + MAXD < n)) cls += " md";
      }
      d.className = cls.trim();
    }
  };
  var vidIO = ("IntersectionObserver" in window) ? new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      var v = e.target;
      if (e.isIntersecting && e.intersectionRatio >= 0.6) { var pr = v.play(); if (pr && pr.catch) pr.catch(function () {}); }
      else v.pause();
    });
  }, { threshold: [0, 0.6] }) : null;
  bindAll("[data-car]", function (car) {
    var tr = car.querySelector(".car-track"), dots = car.querySelector(".car-dots");
    // sem tamanho guardado (vídeo ou foto antiga): a caixa ajusta-se à 1.ª foto ou vídeo assim que carrega
    if (car.hasAttribute("data-car-fit")) {
      var first = tr.querySelector(".car-img, video");
      var apply = function (w, h) { if (w && h) car.style.setProperty("--ar", String(Math.min(1.91, Math.max(0.8, w / h)))); };
      if (first && first.tagName === "VIDEO") {
        if (first.readyState >= 1) apply(first.videoWidth, first.videoHeight);
        else first.addEventListener("loadedmetadata", function () { apply(first.videoWidth, first.videoHeight); }, { once: true });
      } else if (first) {
        if (first.complete && first.naturalWidth) apply(first.naturalWidth, first.naturalHeight);
        else first.addEventListener("load", function () { apply(first.naturalWidth, first.naturalHeight); }, { once: true });
      }
    }
    var n = tr.children.length, cur = 0;
    if (dots) paintDots(dots, n, 0);
    tr.addEventListener("scroll", function () {
      var i = Math.round(tr.scrollLeft / Math.max(1, tr.clientWidth));
      if (i === cur) return;
      cur = i;
      if (dots) paintDots(dots, n, i);
      // só toca o vídeo que está à vista
      tr.querySelectorAll("video").forEach(function (v, k) { if (v.closest(".car-slide") !== tr.children[i]) v.pause(); });
      var vv = tr.children[i] && tr.children[i].querySelector("video");
      if (vv) { var pr = vv.play(); if (pr && pr.catch) pr.catch(function () {}); }
    }, { passive: true });
    car.querySelectorAll("video[data-autoplay]").forEach(function (v) {
      if (vidIO) vidIO.observe(v);
      var slide = v.closest(".car-slide");
      v.addEventListener("play", function () { slide.classList.remove("is-paused"); });
      v.addEventListener("pause", function () { slide.classList.add("is-paused"); });
      v.addEventListener("click", function () {
        var post = v.closest("article.post");
        if (post && window.EJ_reel) { window.EJ_reel.fromFeed(post); return; }   // como no Instagram: abre em ecrã inteiro
        if (v.paused) v.play(); else v.pause();
      });
    });
    car.querySelectorAll("[data-sound]").forEach(function (b) {
      b.addEventListener("click", function (e) {
        e.stopPropagation();
        var v = b.parentNode.querySelector("video"), on = v.muted;
        document.querySelectorAll("video[data-autoplay]").forEach(function (o) { if (o !== v) o.muted = true; });
        document.querySelectorAll("[data-sound]").forEach(function (o) { if (o !== b) { o.classList.remove("is-on"); o.setAttribute("aria-pressed", "false"); } });
        v.muted = !on; b.classList.toggle("is-on", on); b.setAttribute("aria-pressed", String(on));
        b.setAttribute("aria-label", on ? T("Desligar o som") : T("Ligar o som"));
        if (v.paused) v.play();
      });
    });
  });

  // ---------------------------------------------------------------- Foto de perfil em grande (como no Instagram)
  // Tocar na foto de outra pessoa (ou manter carregado na tua) faz a foto sair do sítio e crescer até ao centro,
  // com o fundo escurecido e desfocado. Tocar fora, deslizar para baixo ou voltar atrás devolve-a ao lugar.
  (function () {
    var ov = null, fig = null, bg = null, cap = null, src = null, busy = false, pushed = false;
    var calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var build = function () {
      ov = document.createElement("div"); ov.className = "avz"; ov.hidden = true;
      ov.setAttribute("role", "dialog"); ov.setAttribute("aria-modal", "true");
      ov.innerHTML = '<div class="avz-bg"></div><figure class="avz-fig"><img class="avz-img" alt="" draggable="false"></figure><p class="avz-name"></p>';
      document.body.appendChild(ov);
      fig = ov.querySelector(".avz-fig"); bg = ov.querySelector(".avz-bg"); cap = ov.querySelector(".avz-name");
      var drag = null;
      ov.addEventListener("pointerdown", function (e) { if (busy) return; drag = { y: e.clientY, dy: 0, id: e.pointerId }; try { ov.setPointerCapture(e.pointerId); } catch (x) { /* ok */ } });
      ov.addEventListener("pointermove", function (e) {
        if (!drag || e.pointerId !== drag.id) return;
        drag.dy = Math.max(-40, e.clientY - drag.y);
        var k = Math.min(1, Math.abs(drag.dy) / 380);
        fig.style.transform = "translateY(" + drag.dy + "px) scale(" + (1 - k * 0.25) + ")";
        bg.style.opacity = String(1 - k); cap.style.opacity = String(Math.max(0, 1 - k * 5));
      });
      var up = function (e) {
        if (!drag || e.pointerId !== drag.id) return;
        var d = drag; drag = null;
        if (Math.abs(d.dy) < 8 || d.dy > 90) { close(true); return; }   // um toque ou deslizar para baixo fecha
        fig.animate([{ transform: fig.style.transform }, { transform: "none" }], { duration: 260, easing: "cubic-bezier(.2,1.3,.4,1)" });
        fig.style.transform = ""; bg.style.opacity = ""; cap.style.opacity = "";
      };
      ov.addEventListener("pointerup", up); ov.addEventListener("pointercancel", up);
      document.addEventListener("keydown", function (e) { if (e.key === "Escape" && ov && !ov.hidden) close(true); });
      window.addEventListener("popstate", function () { if (ov && !ov.hidden) { pushed = false; close(false); } });
    };
    var spot = function () {
      var s = Math.round(Math.min(window.innerWidth * 0.8, window.innerHeight * 0.52, 360));
      return { s: s, x: (window.innerWidth - s) / 2, y: (window.innerHeight - s) / 2 - 24 };
    };
    var fromTransform = function (el, t) {
      var r = el.getBoundingClientRect();
      return "translate(" + (r.left + r.width / 2 - (t.x + t.s / 2)) + "px," + (r.top + r.height / 2 - (t.y + t.s / 2)) + "px) scale(" + (r.width / t.s) + ")";
    };
    var show = function (el) {
      if (busy || (ov && !ov.hidden)) return;
      if (!ov) build();
      src = el; busy = true;
      var t = spot();
      fig.style.left = t.x + "px"; fig.style.top = t.y + "px"; fig.style.width = fig.style.height = t.s + "px";
      fig.style.transform = ""; bg.style.opacity = ""; cap.style.opacity = "";
      fig.querySelector("img").src = el.getAttribute("data-avatar-view");
      cap.textContent = el.getAttribute("data-avatar-name") || "";
      cap.style.top = (t.y + t.s + 22) + "px";
      ov.setAttribute("aria-label", cap.textContent);
      ov.hidden = false; document.documentElement.classList.add("avz-lock");
      var ring = el.querySelector(".pf-avatar") || el;
      ring.classList.add("avz-from");
      var start = fromTransform(ring, t);
      var end = function () { busy = false; };
      if (calm) { ov.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160 }).onfinish = end; }
      else {
        bg.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 240, easing: "ease-out" });
        cap.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: 260, delay: 140, easing: "ease-out", fill: "backwards" });
        fig.animate([{ transform: start, borderRadius: "50%" }, { transform: "none", borderRadius: "50%" }],
          { duration: 460, easing: "cubic-bezier(.18,1.28,.32,1)" }).onfinish = end;
      }
      try { history.pushState({ avz: 1 }, ""); pushed = true; } catch (x) { pushed = false; }
    };
    var close = function (goBack) {
      if (!ov || ov.hidden) return;
      if (goBack && pushed) { pushed = false; history.back(); return; }   // o popstate fecha
      var ring = src && (src.querySelector(".pf-avatar") || src);
      var t = spot();
      var finish = function () {
        ov.hidden = true; document.documentElement.classList.remove("avz-lock");
        if (ring) ring.classList.remove("avz-from");
        fig.style.transform = ""; bg.style.opacity = ""; cap.style.opacity = ""; busy = false;
      };
      busy = true;
      if (calm || !ring) { ov.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 140 }).onfinish = finish; return; }
      var now = fig.style.transform || "none";
      bg.animate([{ opacity: getComputedStyle(bg).opacity }, { opacity: 0 }], { duration: 230, easing: "ease-in", fill: "forwards" });
      cap.animate([{ opacity: getComputedStyle(cap).opacity }, { opacity: 0 }], { duration: 120, fill: "forwards" });
      fig.animate([{ transform: now }, { transform: fromTransform(ring, t) }], { duration: 300, easing: "cubic-bezier(.4,0,.2,1)", fill: "forwards" })
        .onfinish = function () { fig.getAnimations().forEach(function (a) { a.cancel(); }); bg.getAnimations().forEach(function (a) { a.cancel(); });
          cap.getAnimations().forEach(function (a) { a.cancel(); }); finish(); };
    };
    // tocar (perfil de outra pessoa)
    document.addEventListener("click", function (e) {
      var el = e.target.closest && e.target.closest("[data-avatar-view]");
      if (!el || el.hasAttribute("data-avatar-hold")) return;
      e.preventDefault(); show(el);
    });
    // manter carregado (no teu perfil, onde tocar serve para trocar a foto)
    var holdT = null, held = false;
    document.addEventListener("pointerdown", function (e) {
      var el = e.target.closest && e.target.closest("[data-avatar-hold]"); if (!el) return;
      held = false; clearTimeout(holdT);
      holdT = setTimeout(function () { held = true; if (navigator.vibrate) { try { navigator.vibrate(10); } catch (x) { /* ok */ } } show(el); }, 420);
    });
    ["pointerup", "pointercancel", "pointerleave"].forEach(function (ev) { document.addEventListener(ev, function () { clearTimeout(holdT); }); });
    document.addEventListener("click", function (e) {
      if (held && e.target.closest && e.target.closest("[data-avatar-hold], .pf-av-pick")) { e.preventDefault(); e.stopPropagation(); held = false; }
    }, true);
    document.addEventListener("contextmenu", function (e) { if (e.target.closest && e.target.closest("[data-avatar-hold]")) e.preventDefault(); });
  })();

  // ---------------------------------------------------------------- «… mais»: textos longos mostram só as primeiras linhas
  // fim: «… mais» no fim da última linha (como no Instagram) · abaixo: «mais» por baixo · bloco: «Ver mais / Ver menos» com esbatido
  var moreCheck = function (el) {
    if (el.classList.contains("is-open") || !el.offsetParent) return;
    var over = el.scrollHeight - el.clientHeight > 3;
    el.classList.toggle("has-more", over);
    var btn = el.__moreBtn;
    if (btn) btn.hidden = !over;
  };
  bindAll("[data-clamp]", function (el) {
    var style = el.getAttribute("data-clamp-style") || "fim";
    el.style.setProperty("--more-lines", el.getAttribute("data-clamp") || "3");
    el.classList.add("more", "more-" + style);
    var btn = document.createElement("button"); btn.type = "button"; btn.className = "more-btn"; btn.hidden = true;
    btn.setAttribute("aria-expanded", "false");
    if (style === "fim") btn.innerHTML = '<span aria-hidden="true">… </span><b></b>';
    else btn.innerHTML = "<b></b>";
    var label = btn.querySelector("b");
    label.textContent = style === "bloco" ? T("Ver mais") : T("mais");
    if (style === "fim") el.appendChild(btn); else el.parentNode.insertBefore(btn, el.nextSibling);
    el.__moreBtn = btn;
    btn.addEventListener("click", function (e) {
      e.preventDefault(); e.stopPropagation();
      var open = !el.classList.contains("is-open");
      el.classList.toggle("is-open", open); btn.setAttribute("aria-expanded", String(open));
      if (style === "bloco") { label.textContent = open ? T("Ver menos") : T("Ver mais"); btn.classList.toggle("is-open", open);
        if (!open) el.scrollIntoView({ block: "nearest", behavior: "smooth" }); }
      else btn.hidden = true;
    });
    moreCheck(el);
    requestAnimationFrame(function () { moreCheck(el); });
  });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { document.querySelectorAll("[data-clamp]").forEach(moreCheck); });
  var moreT = null;
  window.addEventListener("resize", function () { clearTimeout(moreT); moreT = setTimeout(function () { document.querySelectorAll("[data-clamp]").forEach(moreCheck); }, 150); });

  // ---------------------------------------------------------------- Publicação em ecrã inteiro (como no Instagram)
  // Tocar num quadrado do perfil ou num vídeo do Início abre a publicação por cima de tudo: a foto ou o vídeo ocupa o
  // ecrã, com gostos, comentários e partilha ao lado. Desliza para cima para a seguinte; a seta de voltar fecha.
  (function () {
    if (!window.fetch || !window.IntersectionObserver) return;
    var pv = null, scroller = null, items = [], muted = false, pushed = false, active = null, io = null;
    var build = function () {
      pv = document.createElement("div"); pv.className = "pvw"; pv.hidden = true;
      pv.setAttribute("role", "dialog"); pv.setAttribute("aria-modal", "true"); pv.setAttribute("aria-label", T("Publicação"));
      pv.innerHTML = '<button type="button" class="pvw-x" aria-label="' + T("Fechar") + '"><svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg></button><div class="pvw-scroll"></div>';
      document.body.appendChild(pv);
      scroller = pv.querySelector(".pvw-scroll");
      pv.querySelector(".pvw-x").addEventListener("click", function () { close(true); });
      io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) { if (en.isIntersecting && en.intersectionRatio >= 0.6) activate(en.target); });
      }, { root: scroller, threshold: [0.6] });
      // tocar no vídeo pausa; tocar duas vezes dá gosto (com o coração grande)
      var tapT = null, lastTap = 0;
      scroller.addEventListener("click", function (e) {
        var slide = e.target.closest(".rv-slide"); if (!slide) return;
        var rv = slide.closest(".rv"), now = Date.now();
        if (now - lastTap < 280) {
          clearTimeout(tapT); lastTap = 0;
          var like = rv.querySelector("form[data-like]"), btn = like && like.querySelector(".post-like");
          if (btn && !btn.classList.contains("is-on")) { if (like.requestSubmit) like.requestSubmit(); else btn.click(); }
          var h = rv.querySelector(".rv-heart"); h.classList.remove("is-pop"); void h.offsetWidth; h.classList.add("is-pop");
          return;
        }
        lastTap = now;
        tapT = setTimeout(function () {
          var v = slide.querySelector("video"); if (!v) return;
          if (v.paused) playV(v); else v.pause();
        }, 280);
      });
      scroller.addEventListener("click", function (e) {
        var snd = e.target.closest("[data-rv-sound]");
        if (snd) { muted = !muted; applyMute(); var v = active && currentVideo(active); if (v && v.paused) playV(v); return; }

      });
      document.addEventListener("keydown", function (e) {
        if (!pv || pv.hidden) return;
        var cs = document.getElementById("c-sheet");
        if (e.key === "Escape" && (!cs || cs.hidden)) close(true);
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          var i = items.indexOf(active) + (e.key === "ArrowDown" ? 1 : -1);
          if (items[i]) items[i].scrollIntoView({ behavior: "smooth" });
        }
      });
      window.addEventListener("popstate", function () { if (pv && !pv.hidden) { pushed = false; close(false); } });
    };
    var applyMute = function () {
      scroller.querySelectorAll("video").forEach(function (v) { v.muted = muted; });
      scroller.querySelectorAll("[data-rv-sound]").forEach(function (b) {
        b.setAttribute("aria-pressed", String(!muted)); b.setAttribute("aria-label", T(muted ? "Ligar o som" : "Desligar o som"));
      });
    };
    var playV = function (v) {
      v.muted = muted;
      var p = v.play();
      if (p && p.catch) p.catch(function (err) {
        if (err && err.name === "NotAllowedError" && !v.muted) { muted = true; applyMute(); v.play().catch(function () {}); }
      });
    };
    var currentVideo = function (item) {
      var tr = item.querySelector("[data-rv-track]"); if (!tr) return null;
      var i = Math.round(tr.scrollLeft / Math.max(1, tr.clientWidth));
      return tr.children[i] ? tr.children[i].querySelector("video") : null;
    };
    var pauseAll = function (except) { scroller.querySelectorAll("video").forEach(function (v) { if (v !== except) v.pause(); }); };
    var setup = function (item) {
      var rv = item.querySelector(".rv"); if (!rv || rv.__ok) return; rv.__ok = true;
      rebind(item);
      var tr = rv.querySelector("[data-rv-track]"), dots = rv.querySelectorAll(".rv-dots i"), prog = rv.querySelector(".rv-prog i");
      tr.addEventListener("scroll", function () {
        var i = Math.round(tr.scrollLeft / Math.max(1, tr.clientWidth));
        dots.forEach(function (d, k) { d.classList.toggle("on", k === i); });
        if (active === item) { var v = currentVideo(item); pauseAll(v); if (v) playV(v); }
      }, { passive: true });
      rv.querySelectorAll("video").forEach(function (v) {
        var slide = v.closest(".rv-slide");
        v.addEventListener("play", function () { slide.classList.remove("is-paused"); });
        v.addEventListener("pause", function () { slide.classList.add("is-paused"); });
        v.addEventListener("waiting", function () { slide.classList.add("is-wait"); });
        v.addEventListener("playing", function () { slide.classList.remove("is-wait"); });
        if (prog) v.addEventListener("timeupdate", function () {
          if (currentVideo(item) === v && v.duration) prog.style.width = (v.currentTime / v.duration * 100) + "%";
        });
      });
      applyMute();
    };
    var load = function (item) {
      if (!item || item.__loading) return;
      item.__loading = true;
      fetch("/projetos/" + item.getAttribute("data-id") + "/ecra", { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
        .then(function (html) {
          item.innerHTML = html; setup(item);
          item.querySelectorAll("[data-clamp]").forEach(moreCheck);
          if (active === item) activate(item, true);
        })
        .catch(function () { item.innerHTML = '<div class="pvw-gone">' + T("Esta publicação já não está disponível.") + "</div>"; });
    };
    var activate = function (item, again) {
      if (active === item && !again) return;
      active = item;
      var i = items.indexOf(item);
      [i - 1, i, i + 1, i + 2].forEach(function (k) { load(items[k]); });
      var rv = item.querySelector(".rv");
      if (rv) {
        var v = currentVideo(item); pauseAll(v); if (v) { v.currentTime = 0; playV(v); }
        try { history.replaceState({ pv: 1 }, "", rv.getAttribute("data-url")); } catch (e) { /* ok */ }
      } else pauseAll(null);
    };
    var close = function (goBack) {
      if (!pv || pv.hidden) return;
      pauseAll(null);
      pv.classList.remove("is-open"); document.documentElement.classList.remove("pvw-lock");
      setTimeout(function () { pv.hidden = true; scroller.innerHTML = ""; items = []; active = null; }, 200);
      if (goBack && pushed) { pushed = false; history.back(); }
      else if (pv.__home) { try { history.replaceState(null, "", pv.__home); } catch (e) { /* ok */ } }
    };
    var open = function (ids, startId) {
      if (!pv) build();
      document.querySelectorAll("video").forEach(function (v) { if (!scroller.contains(v)) v.pause(); });
      io.disconnect(); scroller.innerHTML = ""; active = null;
      items = ids.map(function (id) {
        var it = document.createElement("div"); it.className = "pvw-item"; it.setAttribute("data-id", id);
        it.innerHTML = '<div class="pvw-load"><span></span><span></span><span></span></div>';
        scroller.appendChild(it); io.observe(it); return it;
      });
      pv.__home = location.pathname + location.search + location.hash;
      pv.hidden = false; document.documentElement.classList.add("pvw-lock");
      requestAnimationFrame(function () { pv.classList.add("is-open"); });
      var start = items[Math.max(0, ids.indexOf(String(startId)))];
      scroller.scrollTop = start.offsetTop;
      try { history.pushState({ pv: 1 }, "", "/projetos/" + startId); pushed = true; } catch (e) { pushed = false; }
      muted = false;
      activate(start);
      pv.querySelector(".pvw-x").focus({ preventScroll: true });
    };
    window.EJ_reel = {
      open: open,
      fromFeed: function (post) {
        var ids = Array.prototype.slice.call(document.querySelectorAll("article.post[id^=p]")).map(function (a) { return a.id.slice(1); });
        open(ids, post.id.slice(1));
      }
    };
    // quadrados do perfil (e de quem visitas): abrir em ecrã inteiro e deslizar pelas outras publicações
    document.addEventListener("click", function (e) {
      var a = e.target.closest && e.target.closest("a[data-pv]");
      if (!a || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
      e.preventDefault();
      var grid = a.parentNode;
      var ids = Array.prototype.slice.call(grid.querySelectorAll("a[data-pv]")).map(function (x) { return x.getAttribute("data-pv"); });
      open(ids, a.getAttribute("data-pv"));
    });
    document.addEventListener("click", function (e) {
      var b = e.target.closest && e.target.closest("[data-reel-open]");
      if (!b) return;
      e.preventDefault(); e.stopPropagation();
      var post = b.closest("article.post"); if (post) window.EJ_reel.fromFeed(post);
    });
  })();

  // Estás ativa/o: quem te escreveu vê ✓✓; e o número no botão Conversas atualiza-se sozinho
  if ((document.body.hasAttribute("data-me") || document.querySelector(".dock-chat")) && window.fetch) {
    // Em qualquer página, de 2 em 2 segundos: número por ler, aviso de mensagem nova e, na lista, «a escrever…»
    var onList = function () { return document.querySelector(".cl [data-conv]") || document.querySelector(".cl-tabs"); };
    var lastSeenMsg = null, listBusy = false;
    var typingText = function (t) {
      var p = t.p || [], rec = p.filter(function (x) { return x.k === "audio"; });
      if (!p.length) return "";
      var audio = rec.length > 0; if (audio) p = rec;   // quem está a gravar aparece primeiro
      if (!t.g) return T(audio ? "a gravar áudio…" : "a escrever…");
      if (p.length > 1) return p.length + T(audio ? " pessoas estão a gravar áudio…" : " pessoas estão a escrever…");
      return p[0].n + T(audio ? " está a gravar áudio…" : " está a escrever…");
    };
    var showListTyping = function (typing) {
      document.querySelectorAll(".cl [data-conv]").forEach(function (row) {
        var last = row.querySelector(".cl-last"); if (!last) return;
        var t = typing[row.getAttribute("data-conv")];
        if (t) {
          if (!last.hasAttribute("data-orig")) last.setAttribute("data-orig", last.innerHTML);
          last.textContent = typingText(t); last.classList.add("is-typing");
          last.classList.toggle("is-recording", (t.p || []).some(function (x) { return x.k === "audio"; }));
        } else if (last.hasAttribute("data-orig")) {
          last.innerHTML = last.getAttribute("data-orig"); last.removeAttribute("data-orig"); last.classList.remove("is-typing", "is-recording");
        }
      });
    };
    var refreshList = function () {
      if (listBusy) return; listBusy = true;
      fetch(location.href, { credentials: "same-origin" }).then(function (r) { return r.ok ? r.text() : ""; }).then(function (html) {
        if (!html) return;
        var doc = new DOMParser().parseFromString(html, "text/html");
        var fresh = doc.querySelector("main"), cur = document.querySelector("main");
        var a = doc.querySelector(".cl"), b = document.querySelector(".cl");
        var searching = document.querySelector(".cl-wrap.is-searching");
        if (a && b) b.replaceWith(a);
        else if (fresh && cur && (a || b) && !searching) cur.innerHTML = fresh.innerHTML;
        if (window.EJ_csApply) window.EJ_csApply();
        var tabs = doc.querySelector(".cl-tabs"), tabs2 = document.querySelector(".cl-tabs");
        if (tabs && tabs2) tabs2.innerHTML = tabs.innerHTML;
      }).catch(function () {}).then(function () { listBusy = false; });
    };
    // Quem está ativo: a app pergunta pelas fotos que estão na página e acende a bolinha verde
    var pageUids = function () {
      var seen = {}, out = [];
      document.querySelectorAll("[data-uid]").forEach(function (el) {
        var id = el.getAttribute("data-uid"); if (id && !seen[id] && out.length < 150) { seen[id] = 1; out.push(id); }
      });
      return out;
    };
    var showActive = function (d) {
      if (!d.on) return;
      var on = {}; d.on.forEach(function (id) { on[String(id)] = 1; });
      document.querySelectorAll("[data-uid]").forEach(function (el) { el.classList.toggle("is-on", !!on[el.getAttribute("data-uid")]); });
      document.querySelectorAll("[data-active-label]").forEach(function (el) {
        var now = !!on[el.getAttribute("data-active-label")], txt = el.querySelector("span");
        if (now) { el.classList.add("is-now"); if (txt) txt.textContent = T("Ativo agora"); }
        else if (el.classList.contains("is-now")) { el.classList.remove("is-now"); if (txt) txt.textContent = T("Ativo há pouco"); }
      });
      var row = document.querySelector("[data-on-row]");
      if (row) {
        var left = 0;
        row.querySelectorAll("[data-on-item]").forEach(function (li) { var v = !!on[li.getAttribute("data-on-item")]; li.hidden = !v; if (v) left++; });
        row.hidden = !left;
      }
    };
    // Aviso de mensagem nova, em qualquer página (menos na própria conversa, onde ela já aparece)
    var newsBox = null;
    var openRoom = function () { var m = document.getElementById("chat") && location.pathname.match(/\/conversas\/(\d+)/); return m ? m[1] : ""; };
    var dropCard = function (card) { clearTimeout(card._t); card.classList.add("is-out"); setTimeout(function () { card.remove(); }, 220); };
    var showNews = function (n) {
      if (String(n.conv) === openRoom()) return;
      if (!newsBox) { newsBox = document.createElement("div"); newsBox.className = "mnews"; newsBox.setAttribute("role", "status"); document.body.appendChild(newsBox); }
      var card = newsBox.querySelector('[data-mn="' + n.conv + '"]:not(.is-out)');
      if (!card) {
        while (newsBox.children.length > 2) newsBox.firstChild.remove();
        card = document.createElement("div"); card.className = "mw-card"; card.setAttribute("data-mn", n.conv);
        card.innerHTML = '<a class="mw-in"><span class="mw-av" aria-hidden="true"></span><span class="mw-t"><b translate="no"></b><span></span></span><i class="mw-n" hidden></i></a>' +
          '<button type="button" class="mw-x"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>';
        card.querySelector(".mw-x").setAttribute("aria-label", T("Fechar"));
        card.querySelector(".mw-x").addEventListener("click", function () { dropCard(card); });
        card._n = 0; newsBox.appendChild(card);
      }
      card._n++;
      card.querySelector("a").href = n.url;
      card.querySelector(".mw-av").innerHTML = n.av;
      card.querySelector("b").textContent = n.name;
      card.querySelector(".mw-t span").textContent = (n.request ? T("Pedido de mensagem") + " · " : "") + n.text;
      var c = card.querySelector(".mw-n"); c.hidden = card._n < 2; c.textContent = card._n;
      clearTimeout(card._t); card._t = setTimeout(function () { dropCard(card); }, 7000);
      try { if (navigator.vibrate) navigator.vibrate(30); } catch (e) { /* sem vibração */ }
    };
    // a última mensagem conhecida passa de página em página, para nenhuma se perder ao navegar
    var mark = null;
    try { mark = JSON.parse(sessionStorage.getItem("ej-last-msg") || "null"); } catch (e) { mark = null; }
    // Sino: mensagens e atividade nova; desaparece ao tocar, porque abrir as notificações é vê-las
    var bellOther = null, bellBusy = false, bellShown = -1;
    var setBell = function (n) {
      document.querySelectorAll("[data-bell]").forEach(function (b) {
        var up = n > 0 && bellShown >= 0 && n > bellShown;
        b.hidden = !n; b.textContent = n > 99 ? "99+" : String(n);
        if (up) { b.classList.remove("is-pop"); void b.offsetWidth; b.classList.add("is-pop"); }
        var a = b.closest("a"); if (a) a.setAttribute("aria-label", T("Notificações") + (n ? " (" + n + ")" : ""));
      });
      bellShown = n;
    };
    var refreshBellPage = function () {   // com as notificações abertas, as novas entram sozinhas e já contam como vistas
      if (bellBusy) return; bellBusy = true;
      fetch(location.pathname, { credentials: "same-origin" }).then(function (r) { return r.ok ? r.text() : ""; }).then(function (html) {
        var a = html && new DOMParser().parseFromString(html, "text/html").querySelector(".st-wrap"), b = document.querySelector(".page-notif .st-wrap");
        if (a && b) b.replaceWith(a);
        bellOther = 0; setBell(0);
      }).catch(function () {}).then(function () { bellBusy = false; });
    };
    document.addEventListener("click", function (e) {
      var a = e.target.closest && e.target.closest("a"); if (a && a.querySelector("[data-bell]")) setBell(0);
    });
    var pageTitle = document.title, pings = 0, pinging = false, askPhotos = true;
    var pingChat = function () {
      if (pinging) return Promise.resolve();
      pinging = true;
      var hidden = document.visibilityState !== "visible";
      var list = onList(), qs = [], uids = !hidden && (askPhotos || pings % 4 === 0) ? pageUids() : [];
      if (pings % 4 === 0) qs.push("sino=1");
      pings++; askPhotos = false;
      if (list) qs.push("escrever=1");
      if (hidden) qs.push("fundo=1");   // separador escondido: não conta como «Ativo agora»
      else if (mark) qs.push("desde=" + mark.last);
      if (uids.length) qs.push("u=" + uids.join(","));
      // com rede fraca, um pedido preso não pode parar os seguintes
      var ac = window.AbortController ? new AbortController() : null, cut = setTimeout(function () { if (ac) ac.abort(); }, 10000);
      return fetch("/conversas/estado" + (qs.length ? "?" + qs.join("&") : ""), { credentials: "same-origin", headers: { "X-Requested-With": "fetch" }, signal: ac ? ac.signal : undefined })
        .then(function (r) { return r.ok && !r.redirected ? r.json() : null; }).then(function (d) {
          if (!d) return;
          showActive(d);
          document.querySelectorAll("[data-chat-badge]").forEach(function (b) {
            b.hidden = !d.unread; b.textContent = d.unread > 99 ? "99+" : String(d.unread);
          });
          if (d.bell_other !== undefined) bellOther = d.bell_other;
          if (bellOther !== null && !bellBusy) {
            var bell = d.bell_msgs + bellOther;
            if (bell && !hidden && document.body.classList.contains("page-notif")) refreshBellPage(); else setBell(bell);
          }
          document.title = (d.unread ? "(" + d.unread + ") " : "") + pageTitle;
          if (!hidden) {
            if (mark && mark.me === d.me) (d.news || []).forEach(showNews);
            if (!mark || mark.me !== d.me || mark.last !== d.last) {
              mark = { me: d.me, last: d.last };
              try { sessionStorage.setItem("ej-last-msg", JSON.stringify(mark)); } catch (e) { /* sem memória */ }
            }
          }
          if (!list) return;
          if (lastSeenMsg !== null && d.last !== lastSeenMsg) refreshList();
          lastSeenMsg = d.last;
          showListTyping(d.typing || {});
        }).catch(function () {}).then(function () { clearTimeout(cut); pinging = false; });
    };
    var pingT = null;
    var loopPing = function () {
      clearTimeout(pingT);
      pingChat().then(function () { clearTimeout(pingT); pingT = setTimeout(loopPing, document.visibilityState === "visible" ? 2000 : 15000); });
    };
    loopPing();
    document.addEventListener("visibilitychange", function () { if (document.visibilityState === "visible") { askPhotos = true; loopPing(); } });
    window.addEventListener("pageshow", function (e) { if (e.persisted) {   // voltar atrás mostra a página guardada: acerta-a logo
      try { mark = JSON.parse(sessionStorage.getItem("ej-last-msg") || "null") || mark; } catch (x) { /* ok */ }
      pinging = false; askPhotos = true; loopPing(); } });
    window.addEventListener("online", loopPing);
    // fotos que chegam depois (pesquisa ao vivo, «ver mais», ecrã inteiro): pergunta logo por elas
    if (window.MutationObserver) {
      var asked = {}, moT = null, lastAsk = 0;
      pageUids().forEach(function (id) { asked[id] = 1; });
      new MutationObserver(function () {
        clearTimeout(moT);
        moT = setTimeout(function () {
          var fresh = pageUids().filter(function (id) { return !asked[id]; });
          if (!fresh.length || Date.now() - lastAsk < 1500) return;
          fresh.forEach(function (id) { asked[id] = 1; }); lastAsk = Date.now(); askPhotos = true; pingChat();
        }, 350);
      }).observe(document.body, { childList: true, subtree: true });
    }
  }
  // ------------------------------------------------ Lupa das Conversas: filtra as tuas conversas e procura pessoas pelo nome
  (function () {
    var box = document.querySelector("[data-cs]"), openBtn = document.querySelector("[data-cs-open]");
    if (!box || !openBtn) return;
    var wrap = box.closest(".cl-wrap"), input = box.querySelector("[data-cs-input]");
    var results = document.querySelector("[data-cs-results]"), people = document.querySelector("[data-cs-people]");
    var none = document.querySelector("[data-cs-convs-none]"), head = document.querySelector("[data-cs-convs-h]");
    var fold = function (s) { return (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim(); };
    var hit = function (name, q) {
      var f = fold(name);
      return f.indexOf(q) === 0 || (q.length >= 2 && (f.indexOf(" " + q) !== -1 || f.indexOf("-" + q) !== -1));
    };
    var seq = 0, timer = null, lastQ = "";
    var apply = function () {
      var q = fold(input.value);
      var on = !box.hidden && !!q;
      wrap.classList.toggle("is-searching", on);
      results.hidden = !on;
      var shown = 0;
      document.querySelectorAll(".cl > li[data-cs-name]").forEach(function (li) {
        var v = !on || hit(li.getAttribute("data-cs-name"), q);
        li.hidden = !v; if (v) shown++;
      });
      if (head) head.hidden = !on || !shown;
      if (none) none.hidden = !on || !!shown;
      return q;
    };
    window.EJ_csApply = apply;
    var findPeople = function (q) {
      if (q === lastQ) return;
      lastQ = q;
      var mine = ++seq;
      if (!q) { people.innerHTML = ""; return; }
      people.setAttribute("aria-busy", "true");
      fetch("/conversas/procurar?q=" + encodeURIComponent(q), { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
        .then(function (r) { if (!r.ok) throw new Error(); return r.text(); })
        .then(function (html) {
          if (mine !== seq) return;
          var doc = new DOMParser().parseFromString(html, "text/html");
          people.replaceChildren.apply(people, Array.prototype.slice.call(doc.body.childNodes));
        })
        .catch(function () {
          if (mine !== seq) return;
          lastQ = "";
          var p = document.createElement("p"); p.className = "cs-none"; p.textContent = T("Não foi possível procurar. Tenta outra vez.");
          people.replaceChildren(p);
        })
        .then(function () { if (mine === seq) people.removeAttribute("aria-busy"); });
    };
    var open = function () {
      box.hidden = false; openBtn.setAttribute("aria-expanded", "true"); openBtn.classList.add("is-on");
      input.focus();
      apply();
    };
    var close = function () {
      input.value = ""; seq++; lastQ = ""; people.innerHTML = "";
      box.hidden = true; openBtn.setAttribute("aria-expanded", "false"); openBtn.classList.remove("is-on");
      apply(); openBtn.focus();
    };
    openBtn.addEventListener("click", function () { if (box.hidden) open(); else close(); });
    box.querySelector("[data-cs-close]").addEventListener("click", close);
    input.addEventListener("input", function () {
      var q = apply();
      clearTimeout(timer);
      timer = setTimeout(function () { findPeople(q); }, q.length > 1 ? 180 : 60);
    });
    input.addEventListener("keydown", function (e) { if (e.key === "Escape") { e.preventDefault(); close(); } });
    box.querySelector("form").addEventListener("submit", function (e) {
      e.preventDefault();
      clearTimeout(timer); findPeople(apply());
      var first = document.querySelector(".cl > li[data-cs-name]:not([hidden]) a, [data-cs-people] a");
      if (first) first.focus();
    });
  })();
  // ------------------------------------------------ Assistente virtual: chat por texto e voz (página e botão flutuante)
  (function () {
    var roots = document.querySelectorAll("[data-as]");
    if (!roots.length) return;
    var KEY = "ej_assistente", VKEY = "ej_as_voz";
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var store = {
      get: function () { try { return JSON.parse(sessionStorage.getItem(KEY) || "[]") || []; } catch (e) { return []; } },
      set: function (h) { try { sessionStorage.setItem(KEY, JSON.stringify(h.slice(-30))); } catch (e) { /* ok */ } }
    };
    // voz ligada por defeito: só fica desligada se a pessoa a desligar
    var voicePref = function () { try { return localStorage.getItem(VKEY) !== "0"; } catch (e) { return true; } };
    var setVoicePref = function (on) { try { localStorage.setItem(VKEY, on ? "1" : "0"); } catch (e) { /* ok */ } };
    var el = function (tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };

    // ---------- voz que fala ----------
    // 1) áudio feito no servidor (voz neural, igual em todos os telemóveis);
    // 2) se falhar, a voz do próprio aparelho.
    var synth = window.speechSynthesis || null, voice = null, speakingMsg = null, player = null, unlocked = false;
    var pickVoice = function () {
      if (!synth) return null;
      var vs = synth.getVoices() || [], best = null, bestScore = -1;
      vs.forEach(function (v) {
        var l = (v.lang || "").toLowerCase().replace("_", "-"), n = (v.name || "").toLowerCase(), sc = 0;
        if (l.indexOf("pt") !== 0) return;
        if (l === "pt-pt" || l === "pt-ao") sc += 30; else if (l === "pt-br") sc += 18; else sc += 10;
        if (/natural|neural|premium|enhanced|melhorad|online/.test(n)) sc += 25;
        if (/google/.test(n)) sc += 15;
        if (/duarte|joana|catarina|raquel|francisca|antonio|ant[oó]nio|luciana|thiago|helena/.test(n)) sc += 6;
        if (v.localService === false) sc += 3;
        if (sc > bestScore) { bestScore = sc; best = v; }
      });
      return best;
    };
    if (synth) { voice = pickVoice(); if (synth.addEventListener) synth.addEventListener("voiceschanged", function () { voice = pickVoice(); }); }
    // meio segundo de silêncio, para "acordar" o som do telemóvel no momento do toque
    var silence = function () {
      var n = 4000, buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
      var w = function (o, str) { for (var i = 0; i < str.length; i++) v.setUint8(o + i, str.charCodeAt(i)); };
      w(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); w(8, "WAVE"); w(12, "fmt "); v.setUint32(16, 16, true);
      v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, 8000, true); v.setUint32(28, 16000, true);
      v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data"); v.setUint32(40, n * 2, true);
      return URL.createObjectURL(new Blob([buf], { type: "audio/wav" }));
    };
    var getPlayer = function () {
      if (!player && window.Audio) { player = new Audio(); player.preload = "auto"; player.setAttribute("playsinline", ""); }
      return player;
    };
    var setSpeaking = function (msg) {
      if (speakingMsg && speakingMsg !== msg) speakingMsg.classList.remove("is-speaking");
      speakingMsg = msg || null;
      if (speakingMsg) speakingMsg.classList.add("is-speaking");
      document.querySelectorAll("[data-as-status]").forEach(function (s) { s.textContent = msg ? T("A falar…") : T("Online · responde por texto e voz"); });
      document.querySelectorAll(".as-say").forEach(function (b) { var on = b.closest(".as-msg") === speakingMsg; b.setAttribute("aria-pressed", on ? "true" : "false"); b.setAttribute("aria-label", on ? T("Parar a leitura") : T("Ouvir esta resposta")); });
    };
    var stopSpeaking = function () {
      if (synth) synth.cancel();
      if (player) { player.onended = player.onerror = null; try { player.pause(); } catch (e) { /* ok */ } }
      setSpeaking(null);
    };
    var speakDevice = function (text, msg) {
      if (!synth || !text) { setSpeaking(null); return; }
      synth.cancel();
      // frases curtas: alguns telemóveis cortam textos longos a meio
      var parts = text.match(/[^.!?]+[.!?]*/g) || [text];
      setSpeaking(msg);
      parts.forEach(function (p, i) {
        var u = new SpeechSynthesisUtterance(p.trim());
        u.lang = voice ? voice.lang : "pt-PT"; if (voice) u.voice = voice;
        u.rate = 1; u.pitch = 1;
        if (i === parts.length - 1) u.onend = function () { if (speakingMsg === msg) setSpeaking(null); };
        synth.speak(u);
      });
    };
    var speak = function (d, msg) {
      if (!d || !d.speech) return;
      stopSpeaking();
      var pl = getPlayer(), fellBack = false;
      var fallback = function () { if (fellBack) return; fellBack = true; if (pl) { pl.onended = pl.onerror = null; } speakDevice(d.speech, msg); };
      if (pl && d.audio && /^\/[^/]/.test(d.audio)) {
        setSpeaking(msg);
        pl.onended = function () { if (speakingMsg === msg) setSpeaking(null); };
        pl.onerror = fallback;
        pl.src = d.audio;
        var pr = pl.play();
        if (pr && pr.catch) pr.catch(function (e) { if (e && e.name === "NotAllowedError" && !unlocked) { setSpeaking(null); toast(T("Toca no altifalante da mensagem para ouvir a resposta.")); } else fallback(); });
      } else fallback();
    };
    var unlockSpeech = function () { // telemóveis: o som tem de começar num toque da pessoa
      if (unlocked) return;
      unlocked = true;
      var pl = getPlayer();
      if (pl) { try { pl.src = silence(); var pr = pl.play(); if (pr && pr.catch) pr.catch(function (e) { if (e && e.name === "NotAllowedError") unlocked = false; }); } catch (e) { unlocked = false; } }
      if (synth) { try { var u = new SpeechSynthesisUtterance(" "); u.volume = 0; synth.speak(u); } catch (e) { /* ok */ } }
    };
    var canSpeak = !!(window.Audio || synth);

    // ---------- voz que ouve (ditado) ----------
    var Rec = window.SpeechRecognition || window.webkitSpeechRecognition || null;

    roots.forEach(function (root) {
      var log = root.querySelector("[data-as-log]"), form = root.querySelector("[data-as-form]");
      var input = root.querySelector("[data-as-input]"), send = root.querySelector("[data-as-send]");
      var mic = root.querySelector("[data-as-mic]"), listen = root.querySelector("[data-as-listen]");
      var listenTxt = root.querySelector("[data-as-listen-txt]");
      var hero = root.querySelector("[data-as-hero]"), head = root.querySelector("[data-as-head]");
      var scroller = root.querySelector("[data-as-scroll]");
      var avatar = root.getAttribute("data-av") || "";
      var isPage = root.classList.contains("as-page");
      var busy = false, history = store.get(), rec = null, heard = "", lastWasVoice = false;

      var toBottom = function () {
        requestAnimationFrame(function () {
          if (isPage) window.scrollTo({ top: document.documentElement.scrollHeight, behavior: reduce ? "auto" : "smooth" });
          else if (scroller) scroller.scrollTo({ top: scroller.scrollHeight, behavior: reduce ? "auto" : "smooth" });
        });
      };
      var started = function (on) { if (hero) hero.hidden = on; if (head) head.hidden = !on; };
      var badgeTpl = root.querySelector("template[data-as-badge]");
      var botAvatar = function () {
        var a = el("span", "as-av"); a.setAttribute("aria-hidden", "true");
        var i = el("img"); i.src = avatar; i.alt = ""; i.width = 30; i.height = 30; a.appendChild(i); return a;
      };
      var botName = function (d, li) {
        var h = el("p", "as-who"), n = el("b", null, T("Assistente virtual"));
        h.appendChild(n);
        if (badgeTpl && badgeTpl.content) h.appendChild(badgeTpl.content.cloneNode(true));
        if (d && d.speech && canSpeak) {
          var say = el("button", "as-say"); say.type = "button"; say.setAttribute("aria-pressed", "false"); say.setAttribute("aria-label", T("Ouvir esta resposta"));
          say.title = T("Ouvir");
          say.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 10v4h4l5 4V6L8 10z"/><path class="w1" d="M16.5 8.5a5 5 0 0 1 0 7"/><path class="w2" d="M19 6a8.5 8.5 0 0 1 0 12"/></svg>';
          say.addEventListener("click", function () { unlockSpeech(); if (speakingMsg === li) stopSpeaking(); else speak(d, li); });
          h.appendChild(say);
        }
        return h;
      };
      var addMe = function (text, viaVoice) {
        var li = el("li", "as-msg is-me"), b = el("div", "as-bub");
        if (viaVoice) {
          var tag = el("span", "as-voice-tag");
          tag.innerHTML = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"/></svg>';
          tag.appendChild(document.createTextNode(T("Mensagem de voz"))); b.appendChild(tag);
        }
        b.appendChild(el("span", null, text)); li.appendChild(b); log.appendChild(li);
      };
      var addBot = function (d, autoplay) {
        var li = el("li", "as-msg is-bot"); li.appendChild(botAvatar());
        var body = el("div", "as-body"), bub = el("div", "as-bub"), ul = null;
        body.appendChild(botName(d, li));
        (d.text || []).forEach(function (line) {
          if (line.indexOf("• ") === 0) {
            if (!ul) { ul = el("ul"); bub.appendChild(ul); }
            ul.appendChild(el("li", null, line.slice(2)));
          } else { ul = null; bub.appendChild(el("p", null, line)); }
        });
        body.appendChild(bub);
        var cards = Array.isArray(d.profiles) ? d.profiles : (d.profile ? [d.profile] : []);
        cards.slice(0, 3).forEach(function (pf) { // perfis de quem teve a ideia e de quem desenvolveu a app
          if (!pf || typeof pf.href !== "string" || !/^\/[^/]/.test(pf.href)) return;
          var card = el("a", "as-prof"); card.href = pf.href;
          var pav = el("span", "as-prof-av");
          if (pf.avatar && /^\/[^/]/.test(pf.avatar)) { var pim = el("img"); pim.src = pf.avatar; pim.alt = ""; pim.width = 52; pim.height = 52; pav.appendChild(pim); }
          else pav.textContent = pf.initials || "";
          card.appendChild(pav);
          var pt = el("span", "as-prof-t"), pn = el("b"); pn.appendChild(el("span", "as-prof-n", pf.name || ""));
          if (pf.verified && badgeTpl && badgeTpl.content) pn.appendChild(badgeTpl.content.cloneNode(true));
          pt.appendChild(pn); pt.appendChild(el("small", "as-prof-role", pf.role || ""));
          if (pf.sub) pt.appendChild(el("small", null, pf.sub));
          card.appendChild(pt);
          var go = el("span", "as-prof-go"); go.setAttribute("aria-hidden", "true");
          go.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M9 5l7 7-7 7"/></svg>';
          card.appendChild(go); card.setAttribute("aria-label", T("Ver perfil") + ": " + (pf.name || ""));
          body.appendChild(card);
        });
        li.appendChild(body); log.appendChild(li);
        if (autoplay && d.speech) setTimeout(function () { speak(d, li); }, 40);
      };
      var typing = function () {
        var li = el("li", "as-msg is-bot is-typing"); li.appendChild(botAvatar());
        var body = el("div", "as-body"); body.appendChild(botName(null, li));
        var b = el("div", "as-bub"); b.setAttribute("aria-label", T("O assistente está a escrever"));
        for (var i = 0; i < 3; i++) b.appendChild(el("i"));
        body.appendChild(b); li.appendChild(body); log.appendChild(li); return li;
      };
      var sync = function () {
        var has = !!input.value.trim();
        send.disabled = busy || !has;
        send.hidden = !!(mic && !mic.hidden && !has);
        input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 132) + "px";
      };
      var render = function () {
        log.textContent = ""; history = store.get();
        started(history.length > 0);
        history.forEach(function (h) { if (h.role === "user") addMe(h.text, h.voice); else if (h.data) addBot(h.data, false); });
      };
      var ask = function (q, viaVoice) {
        q = (q || "").trim().slice(0, 500);
        if (!q || busy) return;
        busy = true; lastWasVoice = !!viaVoice; started(true);
        if (voicePref()) unlockSpeech();
        stopSpeaking();
        addMe(q, viaVoice); input.value = ""; sync();
        var wait = typing(); toBottom();
        var fd = new FormData(); fd.append("csrf_token", (form.querySelector("input[name=csrf_token]") || {}).value || csrfValue());
        fd.append("q", q); if (viaVoice) fd.append("voice", "1");
        fd.append("history", JSON.stringify(history.slice(-6).map(function (h) { return { role: h.role, text: h.role === "assistant" ? (h.data.text || []).join("\n") : h.text }; })));
        history.push({ role: "user", text: q, voice: !!viaVoice }); store.set(history);
        fetch(root.getAttribute("data-ask"), { method: "POST", body: fd, credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
          .then(function (r) { return r.json().catch(function () { return { error: T("Não foi possível responder agora. Tenta de novo.") }; }); })
          .then(function (d) {
            wait.remove();
            if (d.error) d = { text: [d.error], links: [], related: [] };
            addBot(d, voicePref()); history.push({ role: "assistant", data: d }); store.set(history);
          })
          .catch(function () { wait.remove(); addBot({ text: [T("Sem ligação à Internet. Tenta de novo.")], links: [], related: [] }, false); })
          .then(function () { busy = false; sync(); toBottom(); if (window.matchMedia("(pointer: fine)").matches) input.focus(); });
      };
      root._asRender = render;

      // ditado por voz
      var stopListening = function () { if (rec) { try { rec.stop(); } catch (e) { /* ok */ } } };
      if (mic && Rec) {
        mic.hidden = false;
        mic.addEventListener("click", function () {
          if (rec) { stopListening(); return; }
          if (voicePref()) unlockSpeech();
          stopSpeaking();
          heard = "";
          rec = new Rec(); rec.lang = "pt-PT"; rec.interimResults = true; rec.continuous = false; rec.maxAlternatives = 1;
          rec.onresult = function (e) {
            var fin = "", tmp = "";
            for (var i = 0; i < e.results.length; i++) { if (e.results[i].isFinal) fin += e.results[i][0].transcript; else tmp += e.results[i][0].transcript; }
            heard = (fin || tmp).trim();
            listenTxt.textContent = heard || T("A ouvir… fala à vontade");
          };
          rec.onerror = function (e) {
            if (e.error === "not-allowed" || e.error === "service-not-allowed") toast(T("Permite o acesso ao microfone para falares com o assistente."), true);
            else if (e.error === "no-speech") toast(T("Não te ouvi. Toca no microfone e fala outra vez."));
            else if (e.error !== "aborted") toast(T("Não foi possível usar o microfone agora."), true);
          };
          rec.onend = function () {
            rec = null; mic.classList.remove("is-on"); listen.hidden = true; form.classList.remove("is-listening");
            if (heard) ask(heard, true);
          };
          try { rec.start(); } catch (e) { rec = null; return; }
          mic.classList.add("is-on"); listen.hidden = false; form.classList.add("is-listening");
          listenTxt.textContent = T("A ouvir… fala à vontade");
        });
        var stopBtn = root.querySelector("[data-as-mic-stop]");
        if (stopBtn) stopBtn.addEventListener("click", stopListening);
      }

      root.addEventListener("click", function (e) {
        var b = e.target.closest && e.target.closest("[data-as-ask]");
        if (b) { e.preventDefault(); ask(b.getAttribute("data-as-ask"), false); }
        if (e.target.closest && e.target.closest("[data-as-reset]")) {
          stopSpeaking(); history = []; store.set(history); log.textContent = ""; started(false);
          if (isPage) window.scrollTo(0, 0); else if (scroller) scroller.scrollTop = 0;
        }
        var vt = e.target.closest && e.target.closest("[data-as-voice-toggle]");
        if (vt) {
          var on = !voicePref(); setVoicePref(on);
          document.querySelectorAll("[data-as-voice-toggle]").forEach(function (x) { x.setAttribute("aria-pressed", on ? "true" : "false"); x.classList.toggle("is-on", on); });
          if (!on) stopSpeaking(); else unlockSpeech();
          toast(on ? T("Respostas em voz ligadas.") : T("Respostas em voz desligadas."));
        }
      });
      root.querySelectorAll("[data-as-voice-toggle]").forEach(function (x) { var on = voicePref(); x.setAttribute("aria-pressed", on ? "true" : "false"); x.classList.toggle("is-on", on); if (!canSpeak) x.hidden = true; });
      form.addEventListener("submit", function (e) { e.preventDefault(); ask(input.value, false); });
      input.addEventListener("input", sync);
      input.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(input.value, false); } });
      render(); sync();
      if (isPage) { if (history.length) toBottom(); var first = root.getAttribute("data-first"); if (first) ask(first, false); }
    });

    // ---------- botão flutuante e painel lateral ----------
    var w = document.querySelector("[data-asw]");
    if (!w) return;
    var panel = w.querySelector(".asw-panel"), launch = w.querySelector("[data-asw-open]"), teaser = w.querySelector("[data-asw-teaser]");
    var wroot = panel.querySelector("[data-as]"), lastFocus = null, mobile = window.matchMedia("(max-width: 640px)");
    var open = function () {
      if (!panel.hidden) return;
      lastFocus = document.activeElement;
      if (wroot && wroot._asRender) wroot._asRender();
      panel.hidden = false; w.classList.add("is-open"); launch.setAttribute("aria-expanded", "true");
      if (teaser) teaser.hidden = true;
      if (mobile.matches) document.documentElement.classList.add("asw-lock");
      requestAnimationFrame(function () {
        var sc = panel.querySelector("[data-as-scroll]"); if (sc) sc.scrollTop = sc.scrollHeight;
        if (!mobile.matches) { var i = panel.querySelector("[data-as-input]"); if (i) i.focus(); } else { var x = panel.querySelector("[data-asw-close]"); if (x) x.focus({ preventScroll: true }); }
      });
      try { sessionStorage.setItem("ej_asw_seen", "1"); if (!mobile.matches) sessionStorage.setItem("ej_asw_open", "1"); } catch (e) { /* ok */ }
    };
    var close = function () {
      if (panel.hidden) return;
      stopSpeaking();
      panel.hidden = true; w.classList.remove("is-open"); launch.setAttribute("aria-expanded", "false");
      document.documentElement.classList.remove("asw-lock");
      try { sessionStorage.removeItem("ej_asw_open"); } catch (e) { /* ok */ }
      if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true }); else launch.focus({ preventScroll: true });
    };
    launch.addEventListener("click", function () { if (panel.hidden) open(); else close(); });
    w.addEventListener("click", function (e) {
      if (e.target.closest && e.target.closest("[data-asw-close]")) close();
      if (e.target.closest && e.target.closest("[data-asw-teaser-x]")) { teaser.hidden = true; try { sessionStorage.setItem("ej_asw_seen", "1"); } catch (x) { /* ok */ } }
      else if (e.target.closest && e.target.closest("[data-asw-teaser]")) open();
      var a = e.target.closest && e.target.closest(".as-link");
      if (a && mobile.matches) close(); // abre a página por baixo do painel
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !panel.hidden) close(); });
    document.querySelectorAll('a[href$="/assistente/"], a[href$="/assistente"]').forEach(function (a) {
      a.addEventListener("click", function (e) { if (e.metaKey || e.ctrlKey) return; e.preventDefault(); if (document.querySelector("[data-menu-close]")) { var m = document.getElementById("menu"); if (m && !m.hidden) { var x = m.querySelector("[data-menu-close]"); if (x) x.click(); } } open(); });
    });
    try {
      if (sessionStorage.getItem("ej_asw_open") && !mobile.matches) open();
      else if (!sessionStorage.getItem("ej_asw_seen") && teaser) setTimeout(function () { if (panel.hidden) teaser.hidden = false; }, 4500);
    } catch (e) { /* ok */ }
  })();

  // Uma foto ou vídeo de capa que não carrega não fica como imagem partida: sai, e fica o ícone ou a cor da área
  document.addEventListener('error', function (e) {
    var el = e.target;
    if (!el || (el.tagName !== 'IMG' && el.tagName !== 'VIDEO')) return;
    var src = el.getAttribute('src') || '';
    if (src.indexOf('/media/') === -1 && src.indexOf('/avatar/') === -1) return;
    if (!el.closest('.prow-tile, .adm-thumb, .ls-thumb, .pcard-media, .p-cover, .pf-tile, .mp-media, .wp-img, .ps-cover, .pf-band')) return;
    el.classList.add('media-gone');
    var play = el.nextElementSibling;
    if (play && /ct-play|pf-tile-vid|mp-play/.test(play.className)) play.classList.add('media-gone');
  }, true);
})();
