/* 溯壑便携净水壶 · 10 秒介绍动画 —— 分镜绘制与播放器。
 *
 * 零依赖、零构建、零外链：Canvas 2D 按帧号确定地重画整帧，window.renderFrame(n) 是唯一入口。
 * 时间轴数据来自 src/shot_data.js（由 tools/build_shots.py 从 02-inputs/*.csv 生成）。
 * COPY 与 LAYOUT 两张表与 render.py 里的同名表逐字相同（04-rubric/check.py 会核对）。
 */
(function () {
  'use strict';

  var D = window.SHOT_DATA;
  var W = D.width, H = D.height, FPS = D.fps, TOTAL = D.total_frames, LAST = TOTAL - 1;
  var FONT = '"Microsoft YaHei", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Source Han Sans SC", sans-serif';

  /*COPY-BEGIN*/
  var COPY = {
    "brand": "溯壑",
    "product": "溯壑便携净水壶",
    "eyebrow": "溯壑 · 户外净水系列",
    "subtitle": "从溪流到壶口，全程净水",
    "slogan": "每一口，都有来处",
    "price_label": "到手价",
    "price": "¥269",
    "price_note": "溯壑便携净水壶",
    "shot_names": ["开场", "亮点", "净水", "规格", "价格"],
    "cards": [
      {"icon": "紫外灯", "title": "紫外杀菌", "desc": "UV-C 灯珠，每 4 分钟净水一轮"},
      {"icon": "膜管", "title": "超滤膜", "desc": "0.01 微米膜，泥沙虫卵拦在壶外"},
      {"icon": "指示灯", "title": "三色指示", "desc": "水质状态，三色灯一眼看清"}
    ]
  };
  /*COPY-END*/

  /*LAYOUT-BEGIN*/
  var LAYOUT = {
    "bg": [
      ["#0A2B33", "#061A22"],
      ["#0B3140", "#071E2B"],
      ["#0C3A3A", "#08252A"],
      ["#10324A", "#0A1F31"],
      ["#0A2E38", "#061C25"]
    ],
    "colors": {
      "ink": "#EAF4F4",
      "muted": "#8FB6C2",
      "accent": "#3ECFB2",
      "amber": "#F4C95D",
      "card_fill": "#14404B",
      "card_line": "#2B6470",
      "icon_bg": "#0F333C",
      "bottle_fill": "#16424D",
      "bottle_line": "#7FD6CC",
      "water": "#2E9FB5",
      "water_top": "#8FE3F0",
      "dot_off": "#24505C",
      "dot_on": ["#F4C95D", "#6EE7A0", "#3ECFB2"]
    },
    "title": {"x": 64, "eyebrow_y": 72, "title_y": 126, "subtitle_y": 162, "eyebrow_size": 20, "title_size": 52, "subtitle_size": 24, "slide_px": 440},
    "bottle": {"cap": [226, 184, 354, 224, 12], "neck": [240, 224, 340, 258], "body": [196, 256, 384, 582, 34], "inner": [210, 270, 370, 568, 24], "water_top_full": 352, "lamp": [290, 204, 8], "dots": [[262, 300], [290, 300], [318, 300]], "dot_r": 7, "rise_px": 540},
    "cards": {"x": 640, "w": 560, "h": 128, "ys": [152, 302, 452], "r": 18, "icon_cx": 60, "icon_r": 34, "text_x": 116, "title_y": 56, "desc_y": 96, "title_size": 30, "desc_size": 20, "index_x": 532, "index_y": 44, "index_size": 18},
    "rows": {"x": 640, "w": 560, "h": 76, "ys": [150, 242, 334, 426], "bar": [0, 18, 6, 58], "key_x": 24, "value_x": 560, "text_y": 48, "key_size": 22, "value_size": 30, "divider_y": 75},
    "slogan": {"right_x": 1200, "y": 566, "size": 26},
    "price": {"box": [64, 606, 1216, 676, 20], "label_x": 96, "label_y": 44, "label_size": 22, "price_x": 176, "price_y": 49, "price_size": 40, "note_x": 1184, "note_y": 44, "note_size": 22, "rise_px": 130},
    "timeline": {"title_in_at": 0.3, "cards_in_at": [0.2, 0.9, 1.5], "cards_out_at": [0.0, 0.1, 0.2], "cards_out_s": 0.3, "dots_at": [0.5, 1.0, 1.5], "slogan_in_at": 0.5}
  };
  /*LAYOUT-END*/

  var canvas = document.getElementById('screen');
  var ctx = canvas.getContext('2d');
  var timeline = document.getElementById('timeline');
  var readout = document.getElementById('readout');
  var shotsBox = document.getElementById('shots');
  var btnPlay = document.getElementById('btn-play');
  var btnPause = document.getElementById('btn-pause');

  // ---------- 时间轴工具 ----------

  function clamp01(v) { return v < 0 ? 0 : (v > 1 ? 1 : v); }

  // 秒 → 帧号（与 render.py 的 frame_of 相同）
  function frameOf(sec) { return Math.floor(sec * FPS + 1e-9 + 0.5); }

  function shotIndexAt(n) {
    for (var i = D.shots.length - 1; i >= 0; i--) {
      if (n >= D.shots[i].start_frame) { return i; }
    }
    return 0;
  }

  function progress(n, startFrame, durFrames) {
    return clamp01((n - startFrame) / durFrames);
  }

  function ease(name, t) {
    if (name === 'easeOutCirc') { return Math.sqrt(1 - (t - 1) * (t - 1)); }
    if (name === 'easeInOutQuint') { return t < 0.5 ? 16 * t * t * t * t * t : 1 - Math.pow(2 - 2 * t, 5) / 2; }
    if (name === 'easeInOutBack') {
      var c2 = 1.70158 * 1.525;
      if (t < 0.5) { return (2 * t) * (2 * t) * ((c2 + 1) * 2 * t - c2) / 2; }
      return (2 * t - 2) * (2 * t - 2) * ((c2 + 1) * (2 * t - 2) + c2) / 2 + 1;
    }
    if (name === 'easeInCubic') { return t * t * t; }
    throw new Error('未知缓动：' + name);
  }

  // ---------- 绘图基元 ----------

  function rrPath(x, y, w, h, r) {
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, r);
  }

  function rr(x, y, w, h, r, fill, stroke, lw) {
    rrPath(x, y, w, h, r);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); }
  }

  function circle(cx, cy, r, fill, stroke, lw) {
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); }
  }

  function line(x0, y0, x1, y1) {
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.lineTo(x1, y1);
    ctx.stroke();
  }

  function text(str, x, y, size, weight, color, align) {
    ctx.font = weight + ' ' + size + 'px ' + FONT;
    ctx.textAlign = align || 'left';
    ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = color;
    ctx.fillText(str, x, y);
    // 记下这段文字的墨迹包围盒（画布坐标），判定脚本据此把文字块排除在两套实现的像素比对之外
    var m = ctx.measureText(str);
    var left = ctx.textAlign === 'right' ? x - m.width : x;
    lastTexts.push([left, y - m.actualBoundingBoxAscent, left + m.width, y + m.actualBoundingBoxDescent]);
  }

  function strokeAccent() {
    ctx.strokeStyle = LAYOUT.colors.accent;
    ctx.lineWidth = 3;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
  }

  // ---------- 三枚图标（卡片左侧圆底内） ----------

  function drawIcon(i, cx, cy) {
    var C = LAYOUT.colors;
    strokeAccent();
    if (i === 0) {
      // 紫外灯：竖直灯管 + 两侧各三道光线
      rr(cx - 9, cy - 18, 18, 36, 9, null, C.accent, 3);
      [-12, 0, 12].forEach(function (o) {
        line(cx - 18, cy + o, cx - 27, cy + o);
        line(cx + 18, cy + o, cx + 27, cy + o);
      });
    } else if (i === 1) {
      // 膜管：横置膜管 + 中间三段膜丝 + 左侧被拦下的颗粒
      rr(cx - 22, cy - 11, 44, 22, 11, null, C.accent, 3);
      [[-8, -4], [-2, 2], [4, 8]].forEach(function (seg) {
        line(cx, cy + seg[0], cx, cy + seg[1]);
      });
      circle(cx - 13, cy - 4, 2.5, C.accent, null, 0);
      circle(cx - 9, cy + 4, 2.5, C.accent, null, 0);
      circle(cx + 12, cy, 2.5, C.accent, null, 0);
    } else {
      // 指示灯：胶囊面板里三颗不同颜色的灯
      rr(cx - 24, cy - 12, 48, 24, 12, null, C.accent, 3);
      for (var k = 0; k < 3; k++) {
        circle(cx - 12 + 12 * k, cy, 4.5, C.dot_on[k], null, 0);
      }
    }
  }

  // ---------- 各元素 ----------

  function drawBottle(n) {
    var B = LAYOUT.bottle, C = LAYOUT.colors, s1 = D.shots[0], s3 = D.shots[2];
    var e = ease(s1.ease_name, progress(n, s1.start_frame, frameOf(s1.enter_s)));
    var dy = (1 - e) * B.rise_px;
    if (dy >= B.rise_px) { return; }
    ctx.save();
    ctx.translate(0, dy);
    rr(B.neck[0], B.neck[1], B.neck[2] - B.neck[0], B.neck[3] - B.neck[1], 0, C.bottle_fill, C.bottle_line, 3);
    rr(B.body[0], B.body[1], B.body[2] - B.body[0], B.body[3] - B.body[1], B.body[4], C.bottle_fill, C.bottle_line, 3);
    rr(B.inner[0], B.inner[1], B.inner[2] - B.inner[0], B.inner[3] - B.inner[1], B.inner[4], C.icon_bg, C.dot_off, 2);
    // 第 3 段镜头：水位按该段缓动上升
    var ew = ease(s3.ease_name, progress(n, s3.start_frame, frameOf(s3.enter_s)));
    var I = B.inner, top = I[3] - ew * (I[3] - B.water_top_full);
    if (I[3] - top >= 1) {
      ctx.save();
      rrPath(I[0], I[1], I[2] - I[0], I[3] - I[1], I[4]);
      ctx.clip();
      ctx.fillStyle = C.water;
      ctx.fillRect(I[0], top, I[2] - I[0], I[3] - top);
      ctx.fillStyle = C.water_top;
      ctx.fillRect(I[0], top, I[2] - I[0], 3);
      ctx.restore();
    }
    // 三色指示灯：第 3 段镜头里依次点亮
    for (var k = 0; k < B.dots.length; k++) {
      var on = n >= frameOf(s3.start_s + LAYOUT.timeline.dots_at[k]);
      circle(B.dots[k][0], B.dots[k][1], B.dot_r, on ? C.dot_on[k] : C.dot_off, null, 0);
    }
    rr(B.cap[0], B.cap[1], B.cap[2] - B.cap[0], B.cap[3] - B.cap[1], B.cap[4], C.icon_bg, C.bottle_line, 3);
    var lampOn = n >= s3.start_frame;
    circle(B.lamp[0], B.lamp[1], B.lamp[2], lampOn ? C.accent : C.dot_off, null, 0);
    if (lampOn) { circle(B.lamp[0], B.lamp[1], B.lamp[2] + 6, null, C.accent, 2); }
    ctx.restore();
  }

  function drawTitle(n) {
    var T = LAYOUT.title, C = LAYOUT.colors, s1 = D.shots[0];
    var e = ease(s1.ease_name, progress(n, frameOf(s1.start_s + LAYOUT.timeline.title_in_at), frameOf(s1.enter_s)));
    var dx = -(1 - e) * T.slide_px;
    if (dx <= -T.slide_px) { return; }
    text(COPY.eyebrow, T.x + dx, T.eyebrow_y, T.eyebrow_size, 700, C.accent, 'left');
    text(COPY.product, T.x + dx, T.title_y, T.title_size, 700, C.ink, 'left');
    text(COPY.subtitle, T.x + dx, T.subtitle_y, T.subtitle_size, 400, C.muted, 'left');
  }

  function drawCards(n) {
    var K = LAYOUT.cards, C = LAYOUT.colors, TL = LAYOUT.timeline;
    var s2 = D.shots[1], s4 = D.shots[3];
    var off = W - K.x + 4;
    for (var i = 0; i < K.ys.length; i++) {
      var pin = progress(n, frameOf(s2.start_s + TL.cards_in_at[i]), frameOf(s2.enter_s));
      if (pin <= 0) { continue; }
      var x = K.x + (1 - ease(s2.ease_name, pin)) * off;
      var pout = progress(n, frameOf(s4.start_s + TL.cards_out_at[i]), frameOf(TL.cards_out_s));
      if (pout >= 1) { continue; }
      x += ease('easeInCubic', pout) * off;
      if (x >= W) { continue; }
      var y = K.ys[i];
      rr(x, y, K.w, K.h, K.r, C.card_fill, C.card_line, 2);
      circle(x + K.icon_cx, y + K.h / 2, K.icon_r, C.icon_bg, C.accent, 2);
      drawIcon(i, x + K.icon_cx, y + K.h / 2);
      text('0' + (i + 1), x + K.index_x, y + K.index_y, K.index_size, 700, C.accent, 'right');
      text(COPY.cards[i].title, x + K.text_x, y + K.title_y, K.title_size, 700, C.ink, 'left');
      text(COPY.cards[i].desc, x + K.text_x, y + K.desc_y, K.desc_size, 400, C.muted, 'left');
    }
  }

  function drawRows(n) {
    var R = LAYOUT.rows, C = LAYOUT.colors, s4 = D.shots[3];
    var off = W - R.x + 4;
    for (var i = 0; i < D.specs.length; i++) {
      var sp = D.specs[i];
      var p = progress(n, sp.reveal_frame, frameOf(s4.enter_s));
      if (p <= 0) { continue; }
      var x = R.x + (1 - ease(s4.ease_name, p)) * off;
      if (x >= W) { continue; }
      var y = R.ys[i];
      ctx.fillStyle = C.accent;
      ctx.fillRect(x + R.bar[0], y + R.bar[1], R.bar[2], R.bar[3]);
      ctx.fillStyle = C.card_line;
      ctx.fillRect(x, y + R.divider_y, R.w, 2);
      text(sp.spec_key, x + R.key_x, y + R.text_y, R.key_size, 400, C.muted, 'left');
      text(sp.spec_value, x + R.value_x, y + R.text_y, R.value_size, 700, C.ink, 'right');
    }
  }

  function drawSlogan(n) {
    var S = LAYOUT.slogan, C = LAYOUT.colors, s5 = D.shots[4];
    var p = progress(n, frameOf(s5.start_s + LAYOUT.timeline.slogan_in_at), frameOf(s5.enter_s));
    if (p <= 0) { return; }
    ctx.font = '700 ' + S.size + 'px ' + FONT;
    var left = S.right_x - ctx.measureText(COPY.slogan).width;
    var x = S.right_x + (1 - ease(s5.ease_name, p)) * (W - left + 4);
    if (x - ctx.measureText(COPY.slogan).width >= W) { return; }
    text(COPY.slogan, x, S.y, S.size, 700, C.accent, 'right');
  }

  function drawPrice(n) {
    var P = LAYOUT.price, C = LAYOUT.colors, s5 = D.shots[4];
    var p = progress(n, s5.start_frame, frameOf(s5.enter_s));
    if (p <= 0) { return; }
    var y = P.box[1] + (1 - ease(s5.ease_name, p)) * P.rise_px;
    if (y >= H) { return; }
    rr(P.box[0], y, P.box[2] - P.box[0], P.box[3] - P.box[1], P.box[4], C.card_fill, C.card_line, 2);
    text(COPY.price_label, P.label_x, y + P.label_y, P.label_size, 400, C.muted, 'left');
    text(COPY.price, P.price_x, y + P.price_y, P.price_size, 700, C.amber, 'left');
    text(COPY.price_note, P.note_x, y + P.note_y, P.note_size, 400, C.muted, 'right');
  }

  // ---------- 整帧 ----------

  var lastTexts = [];

  function paint(n) {
    var si = shotIndexAt(n);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = 1;
    lastTexts = [];
    var g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, LAYOUT.bg[si][0]);
    g.addColorStop(1, LAYOUT.bg[si][1]);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
    drawBottle(n);
    drawTitle(n);
    drawRows(n);
    drawCards(n);
    drawSlogan(n);
    drawPrice(n);
  }

  // ---------- 播放器 ----------

  var frame = 0, playing = false, rafId = 0, t0 = 0, f0 = 0;

  function shotButtons() {
    return Array.prototype.slice.call(shotsBox.querySelectorAll('button'));
  }

  function buildShots() {
    D.shots.forEach(function (s, i) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'shot';
      b.setAttribute('data-shot', String(i + 1));
      // 宽度严格按镜头时长分配：每段占（容器宽度 − 4 个 4px 间隔）的 时长 / 10
      b.style.flexBasis = 'calc((100% - 16px) * ' + (s.end_s - s.start_s).toFixed(3) + ' / 10)';
      b.textContent = s.shot_id + ' ' + COPY.shot_names[i] + ' · ' + s.start_s.toFixed(1) + '–' + s.end_s.toFixed(1) + ' s';
      b.title = '跳到 ' + s.shot_id + ' 首帧（第 ' + s.start_frame + ' 帧）';
      b.addEventListener('click', function () { seek(s.start_frame); });
      shotsBox.appendChild(b);
    });
  }

  function updateUI() {
    var si = shotIndexAt(frame), s = D.shots[si];
    timeline.value = String(frame);
    readout.textContent = '帧 ' + frame + ' / ' + LAST + ' · ' + (frame / FPS).toFixed(2) + ' s · 镜头 ' +
      (si + 1) + '/' + D.shots.length + ' · ' + s.shot_id + ' ' + COPY.shot_names[si];
    shotButtons().forEach(function (b, i) { b.classList.toggle('on', i === si); });
    btnPlay.setAttribute('aria-pressed', playing ? 'true' : 'false');
    btnPause.setAttribute('aria-pressed', playing ? 'false' : 'true');
  }

  function setFrame(n) {
    frame = Math.min(LAST, Math.max(0, Math.floor(Number(n) + 1e-9 + 0.5)));
    if (!isFinite(frame)) { frame = 0; }
    paint(frame);
    updateUI();
  }

  function tick() {
    if (!playing) { return; }
    var f = f0 + Math.floor((performance.now() - t0) * FPS / 1000 + 1e-6);
    if (f >= LAST) {
      playing = false;
      setFrame(LAST);
      return;
    }
    if (f !== frame) { setFrame(f); }
    rafId = requestAnimationFrame(tick);
  }

  function play() {
    if (playing) { return; }
    if (frame >= LAST) { setFrame(0); }
    playing = true;
    f0 = frame;
    t0 = performance.now();
    updateUI();
    rafId = requestAnimationFrame(tick);
  }

  function pause() {
    if (!playing) { return; }
    playing = false;
    cancelAnimationFrame(rafId);
    updateUI();
  }

  function seek(n) {
    pause();
    setFrame(n);
  }

  // 合同点名的入口：按帧号确定地重画整帧（并停掉播放）。帧号钳制到 0..LAST。
  window.renderFrame = function (n) {
    seek(n);
    return frame;
  };

  window.Storyboard = {
    data: D,
    copy: COPY,
    layout: LAYOUT,
    currentFrame: function () { return frame; },
    isPlaying: function () { return playing; },
    shotIndexAt: shotIndexAt,
    textBoxes: function () { return lastTexts.slice(); }
  };

  btnPlay.addEventListener('click', play);
  btnPause.addEventListener('click', pause);
  timeline.addEventListener('input', function () { seek(Number(timeline.value)); });

  buildShots();
  setFrame(0);
  play();
})();
