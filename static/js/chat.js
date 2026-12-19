/* Conversas: mensagens em tempo quase real, vistos (✓ / ✓✓ / lida), reações com emoji e ficheiros. */
(function () {
  "use strict";
  var root = document.getElementById("chat");
  if (!root) return;
  var I18N = {};
  try { I18N = JSON.parse(document.body.getAttribute("data-i18n") || "{}"); } catch (e) { I18N = {}; }
  var T = function (s) { return Object.prototype.hasOwnProperty.call(I18N, s) ? I18N[s] : s; };
  var scroller = document.getElementById("ch-scroll"), list = document.getElementById("ch-list");
  var form = document.getElementById("ch-form");
  var csrf = (document.querySelector("input[name=csrf_token]") || {}).value || "";
  var last = parseInt(root.getAttribute("data-last"), 10) || 0;
  var first = parseInt(root.getAttribute("data-first"), 10) || 0;
  var me = root.getAttribute("data-me");
  var pollUrl = root.getAttribute("data-poll"), sendUrl = root.getAttribute("data-send");
  var reactUrl = function (id) { return root.getAttribute("data-react").replace(/\/0\/reagir$/, "/" + id + "/reagir"); };
  var voteUrl = function (id) { return root.getAttribute("data-vote").replace(/\/0\/votar$/, "/" + id + "/votar"); };
  var delUrl = function (id) { return root.getAttribute("data-del").replace(/\/0\/apagar$/, "/" + id + "/apagar"); };
  var post = function (url, fd) {
    return fetch(url, { method: "POST", body: fd, credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || ""); return d; }); });
  };
  var toast = function (msg) {
    var t = document.createElement("div"); t.className = "flashes toasts";
    t.innerHTML = '<div class="flash flash-danger"><span></span></div>'; t.querySelector("span").textContent = msg;
    document.body.appendChild(t); setTimeout(function () { t.remove(); }, 3500);
  };

  // ---------------- arrumar: separadores de dia e balões seguidos da mesma pessoa
  var tidy = function () {
    list.querySelectorAll(".msg-day").forEach(function (d) { d.remove(); });
    var prevDay = null, prev = null;
    list.querySelectorAll(".msg, .msg-sys").forEach(function (m) {
      var day = m.getAttribute("data-day");
      if (day !== prevDay) {
        var sep = document.createElement("div"); sep.className = "msg-day"; sep.innerHTML = "<span></span>";
        sep.firstChild.textContent = T(day); list.insertBefore(sep, m); prevDay = day; prev = null;
      }
      var same = prev && prev.classList.contains("msg") && m.classList.contains("msg") &&
        prev.getAttribute("data-sender") === m.getAttribute("data-sender");
      m.classList.toggle("is-cont", !!same);
      if (prev && prev.classList.contains("msg")) prev.classList.toggle("has-next", !!same);
      prev = m;
    });
    var hello = list.querySelector("[data-hello]");
    if (hello && list.querySelector(".msg, .msg-sys")) hello.remove();
  };
  var nearBottom = function () { return scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 140; };
  var toBottom = function (smooth) { scroller.scrollTo({ top: scroller.scrollHeight, behavior: smooth ? "smooth" : "auto" }); };
  var addHtml = function (html) {
    if (!html) return;
    var tpl = document.createElement("template"); tpl.innerHTML = html;
    Array.prototype.slice.call(tpl.content.children).forEach(function (n) {
      var old = document.getElementById(n.id);
      if (old) { old.replaceWith(n); } else { n.classList.add("is-in"); list.appendChild(n); }
    });
    tidy();
  };
  tidy();

  // ---------------- teclado: tudo quieto, como no WhatsApp
  // Na app, o teclado encolhe a página (a app trata disso). Aqui só acertamos a altura da conversa à parte visível,
  // uma vez por mudança, sem puxar a página a cada instante (era isso que fazia o cabeçalho tremer).
  var html = document.documentElement;
  html.classList.add("chat-open");
  var vv = window.visualViewport;
  var lastH = 0, raf = 0, settle = 0;
  var fit = function () {
    raf = 0;
    var h = Math.round(vv ? vv.height : window.innerHeight);
    if (Math.abs(h - lastH) < 2) return;
    var stick = nearBottom();
    lastH = h;
    root.style.height = h + "px";
    if (stick) toBottom(false);
  };
  var queueFit = function () { if (!raf) raf = requestAnimationFrame(fit); };
  // Num navegador (fora da app) o iPhone pode deslocar a vista: corrigimos uma só vez, quando o teclado acaba de abrir
  var realign = function () {
    clearTimeout(settle);
    settle = setTimeout(function () {
      var off = vv ? Math.round(vv.offsetTop) : 0;
      root.classList.toggle("is-shifted", off > 0);
      root.style.transform = off > 0 ? "translateY(" + off + "px)" : "";
    }, 140);
  };
  if (vv) {
    vv.addEventListener("resize", function () { queueFit(); realign(); });
    vv.addEventListener("scroll", realign);
  } else {
    window.addEventListener("resize", queueFit);
  }
  fit();

  toBottom(false);
  requestAnimationFrame(function () { toBottom(false); });

  // ---------------- novas mensagens, vistos e reações
  var newPill = null;
  var showNew = function () {
    if (newPill) return;
    newPill = document.createElement("button"); newPill.type = "button"; newPill.className = "ch-newpill";
    newPill.textContent = "↓ " + T("Novas mensagens");
    newPill.addEventListener("click", function () { toBottom(true); });
    root.appendChild(newPill);
  };
  scroller.addEventListener("scroll", function () { if (newPill && nearBottom()) { newPill.remove(); newPill = null; } }, { passive: true });
  var busy = false, timer = null;
  var poll = function () {
    if (busy) return schedule();
    busy = true;
    var vis = document.visibilityState === "visible" ? 1 : 0;
    fetch(pollUrl + "?depois=" + last + "&visivel=" + vis, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        var stick = nearBottom();
        if (d.html) {
          addHtml(d.html); last = d.last_id;
          if (stick) toBottom(true); else showNew();
        }
        Object.keys(d.ticks || {}).forEach(function (id) {
          var t = document.querySelector("#m" + id + " [data-tick]");
          if (t && !t.classList.contains("t-" + d.ticks[id])) { t.className = "tick t-" + d.ticks[id] + " is-up"; }
        });
        Object.keys(d.reacts || {}).forEach(function (id) {
          var box = document.querySelector('[data-rx="' + id + '"]');
          if (box && box.innerHTML.trim() !== d.reacts[id].trim()) {
            var had = box.children.length;
            box.innerHTML = d.reacts[id];
            if (box.children.length > had) box.classList.add("is-pop");
            setTimeout(function () { box.classList.remove("is-pop"); }, 500);
          }
        });
        (d.deleted || []).forEach(function (id) { markDeleted(document.getElementById("m" + id), false); });
        Object.keys(d.polls || {}).forEach(function (id) {
          var box = document.querySelector('[data-poll-box="' + id + '"]');
          if (box && !box.classList.contains("is-busy") && box.getAttribute("data-sig") !== d.polls[id].sig) applyPoll(box, d.polls[id].html);
        });
        var st = root.querySelector("[data-status]"), dot = root.querySelector("[data-online]");
        if (d.seen !== undefined && st && !root.querySelector(".cl-group")) { st.textContent = T(d.seen); }
        if (dot) dot.hidden = !d.online;
      })
      .catch(function () {})
      .then(function () { busy = false; schedule(); });
  };
  var schedule = function () {
    clearTimeout(timer);
    timer = setTimeout(poll, document.visibilityState === "visible" ? 2500 : 10000);
  };
  document.addEventListener("visibilitychange", function () { if (document.visibilityState === "visible") { clearTimeout(timer); poll(); } });
  schedule();

  // ---------------- mensagens anteriores
  var olderBtn = root.querySelector("[data-older]");
  var loadOlder = function () {
    if (!olderBtn || !olderBtn.isConnected) return Promise.resolve(false);
    olderBtn.disabled = true;
    return fetch(pollUrl + "?antes=" + first, { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { return r.json(); }).then(function (d) {
        var h0 = scroller.scrollHeight;
        var tpl = document.createElement("template"); tpl.innerHTML = d.html;
        list.insertBefore(tpl.content, list.firstChild); tidy();
        scroller.scrollTop += scroller.scrollHeight - h0;
        if (d.first_id) first = d.first_id;
        if (!d.has_older) olderBtn.remove(); else olderBtn.disabled = false;
        return true;
      }).catch(function () { olderBtn.disabled = false; return false; });
  };
  if (olderBtn) olderBtn.addEventListener("click", loadOlder);

  // ---------------- escrever e enviar
  if (form) {
    var ta = document.getElementById("ch-input"), sendBtn = form.querySelector(".ch-send");
    var fileIn = form.querySelector("[data-ch-file]"), attach = form.querySelector(".ch-attach");
    var picked = null;
    var grow = function () { ta.style.height = "auto"; ta.style.height = Math.min(ta.scrollHeight, 132) + "px"; };
    var sync = function () { sendBtn.disabled = !(ta.value.trim() || picked); };
    ta.addEventListener("input", function () { grow(); sync(); });
    ta.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey && window.matchMedia("(pointer: fine)").matches) { e.preventDefault(); form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event("submit", { cancelable: true })); }
    });
    var clearFile = function () { picked = null; fileIn.value = ""; attach.hidden = true; sync(); };
    attach.querySelector("[data-ch-unattach]").addEventListener("click", clearFile);
    fileIn.addEventListener("change", function () {
      closeMenu();
      var f = fileIn.files && fileIn.files[0]; if (!f) return;
      var isPdf = /pdf$/i.test(f.type) || /\.pdf$/i.test(f.name);
      var limit = isPdf ? 5 : 4;
      if (f.size > limit * 1024 * 1024 && isPdf) { toast(T("O ficheiro é demasiado grande.")); fileIn.value = ""; return; }
      var done = function (out) { picked = out; attach.hidden = false; attach.querySelector(".ch-attach-n").textContent = (isPdf ? "📄 " : "📷 ") + out.name; sync(); ta.focus(); };
      if (isPdf || !window.HTMLCanvasElement) return done(f);
      // reduzir fotos antes de enviar
      var url = URL.createObjectURL(f), img = new Image();
      img.onload = function () {
        var s = Math.min(1, 1600 / Math.max(img.naturalWidth, img.naturalHeight));
        var c = document.createElement("canvas"); c.width = Math.round(img.naturalWidth * s); c.height = Math.round(img.naturalHeight * s);
        var cx = c.getContext("2d"); cx.fillStyle = "#fff"; cx.fillRect(0, 0, c.width, c.height); cx.drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        c.toBlob(function (b) { done(b ? new File([b], (f.name.replace(/\.[^.]+$/, "") || "foto") + ".jpg", { type: "image/jpeg" }) : f); }, "image/jpeg", 0.85);
      };
      img.onerror = function () { done(f); };
      img.src = url;
    });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var text = ta.value.trim();
      if (!text && !picked) return;
      var fd = new FormData(); fd.append("csrf_token", csrf); fd.append("body", text);
      if (picked) fd.append("file", picked, picked.name);
      var rq = reply; if (rq) fd.append("reply_to", rq.id);
      // aparece logo, com o relógio, até o servidor confirmar
      var tmp = document.createElement("div"); tmp.className = "msg is-mine is-pending is-in";
      tmp.setAttribute("data-day", T("Hoje")); tmp.setAttribute("data-sender", me);
      tmp.innerHTML = '<div class="msg-col"><div class="msg-b"><p class="msg-t"></p><span class="msg-meta"><i class="tick t-wait"></i></span></div></div>';
      tmp.querySelector(".msg-t").textContent = text || (picked ? picked.name : "");
      if (rq) {
        var qb = document.createElement("span"); qb.className = "msg-quote" + (rq.me ? " is-me" : "");
        qb.innerHTML = '<span class="mq-in"><b></b><span class="mq-t"></span></span>';
        qb.querySelector("b").textContent = rq.name; qb.querySelector(".mq-t").textContent = rq.text;
        tmp.querySelector(".msg-b").insertBefore(qb, tmp.querySelector(".msg-t"));
      }
      cancelReply(true);
      list.appendChild(tmp); tidy(); toBottom(true);
      ta.value = ""; grow(); clearFile(); sync(); ta.focus();
      post(sendUrl, fd).then(function (d) {
        tmp.remove(); addHtml(d.html); last = Math.max(last, d.last_id); toBottom(true);
      }).catch(function (err) {
        tmp.classList.add("is-failed"); tmp.querySelector(".msg-meta").textContent = T("Não enviada");
        if (err.message) toast(err.message);
      });
    });
  }

  // ---------------- reações (carregar e manter / tocar duas vezes) e menu da mensagem
  var bar = document.getElementById("rx-bar"), scrim = document.getElementById("rx-scrim");
  var target = null;
  var burst = function (msg, emoji) {
    var r = msg.querySelector(".msg-b").getBoundingClientRect();
    for (var k = 0; k < (emoji === "❤️" ? 5 : 3); k++) {
      var b = document.createElement("span"); b.className = "rx-burst"; b.textContent = emoji;
      b.style.left = (r.left + r.width / 2 + (k - 1) * 18) + "px"; b.style.top = (r.top + 6) + "px";
      b.style.animationDelay = (k * 70) + "ms";
      document.body.appendChild(b); setTimeout(function (n) { n.remove(); }.bind(null, b), 1300);
    }
  };
  var react = function (msg, emoji) {
    var id = msg.getAttribute("data-mid");
    var fd = new FormData(); fd.append("csrf_token", csrf); fd.append("emoji", emoji);
    if (navigator.vibrate) navigator.vibrate(12);
    post(reactUrl(id), fd).then(function (d) {
      var box = msg.querySelector("[data-rx]"); box.innerHTML = d.html;
      if (d.added) { burst(msg, emoji); box.classList.add("is-pop"); setTimeout(function () { box.classList.remove("is-pop"); }, 500); }
    }).catch(function () {});
  };
  var closeBar = function () {
    bar.hidden = true; scrim.hidden = true; bar.classList.remove("is-open");
    if (target) target.classList.remove("is-picked"); target = null;
  };
  var openBar = function (msg) {
    if (msg.classList.contains("is-deleted") || msg.classList.contains("is-pending")) return;
    target = msg; msg.classList.add("is-picked");
    bar.querySelector("[data-delete]").hidden = !msg.classList.contains("is-mine");
    bar.querySelector("[data-copy]").hidden = !msg.querySelector(".msg-t");
    bar.querySelector("[data-reply]").hidden = !form;
    bar.hidden = false; scrim.hidden = false;
    var r = msg.querySelector(".msg-b").getBoundingClientRect(), bw = Math.min(bar.offsetWidth || 340, window.innerWidth - 16);
    var left = msg.classList.contains("is-mine") ? r.right - bw : r.left;
    bar.style.left = Math.max(8, Math.min(left, window.innerWidth - bw - 8)) + "px";
    var top = r.top - 64;
    bar.style.top = (top < 70 ? r.bottom + 8 : top) + "px";
    requestAnimationFrame(function () { bar.classList.add("is-open"); });
    if (navigator.vibrate) navigator.vibrate(18);
  };
  scrim.addEventListener("click", closeBar);
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !bar.hidden) closeBar(); });
  bar.addEventListener("click", function (e) {
    var p = e.target.closest("[data-pick]");
    if (p && target) { var t = target; closeBar(); react(t, p.getAttribute("data-pick")); return; }
    if (e.target.closest("[data-reply]") && target) { var rt = target; closeBar(); startReply(rt); return; }
    if (e.target.closest("[data-copy]") && target) {
      var txt = target.querySelector(".msg-t").textContent; closeBar();
      if (navigator.clipboard) navigator.clipboard.writeText(txt);
      return;
    }
    if (e.target.closest("[data-delete]") && target) {
      var m = target; closeBar();
      if (!window.confirm(T("Apagar esta mensagem para todos?"))) return;
      var fd = new FormData(); fd.append("csrf_token", csrf);
      post(delUrl(m.getAttribute("data-mid")), fd).then(function () { markDeleted(m, true); }).catch(function () {});
    }
  });
  var markDeleted = function (m, mine) {
    if (!m || m.classList.contains("is-deleted")) return;
    m.classList.add("is-deleted"); m.classList.remove("is-big", "is-heart");
    var b = m.querySelector(".msg-b"), meta = b.querySelector(".msg-meta"), name = b.querySelector(".msg-name");
    b.innerHTML = ""; if (name) b.appendChild(name);
    var p = document.createElement("p"); p.className = "msg-t msg-del";
    p.textContent = m.classList.contains("is-mine") ? T("Apagaste esta mensagem") : T("Esta mensagem foi apagada");
    b.appendChild(p); if (meta) { var tk = meta.querySelector("[data-tick]"); if (tk) tk.remove(); b.appendChild(meta); }
    var rx = m.querySelector("[data-rx]"); if (rx) rx.innerHTML = "";
  };
  // carregar e manter (telemóvel) / botão direito (computador)
  var pressT = null, pressMsg = null, moved = false, lastTap = 0, lastTapMsg = null;
  list.addEventListener("touchstart", function (e) {
    var m = e.target.closest(".msg"); if (!m) return;
    pressMsg = m; moved = false;
    pressT = setTimeout(function () { if (!moved) { openBar(m); pressMsg = null; } }, 420);
  }, { passive: true });
  list.addEventListener("touchmove", function () { moved = true; clearTimeout(pressT); }, { passive: true });
  list.addEventListener("touchend", function (e) {
    clearTimeout(pressT);
    var m = e.target.closest(".msg");
    if (!m || moved || !bar.hidden || e.target.closest(".poll-opt, a, button")) return;
    var now = Date.now();
    if (lastTapMsg === m && now - lastTap < 320) { e.preventDefault(); react(m, "❤️"); lastTap = 0; lastTapMsg = null; }
    else { lastTap = now; lastTapMsg = m; }
  });
  list.addEventListener("contextmenu", function (e) {
    var m = e.target.closest(".msg"); if (!m) return;
    e.preventDefault(); openBar(m);
  });
  list.addEventListener("dblclick", function (e) {
    var m = e.target.closest(".msg"); if (!m || e.target.closest(".msg-img, a, .poll, .msg-quote")) return;
    if (window.getSelection) window.getSelection().removeAllRanges();
    react(m, "❤️");
  });
  // tocar num emoji já posto junta-se (ou tira o teu)
  list.addEventListener("click", function (e) {
    var chip = e.target.closest("[data-rx-emoji]"); if (!chip) return;
    react(chip.closest(".msg"), chip.getAttribute("data-rx-emoji"));
  });

  // ---------------- menu "+" (foto ou documento, sondagem)
  var menuBtn = root.querySelector("[data-ch-menu]"), menu = document.getElementById("ch-menu");
  var closeMenu = function () {
    if (!menu || menu.hidden) return;
    menu.classList.remove("is-open"); menuBtn.setAttribute("aria-expanded", "false");
    setTimeout(function () { if (!menu.classList.contains("is-open")) menu.hidden = true; }, 160);
  };
  if (menuBtn && menu) {
    menuBtn.addEventListener("click", function (e) {
      e.stopPropagation();
      if (!menu.hidden && menu.classList.contains("is-open")) return closeMenu();
      menu.hidden = false; menuBtn.setAttribute("aria-expanded", "true");
      requestAnimationFrame(function () { menu.classList.add("is-open"); });
    });
    document.addEventListener("click", function (e) { if (!e.target.closest(".ch-plus")) closeMenu(); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeMenu(); });
  }

  // ---------------- nova sondagem
  var sheet = document.getElementById("pl-sheet"), plScrim = document.getElementById("pl-scrim");
  if (sheet) {
    var q = sheet.querySelector("#pl-q"), opts = sheet.querySelector("#pl-opts"), plSend = sheet.querySelector(".pl-send");
    var MAXO = 12;
    var inputs = function () { return Array.prototype.slice.call(opts.querySelectorAll("input")); };
    var plSync = function () {
      var filled = inputs().filter(function (i) { return i.value.trim(); }).length;
      plSend.disabled = !(q.value.trim() && filled >= 2);
      var all = inputs();
      all.forEach(function (i, k) { i.parentNode.querySelector("[data-pl-rm]").hidden = all.length <= 2 || (k === all.length - 1 && !i.value.trim()); });
      var lastIn = all[all.length - 1];
      if (lastIn && lastIn.value.trim() && all.length < MAXO) {
        var row = lastIn.parentNode.cloneNode(true), inp = row.querySelector("input");
        inp.value = ""; inp.placeholder = T("Adicionar opção"); inp.setAttribute("aria-label", T("Adicionar opção"));
        row.classList.add("is-new"); opts.appendChild(row);
        row.querySelector("[data-pl-rm]").hidden = true;
      }
    };
    var growQ = function () { q.style.height = "auto"; q.style.height = Math.min(q.scrollHeight, 120) + "px"; };
    var openSheet = function () {
      closeMenu();
      sheet.hidden = false; plScrim.hidden = false;
      requestAnimationFrame(function () { sheet.classList.add("is-open"); plScrim.classList.add("is-open"); });
      setTimeout(function () { q.focus(); }, 220);
    };
    var closeSheet = function () {
      sheet.classList.remove("is-open"); plScrim.classList.remove("is-open");
      if (document.activeElement && sheet.contains(document.activeElement)) document.activeElement.blur();
      setTimeout(function () { sheet.hidden = true; plScrim.hidden = true; }, 220);
    };
    var resetSheet = function () {
      q.value = ""; growQ(); sheet.querySelector("input[name=multi]").checked = false;
      inputs().forEach(function (i, k) { if (k > 1) i.parentNode.remove(); else i.value = ""; });
      plSync();
    };
    root.querySelector("[data-ch-poll]").addEventListener("click", openSheet);
    plScrim.addEventListener("click", closeSheet);
    sheet.querySelector("[data-pl-close]").addEventListener("click", closeSheet);
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !sheet.hidden) closeSheet(); });
    q.addEventListener("input", function () { growQ(); plSync(); });
    opts.addEventListener("input", plSync);
    opts.addEventListener("keydown", function (e) {
      if (e.key !== "Enter") return;
      e.preventDefault();
      var all = inputs(), k = all.indexOf(e.target);
      if (k > -1 && all[k + 1]) all[k + 1].focus();
    });
    opts.addEventListener("click", function (e) {
      var rm = e.target.closest("[data-pl-rm]"); if (!rm) return;
      rm.parentNode.remove(); plSync();
    });
    sheet.addEventListener("submit", function (e) {
      e.preventDefault();
      if (plSend.disabled) return;
      var fd = new FormData(sheet); fd.append("csrf_token", csrf);
      plSend.disabled = true;
      post(sheet.getAttribute("data-url"), fd).then(function (d) {
        closeSheet(); resetSheet();
        addHtml(d.html); last = Math.max(last, d.last_id); toBottom(true);
      }).catch(function (err) { plSend.disabled = false; toast(T(err.message || "Não enviada")); });
    });
    plSync();
  }

  // ---------------- votar nas sondagens
  // Atualiza a sondagem no sítio (as barras deslizam até ao novo valor em vez de saltarem)
  var applyPoll = function (box, html) {
    var tpl = document.createElement("template"); tpl.innerHTML = html.trim();
    var fresh = tpl.content.firstElementChild; if (!fresh) return;
    var a = box.querySelectorAll("[data-vote]"), b = fresh.querySelectorAll("[data-vote]");
    var same = a.length === b.length && Array.prototype.every.call(a, function (o, k) { return o.getAttribute("data-vote") === b[k].getAttribute("data-vote"); });
    if (!same) { box.replaceWith(fresh); return; }
    Array.prototype.forEach.call(a, function (o, k) {
      var n = b[k];
      o.className = n.className; o.setAttribute("aria-pressed", n.getAttribute("aria-pressed"));
      o.querySelector(".poll-n").textContent = n.querySelector(".poll-n").textContent;
      o.querySelector(".poll-who").innerHTML = n.querySelector(".poll-who").innerHTML;
      o.querySelector(".poll-bar i").className = n.querySelector(".poll-bar i").className;
    });
    box.className = fresh.className;
    box.setAttribute("data-sig", fresh.getAttribute("data-sig"));
    box.querySelector(".poll-total").textContent = fresh.querySelector(".poll-total").textContent;
  };
  list.addEventListener("click", function (e) {
    var opt = e.target.closest("[data-vote]"); if (!opt) return;
    var box = opt.closest("[data-poll-box]"), msg = opt.closest(".msg");
    if (!box || !msg || box.classList.contains("is-busy")) return;
    box.classList.add("is-busy");
    // resposta imediata no ecrã; o servidor confirma logo a seguir
    var multi = box.querySelector(".poll-opts").classList.contains("is-multi");
    var was = opt.classList.contains("is-mine");
    if (!multi) box.querySelectorAll(".poll-opt.is-mine").forEach(function (o) { o.classList.remove("is-mine"); });
    opt.classList.toggle("is-mine", !was);
    if (!was) { opt.classList.add("is-tapped"); setTimeout(function () { opt.classList.remove("is-tapped"); }, 380); }
    if (navigator.vibrate) navigator.vibrate(10);
    var fd = new FormData(); fd.append("csrf_token", csrf); fd.append("option", opt.getAttribute("data-vote"));
    post(voteUrl(msg.getAttribute("data-mid")), fd)
      .then(function (d) { box.classList.remove("is-busy"); applyPoll(box, d.html); })
      .catch(function () { box.classList.remove("is-busy"); opt.classList.toggle("is-mine", was); toast(T("Não foi possível votar. Tenta de novo.")); });
  });

  // ---------------- responder: arrastar a mensagem para a direita (como no WhatsApp) ou "Responder" no menu
  var reply = null;
  var rBox = form ? form.querySelector(".ch-reply") : null;
  var startReply = function (msg) {
    if (!form || !rBox || !msg || msg.classList.contains("is-deleted") || msg.classList.contains("is-pending")) return;
    var mineMsg = msg.classList.contains("is-mine");
    reply = { id: msg.getAttribute("data-mid"), me: mineMsg,
              name: mineMsg ? T("Tu") : (msg.getAttribute("data-qname") || ""), text: msg.getAttribute("data-qtext") || "" };
    rBox.querySelector(".ch-reply-n").textContent = reply.name;
    rBox.querySelector(".ch-reply-t").textContent = reply.text;
    var img = rBox.querySelector(".ch-reply-img"), src = msg.getAttribute("data-qimg");
    if (img) img.remove();
    if (src) {   // miniatura só quando se responde a uma foto
      img = document.createElement("img"); img.className = "ch-reply-img"; img.alt = ""; img.src = src;
      rBox.insertBefore(img, rBox.querySelector("[data-ch-unreply]"));
    }
    rBox.classList.toggle("is-me", mineMsg);
    var wasHidden = rBox.hidden;
    rBox.hidden = false;
    if (wasHidden) { rBox.classList.remove("is-in"); void rBox.offsetWidth; rBox.classList.add("is-in"); }
    var stick = nearBottom();
    var ta2 = document.getElementById("ch-input"); if (ta2) ta2.focus();
    if (stick) requestAnimationFrame(function () { toBottom(false); });
  };
  var cancelReply = function (quiet) {
    reply = null;
    if (rBox) rBox.hidden = true;
    if (!quiet) { var ta3 = document.getElementById("ch-input"); if (ta3) ta3.focus(); }
  };
  if (rBox) rBox.querySelector("[data-ch-unreply]").addEventListener("click", function () { cancelReply(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && reply && bar.hidden) cancelReply(true); });

  var sw = null, SWIPE = 58;
  var arrow = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H12"/></svg>';
  list.addEventListener("touchstart", function (e) {
    sw = null;
    var m = e.target.closest(".msg");
    if (!form || !m || e.touches.length > 1 || m.classList.contains("is-deleted") || m.classList.contains("is-pending")) return;
    var t = e.touches[0];
    sw = { m: m, col: m.querySelector(".msg-col"), av: m.querySelector(".msg-av"), x: t.clientX, y: t.clientY, on: false, hit: false, ico: null };
  }, { passive: true });
  list.addEventListener("touchmove", function (e) {
    if (!sw || !sw.col) return;
    var t = e.touches[0], dx = t.clientX - sw.x, dy = t.clientY - sw.y;
    if (!sw.on) {
      if (Math.abs(dy) > 10 && Math.abs(dy) >= Math.abs(dx)) { sw = null; return; }   // está a deslizar a conversa
      if (dx < 12 || dx < Math.abs(dy) * 1.4) return;
      sw.on = true; sw.m.classList.add("is-swiping");
      var ico = document.createElement("span"); ico.className = "msg-swipe"; ico.innerHTML = arrow;
      ico.style.left = (sw.av ? 4 : Math.max(4, sw.col.offsetLeft - 34)) + "px";
      sw.m.appendChild(ico); sw.ico = ico;
    }
    var d = Math.max(0, dx - 12), shift = d < 70 ? d : 70 + (d - 70) * 0.2;
    shift = Math.min(shift, 92);
    sw.col.style.transform = "translateX(" + shift + "px)";
    if (sw.av) sw.av.style.transform = sw.col.style.transform;
    var p = Math.min(1, shift / SWIPE);
    sw.ico.style.opacity = p; sw.ico.style.transform = "scale(" + (0.4 + 0.6 * p) + ")";
    if (shift >= SWIPE && !sw.hit) { sw.hit = true; sw.ico.classList.add("is-hit"); if (navigator.vibrate) navigator.vibrate(12); }
    else if (shift < SWIPE && sw.hit) { sw.hit = false; sw.ico.classList.remove("is-hit"); }
  }, { passive: true });
  var endSwipe = function () {
    var s2 = sw; sw = null;
    if (!s2 || !s2.on) return;
    s2.col.classList.add("is-back"); s2.col.style.transform = "";
    if (s2.av) { s2.av.classList.add("is-back"); s2.av.style.transform = ""; }
    if (s2.ico) { s2.ico.style.opacity = "0"; s2.ico.style.transform = "scale(.4)"; }
    setTimeout(function () { s2.col.classList.remove("is-back"); if (s2.av) s2.av.classList.remove("is-back"); s2.m.classList.remove("is-swiping"); if (s2.ico) s2.ico.remove(); }, 260);
    if (s2.hit) startReply(s2.m);
  };
  list.addEventListener("touchend", endSwipe);
  list.addEventListener("touchcancel", endSwipe);

  // tocar na citação: vai à mensagem original (carrega as anteriores se for preciso)
  var flash = function (el) {
    el.scrollIntoView({ block: "center", behavior: "smooth" });
    el.classList.remove("is-flash"); void el.offsetWidth; el.classList.add("is-flash");
    setTimeout(function () { el.classList.remove("is-flash"); }, 1600);
  };
  var seek = function (id, tries) {
    var el = document.getElementById("m" + id);
    if (el) return flash(el);
    if (tries <= 0) return;
    loadOlder().then(function (more) { if (more) seek(id, tries - 1); else toast(T("Esta mensagem já não está disponível.")); });
  };
  list.addEventListener("click", function (e) {
    var q = e.target.closest("[data-goto]"); if (!q) return;
    e.preventDefault(); seek(q.getAttribute("data-goto"), 20);
  });
})();
