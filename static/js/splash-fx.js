/* Ecrã de abertura: o logótipo nasce como fogo de artifício (só na 1.ª abertura da sessão). */
(function () {
  var root = document.documentElement;
  if (!root.classList.contains("splash-on")) return;
  var splash = document.getElementById("splash");
  var canvas = splash && splash.querySelector(".splash-fx");
  if (!canvas || !canvas.getContext || !window.requestAnimationFrame) return;
  var ctx = canvas.getContext("2d");
  var dpr = Math.min(window.devicePixelRatio || 1, 2);
  var W = 0, H = 0, cx = 0, cy = 0, R = 0;

  function measure() {
    W = splash.clientWidth || window.innerWidth;
    H = splash.clientHeight || window.innerHeight;
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var word = splash.querySelector(".sl");
    var r = word && word.getBoundingClientRect();
    cx = r && r.width ? r.left + r.width / 2 : W / 2;
    cy = r && r.height ? r.top + r.height / 2 : H / 2;
    R = Math.max(150, Math.min(W * 0.42, 250));
  }
  measure();
  window.addEventListener("resize", measure);

  var PALETTES = [
    ["#fff6d6", "#ffd36b", "#ffb547"],           // dourado
    ["#ffffff", "#ffe3f1", "#ffc2df"],           // branco rosado
    ["#f3e8ff", "#d9bcff", "#b993ff"],           // lilás
    ["#fff1e0", "#ffc796", "#ff9d5c"]            // pêssego
  ];
  // Faíscas sincronizadas com o logótipo: cada cabeça rebenta quando aparece (ver .sl-head no CSS)
  var HEADS = [[600, ".sl-head.h1", 0, 0.5], [715, ".sl-head.h2", 1, 0.38], [815, ".sl-head.h3", 3, 0.38]];
  // No fim, dois foguetes festejam à volta do nome: [início, x e y em unidades de R, paleta, tipo]
  var PLAN = [[1850, -0.95, -0.95, 0, "peony"], [2050, 1.0, -0.8, 2, "ring"], [2300, 0.1, -1.25, 0, "willow"]];
  var rockets = [], sparks = [], flashes = [];
  var next = 0, nextHead = 0, start = 0, last = 0;
  var rand = function (a, b) { return a + Math.random() * (b - a); };
  var pick = function (arr) { return arr[(Math.random() * arr.length) | 0]; };

  function launch(p) {
    var tx = cx + p[1] * R, ty = cy + p[2] * R;
    rockets.push({ sx: tx + rand(-40, 40), sy: H + 20, tx: tx, ty: ty, t: 0, dur: rand(470, 560),
                   pal: PALETTES[p[3]], kind: p[4], trail: [] });
  }

  function burst(x, y, pal, kind, scale) {
    scale = scale || 1;
    var n = Math.round((kind === "ring" ? 56 : kind === "willow" ? 74 : 86) * (0.55 + scale * 0.45));
    var base = R * (kind === "willow" ? 0.00155 : 0.0017) * (kind === "ring" ? 1.05 : 1) * scale;
    for (var i = 0; i < n; i++) {
      var a = (i / n) * Math.PI * 2 + rand(-0.06, 0.06);
      var v = kind === "ring" ? base * rand(0.95, 1.03) : base * Math.sqrt(rand(0.15, 1));
      sparks.push({ x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v,
                    age: 0, life: kind === "willow" ? rand(1300, 1700) : rand(900, 1250),
                    c: pick(pal), w: kind === "willow" ? rand(1.4, 2.1) : rand(1.8, 2.8),
                    g: kind === "willow" ? 0.00016 : 0.0001, drag: kind === "willow" ? 0.955 : 0.962 });
    }
    flashes.push({ x: x, y: y, age: 0, c: pal[0], r: R * 0.42 * scale });
  }

  function frame(now) {
    if (!start) { start = last = now; }
    var t = now - start, dt = Math.min(34, now - last);
    last = now;
    if (!document.getElementById("splash") || t > 3700) { window.removeEventListener("resize", measure); return; }
    while (next < PLAN.length && PLAN[next][0] <= t) launch(PLAN[next++]);
    while (nextHead < HEADS.length && HEADS[nextHead][0] <= t) {
      var hd = HEADS[nextHead++], el = splash.querySelector(hd[1]), hr = el && el.getBoundingClientRect();
      if (hr && hr.width >= 0) burst(hr.left + hr.width / 2, hr.top + hr.height / 2, PALETTES[hd[2]], "peony", hd[3]);
    }

    ctx.clearRect(0, 0, W, H);
    ctx.globalCompositeOperation = "lighter";
    ctx.lineCap = "round";

    // foguetes a subir
    for (var i = rockets.length - 1; i >= 0; i--) {
      var r = rockets[i];
      r.t += dt;
      var k = Math.min(1, r.t / r.dur), e = 1 - Math.pow(1 - k, 3);
      var x = r.sx + (r.tx - r.sx) * e, y = r.sy + (r.ty - r.sy) * e;
      r.trail.push([x, y]);
      if (r.trail.length > 9) r.trail.shift();
      for (var j = 1; j < r.trail.length; j++) {
        ctx.strokeStyle = "rgba(255, 226, 190," + (j / r.trail.length) * 0.55 + ")";
        ctx.lineWidth = 1 + j * 0.18;
        ctx.beginPath(); ctx.moveTo(r.trail[j - 1][0], r.trail[j - 1][1]); ctx.lineTo(r.trail[j][0], r.trail[j][1]); ctx.stroke();
      }
      ctx.fillStyle = "#fff8ea";
      ctx.beginPath(); ctx.arc(x, y, 2.1, 0, 6.283); ctx.fill();
      if (k >= 1) { burst(r.tx, r.ty, r.pal, r.kind); rockets.splice(i, 1); }
    }

    // clarão da explosão
    for (i = flashes.length - 1; i >= 0; i--) {
      var f = flashes[i];
      f.age += dt;
      var fa = 1 - f.age / 220;
      if (fa <= 0) { flashes.splice(i, 1); continue; }
      var gr = ctx.createRadialGradient(f.x, f.y, 0, f.x, f.y, f.r);
      gr.addColorStop(0, "rgba(255, 244, 225," + 0.42 * fa + ")");
      gr.addColorStop(1, "rgba(255, 244, 225, 0)");
      ctx.fillStyle = gr;
      ctx.beginPath(); ctx.arc(f.x, f.y, f.r, 0, 6.283); ctx.fill();
    }

    // faíscas: rasto curto, gravidade, atrito e cintilar no fim
    var drag;
    for (i = sparks.length - 1; i >= 0; i--) {
      var s = sparks[i];
      s.age += dt;
      if (s.age >= s.life) { sparks.splice(i, 1); continue; }
      drag = Math.pow(s.drag, dt / 16);
      s.vx *= drag; s.vy = s.vy * drag + s.g * dt;
      s.x += s.vx * dt; s.y += s.vy * dt;
      var life = s.age / s.life;
      var a = Math.pow(1 - life, 1.35);
      if (life > 0.55) a *= 0.45 + Math.random() * 0.55;
      ctx.globalAlpha = a;
      ctx.strokeStyle = s.c;
      ctx.lineWidth = s.w * (1 - life * 0.5);
      ctx.beginPath(); ctx.moveTo(s.x - s.vx * 18, s.y - s.vy * 18); ctx.lineTo(s.x, s.y); ctx.stroke();
    }
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = "source-over";
    window.requestAnimationFrame(frame);
  }
  window.requestAnimationFrame(frame);
})();
