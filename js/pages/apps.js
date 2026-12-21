/* 移除程式：已安裝的程式清單（傳統程式＋Microsoft Store App）、解除安裝、清除殘留檔案與登錄、紀錄。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform;
  const UI = global.UI;
  const App = global.App;
  const KIND = { file: '📁 資料夾', dir: '📁 資料夾', reg: '🔑 登錄', lnk: '🔗 捷徑', start: '🔗 開始功能表' };

  const Page = {
    async render(main, arg) {
      this._arg = arg || {};
      await App.subtabs(this, main, [['list', '📦 已安裝的程式'], ['left', '🧽 找殘留'], ['logs', '📜 移除紀錄']], this._arg.sub || 'list');
    },

    async list(body) {
      const q = h('input', { placeholder: '搜尋程式名稱或發行者…', class: 'grow' });
      const sort = h('select', {}, h('option', { value: 'size' }, '依大小'), h('option', { value: 'name' }, '依名稱'), h('option', { value: 'date' }, '依安裝日期'));
      const kind = h('select', {}, h('option', { value: '' }, '全部'), h('option', { value: 'desktop' }, '傳統程式'), h('option', { value: 'store' }, 'Microsoft Store App'));
      const box = h('div');
      const tbl = h('div');
      App.card(body, (App.practice ? '🧪 虛擬電腦' : '這台電腦') + '已安裝的程式',
        h('p', { class: 'hint' }, P.mac && !App.practice ? '移除會把 App 移到垃圾桶（和拖到垃圾桶一樣，可以放回原處）；完成後再幫你找它留在「資源庫」裡的資料、快取、設定檔，確認後才清掉。' : '解除安裝會先執行程式自己的解除安裝程式；完成後再幫你找它留下來的資料夾、捷徑和登錄設定，確認後才清掉（資料夾移到資源回收筒，登錄會先備份）。'),
        h('div', { class: 'row-flex' }, q, kind, sort, h('button', { onclick: () => this.load(box, tbl, q, sort, kind, true) }, '🔄 重新讀取')), box, tbl);
      [q, sort, kind].forEach((x) => x.addEventListener(x === q ? 'input' : 'change', () => this.paint(tbl, q, sort, kind)));
      await this.load(box, tbl, q, sort, kind);
    },
    async load(box, tbl, q, sort, kind, force) {
      if (!force && this._apps && this._apps.practice === App.practice) return this.paint(tbl, q, sort, kind);
      try { this._apps = await App.task('apps', App.body({ store: true }), { box, title: '讀取已安裝的程式…' }); } catch (e) { return App.err(e); }
      this.paint(tbl, q, sort, kind);
    },
    paint(tbl, q, sort, kind) {
      tbl.innerHTML = '';
      const r = this._apps;
      if (!r) return;
      const s = q.value.trim().toLowerCase();
      let list = r.apps.filter((a) => (!kind.value || a.kind === kind.value) && (!s || (a.name + ' ' + a.publisher).toLowerCase().includes(s)));
      const by = sort.value;
      list.sort((a, b) => (by === 'size' ? b.size - a.size : by === 'date' ? String(b.date).localeCompare(String(a.date)) : a.name.localeCompare(b.name, 'zh-Hant')));
      const total = list.reduce((a, x) => a + (x.size || 0), 0);
      const max = Math.max(1, ...list.map((x) => x.size || 0));
      const can = P.can('APPS', 2);
      tbl.append(h('p', { class: 'small muted' }, '共 ' + list.length + ' 個，合計約 ' + F.size(total) + '（大小是程式自己登記的估計值，Store App 沒有登記大小）'),
        h('div', { class: 'tbl-wrap' }, h('table', { class: 'grid apps' }, h('tr', {}, ['程式', '發行者', '版本', '安裝日期', '大小', ''].map((t) => h('th', {}, t))),
          list.map((a) => h('tr', {}, h('td', {}, h('b', {}, a.name), a.kind === 'store' ? h('span', { class: 'pill' }, 'Store') : null, a.user ? null : h('span', { class: 'pill' }, '全部使用者'), a.size ? App.bar(a.size, max) : null),
            h('td', { class: 'small' }, a.publisher), h('td', { class: 'small' }, a.version), h('td', { class: 'small' }, a.date), h('td', { class: 'num' }, a.size ? F.size(a.size) : '—'),
            h('td', {}, can ? h('button', { class: 'small danger', onclick: () => this.uninstall(a) }, '解除安裝') : null))))));
    },

    async uninstall(a) {
      const msg = '要解除安裝「' + a.name + '」嗎？' + (App.practice ? '\n（練習模式：只會從虛擬電腦移除）' : '\n會開啟這個程式自己的解除安裝程式，請照畫面指示完成；有些程式會要求系統管理員權限（UAC）。');
      if (!(await UI.confirm(msg, '解除安裝'))) return;
      let r;
      try { r = await App.task('app_uninstall', App.body({ id: a.id }), { title: '解除安裝「' + a.name + '」…（請留意是否有視窗跳出來）' }); } catch (e) { return App.err(e); }
      if (!r.removed) {
        UI.alert('「' + a.name + '」看起來還在（可能在解除安裝程式裡按了取消，或需要重新開機才會完成）。結束代碼：' + r.code, '沒有移除');
        return;
      }
      UI.toast('✅ 已解除安裝「' + a.name + '」', 'ok');
      if (this._apps) this._apps.apps = this._apps.apps.filter((x) => x.id !== a.id);
      this.leftovers(r.app || a, r.leftovers || []);
      this.show('list');
    },

    /** 殘留清單：勾選後清掉 */
    leftovers(app, items) {
      if (!items.length) { UI.toast('沒有找到殘留檔案，乾淨了 👍', 'ok'); return; }
      const sel = new Set(items.map((x) => x.path));
      const total = items.reduce((s, x) => s + (x.size || 0), 0);
      const body = h('div', {}, h('p', {}, '找到 ' + items.length + ' 個殘留（約 ' + F.size(total) + '）。預設全部勾選；不確定的請取消勾選。'),
        h('div', { class: 'tbl-wrap', style: { maxHeight: '46vh' } }, h('table', { class: 'grid small' }, items.map((x) => h('tr', {},
          h('td', {}, h('input', { type: 'checkbox', checked: true, onchange: (e) => { if (e.target.checked) sel.add(x.path); else sel.delete(x.path); } })),
          h('td', {}, KIND[x.kind] || x.kind), h('td', { class: 'mono' }, App.disp(x.path), h('div', { class: 'muted' }, x.why)), h('td', { class: 'num' }, x.size ? F.size(x.size) : ''))))),
        h('p', { class: 'hint small' }, P.mac && !App.practice ? '找到的資料夾與設定檔會移到垃圾桶（可以放回原處）。' : '資料夾與捷徑會移到資源回收筒；登錄只清「目前使用者」（HKCU）的設定，清之前會先匯出備份到「文件\\資料助秘蜜罐觀測\\登錄備份」。'));
      UI.dialog({ title: '🧽 「' + app.name + '」留下的殘留', width: '760px', body, buttons: [{ text: '先不要' }, { text: '清除勾選的殘留', cls: 'primary', onclick: async () => {
        try {
          const r = await P.api('app_remove_leftovers', App.body({ items: items.filter((x) => sel.has(x.path)), app: app.name }));
          UI.toast('已清除殘留：' + (r.ok.length + r.reg_ok.length) + ' 項，釋放 ' + F.size(r.freed), 'ok');
          if (r.failed.length || r.reg_failed.length) UI.alert('有些殘留清不掉（可能正在使用或需要系統管理員）：\n' + r.failed.concat(r.reg_failed).map((f) => (typeof f === 'string' ? f : f.path || JSON.stringify(f))).join('\n'));
        } catch (e) { App.err(e); return false; }
      } }] });
    },

    async left(body) {
      const name = h('input', { placeholder: '程式名稱（例如：GameHub、Zoom）' });
      const pub = h('input', { placeholder: '發行者（可以不填）' });
      const out = h('div');
      App.card(body, '找已經移除的程式的殘留', h('p', { class: 'hint' }, P.mac && !App.practice ? '以前直接把 App 拖到垃圾桶的話，它的資料、快取、設定檔都還留在「~/資源庫」裡。輸入 App 名稱（或套件識別碼，例如 com.google.Chrome）就能幫你找出來。' : '以前用 Windows 解除安裝過的程式，常常會在 AppData、ProgramData、開始功能表和登錄留下東西。輸入程式名稱就能幫你找出來。'),
        h('div', { class: 'form' }, name, pub), h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => {
          if (!name.value.trim()) return UI.toast('請輸入程式名稱', 'err');
          try { const r = await App.task('app_leftovers', App.body({ name: name.value.trim(), publisher: pub.value.trim() }), { box: out, title: '尋找殘留…' }); this.leftovers({ name: name.value.trim() }, r || []); } catch (e) { App.err(e); }
        } }, '🔍 尋找殘留')), out);
    },

    async logs(body) {
      const rows = await P.get('app_logs');
      const R = { ok: '✅ 完成', failed: '❌ 失敗', cancelled: '⏹ 取消' };
      App.card(body, '移除紀錄', rows.length ? h('div', { class: 'tbl-wrap' }, h('table', { class: 'grid small' }, h('tr', {}, ['時間', '帳號', '程式', '動作', '結果', '項目', '大小', ''].map((t) => h('th', {}, t))),
        rows.map((r) => h('tr', {}, h('td', {}, r.at), h('td', {}, r.uid), h('td', {}, r.app), h('td', {}, r.action === 'uninstall' ? '解除安裝' : '清殘留'), h('td', {}, R[r.result] || r.result), h('td', { class: 'num' }, r.items || ''), h('td', { class: 'num' }, r.bytes ? F.size(r.bytes) : ''), h('td', {}, r.practice ? h('span', { class: 'pill' }, '練習') : null))))) : h('p', { class: 'muted' }, '還沒有紀錄'));
    },
  };
  App.register('apps', Page);
})(window);
