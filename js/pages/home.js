/* 首頁：總覽數字、快速動作、電腦健康分數、磁碟空間、安全提醒。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform;
  const UI = global.UI;
  const App = global.App;

  const Page = {
    async render(main) {
      this.main = main;
      main.append(h('div', { class: 'hero hp-hero' },
        h('div', { class: 'hp-hero-t' }, h('img', { src: 'icons/icon-192.png', alt: '' }), h('div', {},
          h('h1', {}, '資料助秘蜜罐觀測'),
          h('p', {}, '釋放磁碟空間、移除程式與殘留、掃毒、常駐偵測駭客，並在「隔離環境」建立蜜罐，看清楚駭客怎麼攻擊。'))),
        App.practice ? h('div', { class: 'okbox' }, '🧪 練習模式：所有動作都在虛擬電腦裡，可以放心亂按。') : null));
      if (!P.desktop) return this.web(main);
      const kp = h('div', { class: 'kpis', id: 'homeKpis' });
      main.append(kp);
      const quick = h('div', { class: 'quick-grid', id: 'homeQuick' });
      const Q = [
        ['clean', '🧹', '一鍵釋放空間', '清暫存、快取、資源回收筒', 'CLEAN', { sub: 'quick' }],
        ['clean', '📊', '誰佔了空間', '資料夾大小、大檔案、重複檔', 'CLEAN', { sub: 'space' }],
        ['apps', '🗑️', '移除程式', '解除安裝並清掉殘留', 'APPS'],
        ['antivirus', '🦠', '快速掃毒', '下載、桌面、暫存、開機資料夾', 'SCAN', { quick: true }],
        ['guard', '🛡️', '常駐偵測', '開機項目、後門、hosts、防毒', 'GUARD'],
        ['honey', '🍯', '蜜罐實驗室', '在隔離環境看駭客怎麼攻擊', 'HONEY'],
        ['map', '🌍', '威脅地圖', '攻擊來源動畫與各大廠商地圖', null],
        ['learn', '📚', '各平台教學', 'Windows／Mac／手機怎麼釋放空間', null],
      ];
      Q.forEach(([p, ic, t, s, f, arg]) => { if (!f || P.can(f, 1)) quick.append(h('button', { class: 'qbtn', 'data-q': p + (arg && arg.sub ? '-' + arg.sub : ''), onclick: () => App.go(p, arg) }, h('span', { class: 'ic' }, ic), h('b', {}, t), h('small', {}, s))); });
      main.append(h('div', { class: 'card' }, h('h2', {}, '快速開始'), quick));
      const grid = h('div', { class: 'grid2' });
      const hc = h('div', { class: 'card', id: 'homeHealth' }, h('h2', {}, '電腦健康檢查'), h('p', { class: 'muted' }, '檢查防毒、防火牆、遠端桌面、SMBv1、開放的連接埠、開機項目、磁碟剩餘空間。'),
        h('div', { class: 'acts' }, P.can('GUARD', 1) ? h('button', { class: 'primary', id: 'btnHealth', onclick: () => this.health(hc) }, '🩺 開始檢查') : h('span', { class: 'muted' }, '需要「常駐偵測」權限')));
      const dc = h('div', { class: 'card', id: 'homeDrives' }, h('h2', {}, App.practice ? '虛擬電腦的磁碟' : '磁碟空間'));
      grid.append(hc, dc);
      main.append(grid);
      main.append(h('div', { class: 'card note' }, h('h2', {}, '🔐 安全提醒（蜜罐一定要隔離）'),
        h('ul', {}, h('li', {}, '千萬不要把蜜罐直接暴露在家庭或公司的主內網，也不要在路由器開 DMZ 指向蜜罐。'),
          h('li', {}, '本程式的蜜罐只能聽「本機（127.0.0.1）」或「虛擬機隔離網路卡」，不能聽 0.0.0.0。'),
          h('li', {}, '想讓網路上真的駭客來打：用雲端 VPS（AWS、GCP、Linode）架 T-Pot，並把真正的管理埠只開放給自己的 IP。'),
          h('li', {}, '先在「完全隔離的虛擬機網路」裡自己模擬攻擊，最安全也最容易上手。'))));
      this.kpis(kp);
      if (P.can('CLEAN', 1)) this.drives(dc); else dc.append(h('p', { class: 'muted' }, '需要「釋放空間」權限'));
    },

    async kpis(box) {
      try {
        const s = await P.get('stats');
        const k = (ic, v, t, go) => h('div', { class: 'kpi' + (go ? ' link' : ''), onclick: go ? () => App.go(go) : null }, h('b', {}, ic + ' ' + v), h('small', {}, t));
        box.append(
          k('🧹', F.size(App.practice ? s.freed_practice : s.freed), App.practice ? '練習時釋放的空間' : '已經幫你釋放的空間', 'clean'),
          k('🗑️', s.apps_removed, '移除的程式', 'apps'),
          k('🦠', s.threats + '／' + s.scans, '發現威脅／掃描次數', 'antivirus'),
          k(s.alerts_danger ? '🚨' : '🛡️', s.alerts_open, s.guard ? '未處理的警示（常駐偵測中）' : '未處理的警示（常駐偵測已關閉）', 'guard'),
          k('🍯', s.honey_today + '／' + s.honey_count, (s.honey && s.honey.running ? '蜜罐執行中・' : '') + '今天／全部蜜罐事件', 'honey'));
      } catch (e) { box.append(h('p', { class: 'muted' }, e.message)); }
    },

    async drives(card) {
      try {
        const r = await P.get('drives', { practice: App.practice ? 1 : '' });
        card.append(h('div', { class: 'drives' }, r.drives.map((d) => {
          const pct = Math.round((d.used * 100) / Math.max(1, d.total));
          return h('div', { class: 'drv' }, h('div', { class: 'row-flex' }, h('b', { class: 'grow' }, '💽 ' + d.path + ' ' + (d.label || '')), h('span', { class: pct >= 90 ? 'bad-t' : 'muted' }, '剩 ' + F.size(d.free) + '／' + F.size(d.total))),
            App.bar(d.used, d.total, pct >= 90 ? 'bad' : pct >= 80 ? 'warn' : ''));
        })), h('div', { class: 'acts' }, h('button', { onclick: () => App.go('clean', { sub: 'quick' }) }, '🧹 釋放空間')));
      } catch (e) { card.append(h('p', { class: 'muted' }, e.message)); }
    },

    async health(card) {
      const box = h('div');
      UI.$$('.health-res', card).forEach((x) => x.remove());
      card.append(box);
      try {
        const r = await App.task('health', App.body(), { box, title: '健康檢查中…' });
        const icon = { ok: '✅', warn: '⚠️', bad: '❌' };
        box.className = 'health-res';
        box.append(h('div', { class: 'score ' + (r.score >= 85 ? 'ok' : r.score >= 60 ? 'warn' : 'bad') }, h('b', {}, r.score), h('span', {}, '分')),
          h('table', { class: 'grid small' }, r.items.map((i) => h('tr', { class: i.state === 'bad' ? 'bad' : '' }, h('td', {}, icon[i.state] || '・'), h('td', {}, h('b', {}, i.title)), h('td', {}, i.detail),
            h('td', {}, i.fix && i.state !== 'ok' && P.desktop ? h('button', { class: 'small', onclick: () => P.api('win_tool', { name: i.fix }).catch(App.err) }, '開啟設定') : null)))));
      } catch (e) { box.append(h('p', { class: 'err-msg' }, e.message)); }
    },

    /** 線上版／手機版首頁 */
    web(main) {
      const q = h('div', { class: 'quick-grid' },
        [['honey', '🍯', '蜜罐實驗室（模擬）', '在瀏覽器裡模擬駭客攻擊，看他們怎麼猜密碼、下什麼指令'], ['map', '🌍', '威脅地圖', '攻擊來源動畫，與 Kaspersky、Check Point 等即時地圖'],
          ['learn', '📚', '各平台教學', 'Windows、Mac、iPhone、Android 怎麼釋放空間、移除 App、掃毒'], ['honey', '📥', '分析 Cowrie 紀錄', '把虛擬機裡蜜罐的 cowrie.json 拖進來就能看統計', { sub: 'import' }]]
          .map(([p, ic, t, s, arg]) => h('button', { class: 'qbtn', onclick: () => App.go(p, arg) }, h('span', { class: 'ic' }, ic), h('b', {}, t), h('small', {}, s))));
      main.append(h('div', { class: 'card' }, h('h2', {}, P.mobileApp ? '手機版可以做的事' : '線上版可以做的事'), q),
        h('div', { class: 'card note' }, h('h2', {}, '💻 想真的清理電腦、移除程式、掃毒、常駐偵測？'),
          h('p', {}, '這些功能要動到電腦本身，請下載電腦版（Windows 11、macOS）。電腦版也能在本機或虛擬機隔離網路開真的蜜罐。'),
          h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: () => P.openUrl('https://github.com/achir1015/zms-honeypot/releases/latest') }, '⬇ 下載電腦版'))));
    },
  };
  App.register('home', Page);
})(window);
