/* 常駐偵測：開關與檢查項目、警示清單（處理／標記已處理）、練習：模擬駭客事件、登入失敗紀錄。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform;
  const UI = global.UI;
  const App = global.App;
  const LV = { danger: ['🚨', '危險'], warn: ['⚠️', '注意'], info: ['ℹ️', '資訊'] };
  const KIND = { startup: '開機項目', task: '排程工作', port: '開放連接埠', conn: '可疑連線', hosts: 'hosts 檔', defender: '防毒狀態', download: '新下載檔案', honeypot: '蜜罐', firewall: '防火牆' };
  const dt = (v) => { const m = /Date\((\d+)/.exec(String(v)); return m ? new Date(+m[1]).toLocaleString('zh-TW') : String(v || ''); };
  const OPTS = () => [['guard_startup', '🚀 開機自動執行項目、排程工作', '木馬最常用的「常駐」方法'], ['guard_network', '📡 開放的連接埠、可疑的對外連線', '後門在等駭客連進來、木馬連回駭客主機（4444、6667…）'],
    ['guard_hosts', '📝 hosts 檔', '被竄改會把銀行網址導到假網站'], ['guard_defender', P.mac ? '🛡️ 防毒與防火牆狀態' : '🛡️ Defender 即時保護、防火牆', P.mac ? 'macOS 由 XProtect 自動防毒；健康檢查會看防火牆、Gatekeeper' : '病毒常先關掉防毒'],
    ['guard_downloads', '⬇️ 新下載的檔案', '自動掃描下載資料夾的新檔案（偽裝副檔名、病毒）'], ['guard_honeypot', '🍯 蜜罐有人連線', '有人碰蜜罐就提醒（本來就不該有人連）']];

  const Page = {
    async render(main, arg) {
      this._arg = arg || {};
      const tabs = [['alerts', '🚨 警示'], ['setting', '⚙️ 偵測設定'], ['hack', '🧪 模擬駭客事件']].concat(P.mac ? [] : [['logons', '🔑 登入失敗紀錄']]);
      await App.subtabs(this, main, tabs, this._arg.sub || 'alerts');
    },
    leave() { if (this._off) this._off(); },
    stopTimers() { if (this._off) this._off(); },

    async alerts(body) {
      const st = await P.get('guard_status');
      const head = App.card(body, null, h('div', { class: 'row-flex' },
        h('div', { class: 'guard-led ' + (st.running ? 'on' : '') }), h('div', { class: 'grow' }, h('b', {}, st.running ? '常駐偵測中' : '常駐偵測已關閉'), h('div', { class: 'small muted' }, st.msg || '')),
        h('button', { id: 'btnGuardCheck', onclick: () => this.checkNow(listBox) }, '🔍 立即檢查'),
        st.can_edit ? h('button', { class: st.running ? '' : 'primary', onclick: async () => { try { await P.api('guard_set', { guard_on: !st.running }); UI.toast(st.running ? '已關閉常駐偵測' : '已開啟常駐偵測', 'ok'); this.show('alerts'); } catch (e) { App.err(e); } } }, st.running ? '⏸ 關閉' : '▶ 開啟常駐偵測') : null));
      const only = h('input', { type: 'checkbox', checked: true });
      const listBox = h('div');
      App.card(body, '警示', h('div', { class: 'row-flex' }, h('label', { class: 'small grow' }, only, ' 只看還沒處理的'),
        st.can_edit ? h('button', { class: 'small', onclick: async () => { const ids = (this._rows || []).filter((r) => !r.ack).map((r) => r.id); if (!ids.length) return; if (await UI.confirm('把 ' + ids.length + ' 筆警示都標記為已處理？', '全部標記')) { await P.api('alert_ack', { ids, note: '全部標記已處理' }).catch(App.err); this.paint(listBox, only); } } }, '✔ 全部標記已處理') : null,
        st.can_edit ? h('button', { class: 'small', title: '把目前的開機項目、連接埠、hosts 當成正常的狀態，之後只提醒新的變化', onclick: async () => { if (await UI.confirm('重新記錄「正常狀態」？之後只會提醒和現在不一樣的地方。', '重新記錄')) { await P.api('guard_rebaseline', App.body()).catch(App.err); UI.toast('已重新記錄，下一次檢查會建立新的基準', 'ok'); } } }, '📌 重新記錄正常狀態') : null), listBox);
      only.onchange = () => this.paint(listBox, only);
      await this.paint(listBox, only);
      const fn = () => { if (listBox.isConnected) this.paint(listBox, only); };
      App.alertListeners.add(fn);
      this._off = () => App.alertListeners.delete(fn);
      return head;
    },
    async paint(box, only) {
      const rows = await P.get('alerts', { limit: 300, open: only.checked ? 1 : '' });
      this._rows = rows;
      box.innerHTML = '';
      if (!rows.length) { box.append(h('div', { class: 'okbox' }, '👍 沒有' + (only.checked ? '未處理的' : '') + '警示')); return; }
      const can = P.can('GUARD', 2);
      box.append(rows.map((a) => h('div', { class: 'alert ' + a.level + (a.ack ? ' ack' : '') },
        h('div', { class: 'row-flex' }, h('span', { class: 'al-ic' }, (LV[a.level] || LV.info)[0]), h('div', { class: 'grow' }, h('b', {}, a.title), a.practice ? h('span', { class: 'pill' }, '練習') : null, h('span', { class: 'pill' }, KIND[a.kind] || a.kind),
          h('div', { class: 'small muted' }, a.at + (a.ack ? '　已處理（' + (a.ack_by || '') + '）' + (a.note ? '：' + a.note : '') : ''))),
        !a.ack && can && (a.kind === 'startup' || a.kind === 'download') ? h('button', { class: 'small danger', onclick: () => this.act(a, box, only) }, a.kind === 'startup' ? '⛔ 停用這個開機項目' : '🔒 隔離這個檔案') : null,
        !a.ack && can ? h('button', { class: 'small', onclick: async () => { const note = await UI.prompt('處理說明（例如：是我自己裝的軟體、已確認安全）', '確認安全', '標記已處理'); if (note === null) return; await P.api('alert_ack', { ids: [a.id], note }).catch(App.err); this.paint(box, only); } }, '✔ 已處理') : null),
        a.detail ? h('pre', { class: 'al-detail' }, a.detail) : null)));
    },
    async act(a, box, only) {
      if (!(await UI.confirm(a.kind === 'startup' ? '停用這個開機自動執行項目？（會先備份，可以手動加回去）' : '把這個檔案關進隔離區？（可以從掃毒中心還原）', '確定'))) return;
      try { const r = await P.api('alert_act', { id: a.id }); UI.toast(r.how, r.ok ? 'ok' : 'err'); this.paint(box, only); } catch (e) { App.err(e); }
    },
    async checkNow(box) {
      try {
        const r = await App.task('guard_check', App.body(), { title: '檢查開機項目、連接埠、hosts、防毒、新下載…' });
        UI.toast(r.new ? '發現 ' + r.new + ' 個新的變化' : '沒有發現新的變化 👍', r.new ? '' : 'ok');
        if (box) this.paint(box, { checked: true });
      } catch (e) { App.err(e); }
    },

    async setting(body) {
      const st = await P.get('guard_status');
      const o = Object.assign({}, st.options);
      const dis = !st.can_edit;
      const sw = (k) => h('input', { type: 'checkbox', checked: !!o[k], disabled: dis, onchange: (e) => { o[k] = e.target.checked; } });
      const iv = h('input', { type: 'number', min: 5, max: 600, value: o.guard_interval || 20, disabled: dis, style: { width: '80px' }, onchange: (e) => { o.guard_interval = +e.target.value; } });
      App.card(body, '常駐偵測設定',
        h('label', { class: 'row-flex big-sw' }, sw('guard_on'), h('b', {}, '開啟常駐偵測（程式開著就在背景檢查）')),
        h('label', { class: 'row-flex' }, '每隔 ', iv, ' 秒檢查一次'),
        h('h3', {}, '要檢查的項目'), h('div', { class: 'opts' }, OPTS().map(([k, t, d]) => h('label', { class: 'row-flex' }, sw(k), h('span', {}, h('b', {}, t), h('div', { class: 'small muted' }, d))))),
        h('h3', {}, '開機自動啟動'), h('label', { class: 'row-flex' }, sw('autorun'), h('span', {}, h('b', {}, P.mac ? '登入 Mac 後自動啟動蜜罐觀測（在背景常駐偵測）' : '登入 Windows 後自動啟動蜜罐觀測（縮小到工作列，在背景常駐偵測）'), h('div', { class: 'small muted' }, '關閉視窗就會停止所有偵測與蜜罐；要一直保護就打開這個。'))),
        st.can_edit ? h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { try { await P.api('guard_set', o); UI.toast('已儲存', 'ok'); } catch (e) { App.err(e); } } }, '儲存')) : h('p', { class: 'muted' }, '需要「常駐偵測」的維護權限才能修改'));
      App.card(body, '常駐偵測在看什麼？', h('ul', { class: 'small' },
        h('li', {}, '第一次檢查時，把目前的狀態記成「正常」；之後只要有新的開機項目、新開的連接埠、hosts 被改、Defender 被關、下載資料夾出現新程式，就跳出警示。'),
        h('li', {}, '連到駭客常用的連接埠（4444 Metasploit、6667 IRC 殭屍網路、1337、31337…）會列為危險。'),
        h('li', {}, '這是「行為觀察」：不是取代防毒軟體，而是讓你看得到電腦哪裡變了。')));
    },

    async hack(body) {
      const list = await P.get('hack_list');
      const out = h('div');
      App.card(body, '🧪 模擬駭客事件（只在虛擬電腦裡發生）',
        h('p', { class: 'hint' }, '每按一個按鈕，就在練習用的虛擬電腦製造一個「駭客會做的事」，然後立刻檢查。看看常駐偵測抓不抓得到、警示會怎麼說。真的電腦完全不會被改動。'),
        P.state && !P.state.sandbox ? h('div', { class: 'warnbox' }, '還沒有虛擬電腦：請先到「系統 → 虛擬範例」一鍵建立。') : null,
        h('div', { class: 'quick-grid' }, list.map((e) => h('button', { class: 'qbtn', 'data-hack': e.id, onclick: async (ev) => {
          const b = ev.currentTarget; b.disabled = true;
          try { const r = await P.api('hack', { id: e.id }); out.prepend(h('div', { class: r.new ? 'warnbox' : 'okbox' }, (r.new ? '🚨 常駐偵測抓到了 ' + r.new + ' 筆警示：' : '這個事件沒有產生新警示（可能已經做過）：') + e.name)); }
          catch (er) { App.err(er); }
          b.disabled = false;
        } }, h('span', { class: 'ic' }, '😈'), h('b', {}, e.name), h('small', {}, e.desc)))),
        h('div', { class: 'acts' }, h('button', { onclick: () => this.show('alerts') }, '看警示清單 →')), out);
    },

    async logons(body) {
      const c = App.card(body, 'Windows 登入失敗紀錄（事件 4625）', h('p', { class: 'hint' }, '有人一直猜你的 Windows 密碼（遠端桌面、網路芳鄰）會留下登入失敗紀錄。讀取安全性紀錄需要用系統管理員身分開啟本程式。'));
      try {
        const r = await P.get('logons');
        if (!r.ok) { c.append(h('div', { class: 'warnbox' }, r.note)); return; }
        c.append(r.rows.length ? h('table', { class: 'grid small' }, h('tr', {}, ['時間', '帳號', '來源 IP'].map((t) => h('th', {}, t))),
          r.rows.map((x) => h('tr', {}, h('td', {}, dt(x.TimeCreated)), h('td', {}, x.User), h('td', {}, x.IP)))) : h('div', { class: 'okbox' }, '最近沒有登入失敗 👍'));
      } catch (e) { c.append(h('p', { class: 'err-msg' }, e.message)); }
    },
  };
  App.register('guard', Page);
})(window);
