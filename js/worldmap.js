/**
 * 點陣世界地圖：手繪簡化的大陸輪廓（經緯度多邊形）→ 等距圓柱投影的點陣，
 * 攻擊來源國家亮點、飛向「你的蜜罐（台灣）」的弧線動畫。不需要任何地圖資料或網路。
 */
(function (global) {
  'use strict';
  const LAND = [
    // 北美洲
    [[-168, 66], [-162, 70], [-140, 70], [-128, 71], [-110, 73], [-95, 72], [-82, 73], [-70, 67], [-62, 60], [-55, 52], [-66, 45], [-70, 42], [-76, 38], [-76, 35], [-81, 31], [-80, 25], [-82, 27], [-85, 30], [-90, 29], [-97, 27], [-97, 22], [-94, 18], [-88, 15], [-83, 9], [-79, 8], [-83, 8], [-86, 12], [-92, 15], [-105, 20], [-110, 24], [-112, 30], [-117, 32], [-121, 36], [-124, 41], [-124, 47], [-130, 54], [-137, 58], [-146, 60], [-152, 58], [-158, 56], [-165, 54], [-160, 59], [-166, 62]],
    // 格陵蘭、冰島、古巴
    [[-73, 78], [-60, 82], [-30, 83], [-20, 80], [-20, 72], [-30, 68], [-42, 60], [-50, 64], [-55, 70], [-66, 76]],
    [[-24, 65.5], [-14, 66.5], [-13.5, 64], [-22, 63.3]],
    [[-85, 22], [-77, 20], [-74, 20], [-80, 23]],
    // 南美洲
    [[-79, 9], [-72, 12], [-62, 11], [-52, 5], [-50, 0], [-44, -2], [-35, -6], [-38, -13], [-40, -21], [-48, -26], [-53, -33], [-58, -38], [-62, -41], [-65, -46], [-68, -51], [-72, -54], [-75, -48], [-73, -40], [-71, -30], [-70, -18], [-76, -14], [-81, -6], [-80, -1], [-77, 4]],
    // 歐亞大陸
    [[-10, 36], [-9, 43], [-2, 44], [-4, 48], [2, 51], [8, 54], [10, 58], [5, 62], [14, 67], [22, 70], [30, 71], [42, 67], [55, 69], [68, 73], [80, 73], [100, 77], [112, 74], [130, 72], [142, 72], [160, 70], [170, 70], [180, 66], [178, 62], [163, 60], [160, 54], [156, 51], [155, 57], [142, 59], [136, 54], [140, 48], [132, 43], [129, 40], [129, 35], [126, 34.5], [126, 38], [122, 40], [121, 37], [119, 34], [122, 31], [120, 26], [116, 23], [110, 21], [108, 18], [106, 16], [109, 12], [105, 9], [103, 10], [100, 13], [100, 8], [103, 2], [100, 4], [98, 9], [98, 16], [94, 16], [92, 22], [88, 22], [86, 20], [80, 15], [78, 8], [76, 10], [73, 17], [72, 22], [67, 25], [62, 25], [57, 26], [56, 24], [59, 22], [55, 17], [48, 13], [43, 13], [39, 21], [35, 28], [34, 31], [36, 36], [30, 37], [27, 37], [26, 40], [23, 40], [22, 37], [19, 40], [19, 42], [13, 45], [16, 41], [18, 40], [12, 38], [10, 44], [7, 44], [3, 43], [-1, 38], [-6, 36]],
    // 英國、愛爾蘭、日本、台灣、菲律賓
    [[-5, 50], [1, 51], [2, 53], [-1, 55], [-2, 58], [-5, 59], [-6, 56], [-5, 54], [-3, 53], [-5, 52]],
    [[-10, 52], [-6, 52], [-6, 55], [-8, 55.3], [-10, 54]],
    [[130, 31], [131, 34], [135, 34], [140, 35], [141, 38], [142, 42], [145, 44], [141, 45.5], [140, 41], [139, 38], [136, 36], [132, 35]],
    [[120.1, 23], [121, 25.3], [122, 25], [121, 21.9]],
    [[120, 18.5], [122, 18.5], [124, 13], [126, 8], [125, 6], [122, 7], [121, 12], [120, 15]],
    // 非洲、馬達加斯加
    [[-17, 21], [-16, 28], [-10, 30], [-6, 36], [3, 37], [10, 37], [11, 33], [20, 31], [25, 32], [32, 31], [35, 28], [39, 21], [43, 12], [51, 12], [51, 10], [45, 2], [40, -3], [39, -8], [40, -15], [35, -23], [33, -27], [27, -34], [20, -35], [18, -32], [15, -26], [12, -17], [13, -12], [12, -5], [9, -1], [9, 4], [4, 6], [-4, 5], [-8, 4], [-13, 8], [-17, 13]],
    [[44, -25], [47, -25], [50, -15], [49, -12], [44, -16]],
    // 印尼、新幾內亞、澳洲、紐西蘭
    [[95, 5.5], [98, 4], [104, -1], [106, -6], [103, -5], [100, -1], [96, 3]],
    [[109, 2], [114, 4], [117, 7], [119, 5], [118, 1], [116, -4], [111, -3], [109, -1]],
    [[106, -6], [114, -7], [114, -8.6], [106, -7.6]],
    [[131, -1], [138, -2], [146, -6], [150, -10], [143, -9], [138, -8], [134, -4]],
    [[114, -22], [114, -34], [118, -35], [124, -33], [131, -31], [138, -35], [141, -38], [147, -39], [150, -37], [153, -31], [153, -25], [146, -19], [143, -11], [141, -13], [136, -12], [132, -11], [129, -15], [122, -18]],
    [[172, -34], [178, -38], [175, -41.5], [171, -44], [167, -46], [170, -41]],
  ];
  const HOME = { lat: 25.03, lon: 121.56, name: '你的蜜罐（台灣）' };
  const SVC_COLOR = { ssh: '#ff5d73', telnet: '#ffb020', http: '#3fb6ff', ftp: '#b685ff', rdp: '#ff7ad9', mysql: '#3ddc97' };

  function inside(x, y, poly) {
    let c = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const [xi, yi] = poly[i], [xj, yj] = poly[j];
      if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
    }
    return c;
  }
  let DOTS = null;
  function dots(step) {
    if (DOTS && DOTS.step === step) return DOTS.list;
    const list = [];
    for (let lat = 80; lat >= -56; lat -= step) {
      for (let lon = -170; lon <= 180; lon += step) {
        if (LAND.some((p) => inside(lon, lat, p))) list.push([lon, lat]);
      }
    }
    DOTS = { step, list };
    return list;
  }

  /** 建立地圖：WorldMap.create(canvas, { dark }) → { setCountries, fire, destroy } */
  function create(canvas, opts = {}) {
    const ctx = canvas.getContext('2d');
    let W = 0, H = 0, dpr = 1, countries = [], arcs = [], alive = true, labels = opts.labels !== false;
    const LAT0 = 82, LAT1 = -58;
    const proj = (lon, lat) => [((lon + 170) / 350) * W, ((LAT0 - lat) / (LAT0 - LAT1)) * H];
    const land = dots(2);
    let base = null;
    function resize() {
      const r = canvas.getBoundingClientRect();
      dpr = global.devicePixelRatio || 1;
      W = Math.max(300, r.width); H = W * 0.47;
      canvas.style.height = H + 'px';
      canvas.width = W * dpr; canvas.height = H * dpr;
      base = document.createElement('canvas');
      base.width = canvas.width; base.height = canvas.height;
      const b = base.getContext('2d');
      b.scale(dpr, dpr);
      const g = b.createLinearGradient(0, 0, 0, H);
      g.addColorStop(0, '#07152b'); g.addColorStop(1, '#0b2440');
      b.fillStyle = g; b.fillRect(0, 0, W, H);
      const rad = Math.max(1, W / 700);
      b.fillStyle = 'rgba(80,170,200,.42)';
      for (const [lon, lat] of land) { const [x, y] = proj(lon, lat); b.beginPath(); b.arc(x, y, rad, 0, 6.29); b.fill(); }
    }
    function arcPoint(a, t) {
      const [x0, y0] = a.p0, [x1, y1] = a.p1;
      const mx = (x0 + x1) / 2, my = (y0 + y1) / 2 - Math.hypot(x1 - x0, y1 - y0) * 0.35;
      const u = 1 - t;
      return [u * u * x0 + 2 * u * t * mx + t * t * x1, u * u * y0 + 2 * u * t * my + t * t * y1];
    }
    function draw(now) {
      if (!alive) return;
      if (!canvas.isConnected) { alive = false; global.removeEventListener('resize', resize); return; }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (base) ctx.drawImage(base, 0, 0, W, H);
      const maxN = Math.max(1, ...countries.map((c) => c.n));
      for (const c of countries) {
        if (!c.lat && !c.lon) continue;
        const [x, y] = proj(c.lon, c.lat);
        const r = 2.5 + 9 * Math.sqrt(c.n / maxN);
        const pulse = 0.5 + 0.5 * Math.sin(now / 500 + x);
        ctx.fillStyle = 'rgba(255,93,115,' + (0.18 + 0.15 * pulse) + ')';
        ctx.beginPath(); ctx.arc(x, y, r * 1.8, 0, 6.29); ctx.fill();
        ctx.fillStyle = '#ff5d73';
        ctx.beginPath(); ctx.arc(x, y, Math.max(2, r * 0.45), 0, 6.29); ctx.fill();
        if (labels && c.n / maxN > 0.12 && W > 520) {
          ctx.fillStyle = 'rgba(230,240,255,.85)'; ctx.font = '11px "Microsoft JhengHei", sans-serif';
          ctx.fillText(String(c.country || c.cc).replace(/（.*）/, '') + ' ' + c.n, x + r + 2, y + 4);
        }
      }
      const [hx, hy] = proj(HOME.lon, HOME.lat);
      const hp = (now / 1200) % 1;
      ctx.strokeStyle = 'rgba(61,220,151,' + (1 - hp) + ')'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(hx, hy, 4 + hp * 22, 0, 6.29); ctx.stroke();
      ctx.fillStyle = '#3ddc97'; ctx.beginPath(); ctx.arc(hx, hy, 4.5, 0, 6.29); ctx.fill();
      if (labels) { ctx.fillStyle = '#bff5dc'; ctx.font = 'bold 12px "Microsoft JhengHei", sans-serif'; ctx.fillText('🍯 ' + HOME.name, hx + 8, hy + 16); }
      arcs = arcs.filter((a) => now - a.t0 < a.dur + 900);
      for (const a of arcs) {
        const t = Math.min(1, (now - a.t0) / a.dur);
        ctx.strokeStyle = a.color; ctx.globalAlpha = t < 1 ? 0.9 : Math.max(0, 1 - (now - a.t0 - a.dur) / 900); ctx.lineWidth = 1.6;
        ctx.beginPath();
        const t0 = Math.max(0, t - 0.35);
        for (let k = 0; k <= 16; k++) { const [x, y] = arcPoint(a, t0 + ((t - t0) * k) / 16); if (k) ctx.lineTo(x, y); else ctx.moveTo(x, y); }
        ctx.stroke();
        const [x, y] = arcPoint(a, t);
        ctx.fillStyle = a.color; ctx.beginPath(); ctx.arc(x, y, t < 1 ? 2.6 : 2.6 + (now - a.t0 - a.dur) / 60, 0, 6.29); ctx.fill();
        ctx.globalAlpha = 1;
      }
      requestAnimationFrame(draw);
    }
    resize();
    global.addEventListener('resize', resize);
    requestAnimationFrame(draw);
    return {
      setCountries(list) { countries = (list || []).filter((c) => c.lat || c.lon); },
      /** 一筆攻擊事件：從來源國家飛到蜜罐 */
      fire(e) {
        if (!e || (!e.lat && !e.lon)) return;
        if (arcs.length > 120) return;
        arcs.push({ p0: proj(Number(e.lon), Number(e.lat)), p1: proj(HOME.lon, HOME.lat), t0: performance.now() + Math.random() * 300, dur: 1300 + Math.random() * 700, color: SVC_COLOR[e.service] || '#ff5d73' });
      },
      destroy() { alive = false; global.removeEventListener('resize', resize); },
      colors: SVC_COLOR,
    };
  }
  global.WorldMap = { create, SVC_COLOR, HOME };
})(window);
