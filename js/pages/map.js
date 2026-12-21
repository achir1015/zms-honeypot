/* 威脅地圖：自己蜜罐的攻擊來源動畫（點陣世界地圖），以及各大資安廠商的即時網路威脅地圖。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform;
  const UI = global.UI;
  const App = global.App;

  const Page = {
    async render(main) {
      const HI = global.HoneyInfo || { SRC: {}, SVC: {}, TACTIC: {} };
      const canSee = !P.desktop || P.can('HONEY', 1);
      if (canSee) {
        const src = h('select', {}, h('option', { value: '' }, '全部來源'), Object.entries(HI.SRC).map(([k, t]) => h('option', { value: k }, t)));
        const replay = h('input', { type: 'checkbox', checked: true });
        const cv = h('canvas', { class: 'wmap', id: 'worldMap' });
        const feed = h('div', { class: 'feed' });
        const legend = h('div', { class: 'legend' }, Object.entries(global.WorldMap.SVC_COLOR).map(([k, c]) => h('span', {}, h('i', { style: { background: c } }), HI.SVC[k] || k)));
        const cnt = h('div', { class: 'map-cnt' });
        main.append(h('div', { class: 'card mapcard' }, h('div', { class: 'row-flex' }, h('h2', { class: 'grow' }, '🌍 我的蜜罐攻擊地圖'), src, h('label', { class: 'small' }, replay, ' 沒有新攻擊時，重播過去的紀錄'),
          h('button', { class: 'small', onclick: () => P.api('native', { what: 'fullscreen', on: !document.fullscreenElement }).catch(() => (document.fullscreenElement ? document.exitFullscreen() : cv.parentElement.requestFullscreen && cv.parentElement.requestFullscreen())) }, '⛶ 全螢幕')),
        h('div', { class: 'mapwrap' }, cv, cnt, legend, feed),
        h('p', { class: 'hint small' }, '紅點是攻擊來源（越大越多），綠點是你的蜜罐。「模擬」「範例」是教學用的虛擬位址；匯入真的 Cowrie／T-Pot 紀錄並查詢國家後，就會顯示真實來源。')));
        const map = global.WorldMap.create(cv);
        let last = 0, pool = [], idle = 0, stats = null;
        const addFeed = (e) => {
          feed.prepend(h('div', { class: 'fd' }, h('i', { style: { background: map.colors[e.service] || '#ff5d73' } }), h('b', {}, (e.country || e.src_ip).replace(/（.*）/, '')), ' → ', HI.SVC[e.service] || e.service, e.tactic ? h('small', {}, ' ' + e.tactic) : null));
          while (feed.children.length > 9) feed.lastChild.remove();
        };
        const refresh = async () => {
          stats = await P.get('honey_stats', { source: src.value }).catch(() => null);
          if (!stats) return;
          map.setCountries(stats.countries);
          cnt.innerHTML = '';
          cnt.append(h('div', {}, h('b', {}, stats.total.n), h('small', {}, '事件')), h('div', {}, h('b', {}, stats.countries.length), h('small', {}, '國家')), h('div', {}, h('b', {}, stats.total.ips), h('small', {}, '來源 IP')));
          pool = (await P.get('honey_events', { limit: 400, source: src.value }).catch(() => [])).filter((e) => e.lat || e.lon);
          last = Math.max(last, ...pool.map((e) => e.id), 0);
        };
        await refresh();
        if (!stats || !stats.total.n) main.querySelector('.mapcard').append(h('div', { class: 'warnbox' }, '還沒有蜜罐紀錄可以畫。', h('button', { class: 'small', onclick: () => App.go('honey', { sub: 'sim' }) }, '🎯 去模擬攻擊'),
          !P.desktop ? h('button', { class: 'small', onclick: async () => { await P.api('demo_events'); App.go('map'); } }, '📦 載入範例攻擊資料') : null));
        src.onchange = () => { last = 0; refresh(); };
        let k = 0;
        this._t = setInterval(async () => {
          if (!cv.isConnected) return this.leave();
          const list = await P.get('honey_events', { limit: 60, source: src.value, since: last }).catch(() => []);
          if (list.length) {
            idle = 0;
            last = Math.max(last, ...list.map((e) => e.id));
            list.slice(0, 40).reverse().forEach((e, i) => setTimeout(() => { map.fire(e); if (e.kind !== 'connect') addFeed(e); }, i * 120));
            if (++k % 4 === 0) refresh();
          } else if (replay.checked && pool.length && ++idle > 1) {
            for (let i = 0; i < 2; i++) { const e = pool[Math.floor(Math.random() * pool.length)]; map.fire(e); if (Math.random() < 0.5) addFeed(e); }
          }
        }, 1400);
      }
      const maps = await P.get('threat_maps');
      const groups = {};
      maps.forEach((m) => (groups[m.group] = groups[m.group] || []).push(m));
      const open = (u, t) => (P.desktop ? P.api('native', { what: 'open_window', url: u, title: t }).catch(() => P.openUrl(u)) : P.openUrl(u));
      main.append(h('div', { class: 'card' }, h('h2', {}, '🛰 各大資安廠商的即時網路威脅地圖'),
        h('p', { class: 'hint' }, '這些是資安廠商用全球感測器與蜜罐網路畫出來的「現在正在發生」的攻擊，免費公開。電腦版會在程式裡開一個新視窗。'),
        Object.entries(groups).map(([g, list]) => h('div', {}, h('h3', {}, g), h('div', { class: 'tmaps' }, list.map((m) => h('div', { class: 'tmap' }, h('b', {}, m.name), h('p', { class: 'small' }, m.desc), h('div', { class: 'small muted mono' }, m.url),
          h('div', { class: 'acts' }, h('button', { class: 'small primary', onclick: () => open(m.url, m.name) }, '🌐 開啟地圖'), m.url2 ? h('button', { class: 'small', onclick: () => open(m.url2, m.name + '（簡體中文）') }, '中文介面') : null))))))));
    },
    leave() { clearInterval(this._t); this._t = 0; },
  };
  App.register('map', Page);
})(window);
