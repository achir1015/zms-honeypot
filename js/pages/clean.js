/* 釋放空間：一鍵清理、誰佔了空間（資料夾大小）、大檔案、重複檔案、Windows 內建工具、清理紀錄。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform;
  const UI = global.UI;
  const App = global.App;
  const HOW = { delete: '刪除', recycle: '移到資源回收筒', empty: '清空資源回收筒', empty_recycle: '清空資源回收筒', sandbox: '刪除（虛擬）' };
  const how = (x) => HOW[x] || x;

  const Page = {
    async render(main, arg) {
      this._arg = arg || {};
      const tabs = [['quick', '🧹 一鍵清理'], ['space', '📊 誰佔了空間'], ['big', '🐘 大檔案'], ['dups', '👯 重複檔案'], ['tools', '🧰 系統工具'], ['logs', '📜 清理紀錄']];
      await App.subtabs(this, main, tabs, this._arg.sub || 'quick');
    },
    canEdit: () => P.can('CLEAN', 2) || P.can('CLEAN', 1),

    // ------------------------------------------------------------ 一鍵清理
    async quick(body, arg) {
      const res = h('div');
      const prog = h('div');
      const intro = App.card(body, (App.practice ? '🧪 虛擬電腦' : '這台電腦') + '：可以安全清理的項目',
        h('p', { class: 'hint' }, '先「分析」看每一類有多少空間，再勾選要清的項目。暫存檔、快取刪掉後程式會自動重建；資源回收筒清空就不能還原；下載資料夾的舊安裝檔會先移到資源回收筒。'),
        h('div', { class: 'acts' }, h('button', { class: 'primary big', id: 'btnAnalyze', onclick: () => this.analyze(res, prog) }, '🔍 分析可以清理的空間')), prog);
      body.append(res);
      if ((arg && arg.auto) || this._last) this.analyze(res, prog);
      return intro;
    },
    async analyze(res, prog) {
      res.innerHTML = '';
      let r;
      try { r = await App.task('clean_analyze', App.body(), { box: prog, title: '分析中…' }); } catch (e) { return App.err(e); }
      this._last = r;
      const cats = r.categories.filter((c) => c.id !== '_sys');
      const sys = (r.categories.find((c) => c.id === '_sys') || {}).sysfiles || [];
      const sel = new Set(cats.filter((c) => c.size > 0 && c.kind === 'cache' && (!c.admin || r.admin)).map((c) => c.id));
      const total = h('b');
      const upd = () => { total.textContent = F.size(cats.filter((c) => sel.has(c.id)).reduce((a, c) => a + (c.size || 0), 0)); };
      const max = Math.max(1, ...cats.map((c) => c.size || 0));
      const rows = cats.map((c) => {
        const cb = h('input', { type: 'checkbox', checked: sel.has(c.id), disabled: !c.size || (c.admin && !r.admin), onchange: () => { if (cb.checked) sel.add(c.id); else sel.delete(c.id); upd(); } });
        const det = h('div', { class: 'cat-top hide' }, (c.top || []).map((t) => h('div', { class: 'small mono' }, F.size(t.size) + '　' + App.disp(t.path))), (c.roots || []).length ? h('div', { class: 'small muted' }, '位置：' + c.roots.map(App.disp).join('；')) : null);
        return h('div', { class: 'cat' + (c.size ? '' : ' dim') },
          h('label', { class: 'row-flex' }, cb, h('span', { class: 'cat-ic' }, c.icon), h('span', { class: 'grow' }, h('b', {}, c.name), c.admin ? h('span', { class: 'pill ' + (r.admin ? 'ok' : 'warn') }, r.admin ? '系統管理員' : '需要系統管理員') : null, h('div', { class: 'small muted' }, c.desc)),
            h('span', { class: 'cat-size' }, F.size(c.size || 0), h('small', {}, (c.count || 0) + ' 個檔案')),
            (c.top || []).length ? h('button', { class: 'small ghost-d', onclick: (e) => { e.preventDefault(); det.classList.toggle('hide'); } }, '明細') : null),
          App.bar(c.size || 0, max), det);
      });
      upd();
      const out = h('div');
      res.append(h('div', { class: 'card' }, h('h2', {}, '分析結果'), rows,
        h('div', { class: 'sumbar' }, h('span', { class: 'grow' }, '勾選的項目共 ', total),
          h('button', { class: 'primary big', id: 'btnCleanRun', onclick: () => this.run([...sel], out, res, prog) }, '🧹 清理勾選的項目')),
        !r.admin && !App.practice && !P.mac ? h('p', { class: 'hint small' }, '「Windows 暫存檔」「Windows Update 快取」等需要系統管理員：可以在程式捷徑按右鍵 →「以系統管理員身分執行」，或用下面「系統工具 → 磁碟清理」。') : null, out),
      sys.length ? h('div', { class: 'card' }, h('h2', {}, '系統大檔（不要直接刪）'), h('table', { class: 'grid small' }, sys.map((s) => h('tr', {}, h('td', {}, h('b', {}, s.name)), h('td', {}, s.size ? F.size(s.size) : '—'), h('td', {}, s.note))))) : null);
    },
    async run(ids, out, res, prog) {
      if (!ids.length) return UI.toast('請勾選要清理的項目', 'err');
      if ((ids.includes('recycle') || ids.includes('mac_trash')) && !(await UI.confirm('清空資源回收筒以後，裡面的檔案就不能還原了，確定嗎？', '確定清理'))) return;
      try {
        const r = await App.task('clean_run', App.body({ ids }), { title: '清理中…' });
        UI.toast('🎉 釋放了 ' + F.size(r.freed), 'ok');
        UI.dialog({ title: '清理完成：釋放 ' + F.size(r.freed), body: h('div', {}, h('table', { class: 'grid small' }, h('tr', {}, ['項目', '釋放', '檔案', '略過', '方式'].map((t) => h('th', {}, t))),
          r.results.map((x) => h('tr', {}, h('td', {}, x.name), h('td', {}, F.size(x.freed)), h('td', {}, x.files), h('td', {}, x.failed || ''), h('td', { class: 'small' }, how(x.how))))),
          r.failed ? h('p', { class: 'hint small' }, '略過的檔案通常是程式正在使用中（例如開著的瀏覽器），關掉程式後再清一次就可以。') : null) });
        this.analyze(res, prog);
      } catch (e) { App.err(e); }
    },

    // ------------------------------------------------------------ 誰佔了空間
    async space(body, arg) {
      const d = await P.get('drives', { practice: App.practice ? 1 : '' });
      this._home = d.home; this._folders = d.folders;
      const view = h('div');
      const quickBtns = [['home', '🏠 我的資料夾'], ['downloads', '⬇️ 下載'], ['desktop', '🖥 桌面'], ['documents', '📄 文件'], ['pictures', '🖼 圖片'], ['videos', '🎬 影片']]
        .map(([k, t]) => h('button', { class: 'small', onclick: () => this.sizes(view, d.folders[k]) }, t));
      App.card(body, '誰佔了空間',
        h('div', { class: 'drives' }, d.drives.map((x) => h('div', { class: 'drv link', onclick: () => this.sizes(view, x.path) }, h('div', { class: 'row-flex' }, h('b', { class: 'grow' }, '💽 ' + App.disp(x.path) + ' ' + (x.label || '')), h('span', { class: 'muted' }, '已用 ' + F.size(x.used) + '／' + F.size(x.total))), App.bar(x.used, x.total, x.used / x.total > 0.9 ? 'bad' : '')))),
        h('div', { class: 'row-flex' }, quickBtns, P.desktop && !App.practice ? h('button', { class: 'small', onclick: async () => { const f = await P.pickFolder(); if (f) this.sizes(view, f); } }, '📁 選資料夾…') : null),
        h('p', { class: 'hint small' }, '點磁碟或資料夾會算出每個子資料夾的大小，可以一層一層往下點。整顆 C: 要算比較久（可能幾分鐘）。'));
      body.append(view);
      this.sizes(view, (arg && arg.path) || d.home);
    },
    async sizes(view, path) {
      view.innerHTML = '';
      const box = h('div', { class: 'card' });
      view.append(box);
      let r;
      try { r = await App.task('folder_sizes', App.body({ path }), { box, title: '計算 ' + path + ' …' }); } catch (e) { box.append(h('p', { class: 'err-msg' }, e.message)); return; }
      const max = Math.max(1, ...r.items.map((x) => x.size));
      const up = F.dir(r.path);
      box.append(h('div', { class: 'row-flex' }, h('h2', { class: 'grow' }, '📂 ' + App.disp(r.path) + '　', h('span', { class: 'muted' }, F.size(r.total))),
        up && up !== r.path ? h('button', { class: 'small', onclick: () => this.sizes(view, up) }, '⬆ 上一層') : null,
        P.desktop ? h('button', { class: 'small', onclick: () => P.openPath(r.path) }, '在檔案總管開啟') : null,
        h('button', { class: 'small', onclick: () => this.show('big', { roots: [r.path] }) }, '🐘 這裡的大檔案'),
        h('button', { class: 'small', onclick: () => this.show('dups', { roots: [r.path] }) }, '👯 這裡的重複檔')),
      h('div', { class: 'fsize' }, r.items.map((x) => h('div', { class: 'fs-row' + (x.dir ? ' link' : ''), onclick: x.dir ? () => this.sizes(view, x.path) : null },
        h('span', { class: 'fs-name' }, (x.dir ? '📁 ' : '📄 ') + x.name, x.note ? h('small', { class: 'muted' }, '　' + x.note) : null), App.bar(x.size, max, x.size / max > 0.5 ? 'warn' : ''),
        h('span', { class: 'fs-size' }, F.size(x.size)), h('span', { class: 'fs-n muted small' }, x.files + ' 個')))));
    },

    // ------------------------------------------------------------ 大檔案
    async big(body, arg) {
      const d = await P.get('drives', { practice: App.practice ? 1 : '' });
      const roots = (arg && arg.roots) || [d.home];
      const mb = h('input', { type: 'number', value: App.practice ? 10 : 500, min: 1, style: { width: '90px' } });
      const list = h('div', { class: 'srclist' });
      const paint = () => { list.innerHTML = ''; roots.forEach((p, i) => list.append(h('div', { class: 'srcitem' }, '📁', h('span', { class: 'grow' }, App.disp(p)), h('button', { class: 'small', onclick: () => { roots.splice(i, 1); paint(); } }, '✕')))); };
      paint();
      const res = h('div');
      App.card(body, '找出大檔案', h('p', { class: 'hint' }, '找出佔空間的大檔案（影片、光碟映像、舊備份…），勾選後移到資源回收筒（可以還原）。' + (P.mac && !App.practice ? '系統與「應用程式」資料夾裡的檔案不能刪。' : 'Windows 系統檔不能刪。')),
        list, h('div', { class: 'row-flex' }, P.desktop && !App.practice ? h('button', { class: 'small', onclick: async () => { const f = await P.pickFolder(); if (f) { roots.push(f); paint(); } } }, '＋ 加資料夾') : null,
          h('button', { class: 'small', onclick: () => { roots.splice(0, roots.length, ...d.drives.map((x) => x.path)); paint(); } }, '整台電腦（所有磁碟）'),
          h('label', {}, '大於 ', mb, ' MB'), h('button', { class: 'primary', id: 'btnBig', onclick: () => this.bigRun(res, roots, +mb.value) }, '🔍 開始搜尋')));
      body.append(res);
      if (arg && arg.roots) this.bigRun(res, roots, +mb.value);
    },
    async bigRun(res, roots, mb) {
      res.innerHTML = '';
      const box = h('div', { class: 'card' });
      res.append(box);
      let r;
      try { r = await App.task('big_files', App.body({ roots, min_mb: mb }), { box, title: '搜尋大檔案…' }); } catch (e) { box.append(h('p', { class: 'err-msg' }, e.message)); return; }
      const sel = new Set();
      const sum = h('b', {}, '0 B');
      const upd = () => { sum.textContent = F.size(r.items.filter((x) => sel.has(x.path)).reduce((a, x) => a + x.size, 0)); };
      box.append(h('h2', {}, '找到 ' + r.items.length + ' 個大於 ' + r.min_mb + ' MB 的檔案'),
        r.items.length ? h('div', { class: 'tbl-wrap' }, h('table', { class: 'grid small' }, h('tr', {}, ['', '大小', '修改日期', '檔案', ''].map((t) => h('th', {}, t))),
          r.items.map((x) => h('tr', { class: x.system ? 'dim' : '' }, h('td', {}, x.system ? '🔒' : h('input', { type: 'checkbox', onchange: (e) => { if (e.target.checked) sel.add(x.path); else sel.delete(x.path); upd(); } })),
            h('td', { class: 'num' }, F.size(x.size)), h('td', {}, x.mtime), h('td', { class: 'mono', title: x.path }, F.icon(x.path, false) + ' ' + App.disp(x.path), x.note ? h('div', { class: 'muted' }, x.note) : null),
            h('td', {}, P.desktop && !App.practice ? h('button', { class: 'small', onclick: () => P.reveal(x.path) }, '顯示') : null))))) : h('p', { class: 'muted' }, '沒有找到，可以把大小調小一點再找。'),
        r.items.length ? h('div', { class: 'sumbar' }, h('span', { class: 'grow' }, '勾選 ', sum), h('button', { class: 'danger', onclick: () => this.recycle([...sel], '大檔案', () => this.bigRun(res, roots, mb)) }, '🗑 移到資源回收筒')) : null);
    },
    async recycle(paths, cat, after) {
      if (!paths.length) return UI.toast('請勾選檔案', 'err');
      if (!(await UI.confirm('把 ' + paths.length + ' 個檔案移到資源回收筒？（需要時可以從資源回收筒還原）', '移到資源回收筒'))) return;
      try {
        const r = await P.api('recycle_files', App.body({ paths, category: cat }));
        UI.toast('已移到資源回收筒：' + r.ok.length + ' 個（' + F.size(r.freed) + '）' + (r.failed.length ? '，' + r.failed.length + ' 個失敗' : ''), r.failed.length ? 'err' : 'ok');
        if (r.failed.length) UI.alert(r.failed.map((f) => (typeof f === 'string' ? f : (f.path || f[0]) + '：' + (f.why || f[1] || ''))).join('\n'), '有些檔案沒辦法移除');
        after && after();
      } catch (e) { App.err(e); }
    },

    // ------------------------------------------------------------ 重複檔案
    async dups(body, arg) {
      const d = await P.get('drives', { practice: App.practice ? 1 : '' });
      const roots = (arg && arg.roots) || [d.folders.home];
      const list = h('div', { class: 'srclist' });
      const paint = () => { list.innerHTML = ''; roots.forEach((p, i) => list.append(h('div', { class: 'srcitem' }, '📁', h('span', { class: 'grow' }, App.disp(p)), h('button', { class: 'small', onclick: () => { roots.splice(i, 1); paint(); } }, '✕')))); };
      paint();
      const kb = h('input', { type: 'number', value: App.practice ? 1 : 100, min: 1, style: { width: '90px' } });
      const res = h('div');
      App.card(body, '找出重複檔案', h('p', { class: 'hint' }, '先比大小、再比開頭內容、最後比完整內容（SHA-1），完全一樣才算重複。每組會自動保留最早的那一份，其他勾起來移到資源回收筒。'),
        list, h('div', { class: 'row-flex' }, P.desktop && !App.practice ? h('button', { class: 'small', onclick: async () => { const f = await P.pickFolder(); if (f) { roots.push(f); paint(); } } }, '＋ 加資料夾') : null,
          h('label', {}, '大於 ', kb, ' KB'), h('button', { class: 'primary', id: 'btnDups', onclick: () => this.dupRun(res, roots, +kb.value) }, '🔍 開始比對')));
      body.append(res);
      if (arg && arg.roots) this.dupRun(res, roots, +kb.value);
    },
    async dupRun(res, roots, kb) {
      res.innerHTML = '';
      const box = h('div', { class: 'card' });
      res.append(box);
      let r;
      try { r = await App.task('duplicates', App.body({ roots, min_kb: kb }), { box, title: '比對中…' }); } catch (e) { box.append(h('p', { class: 'err-msg' }, e.message)); return; }
      const sel = new Set();
      r.groups.forEach((g) => g.files.slice(1).forEach((f) => { if (!f.system) sel.add(f.path); }));
      const sum = h('b');
      const sizeOf = {};
      r.groups.forEach((g) => g.files.forEach((f) => { sizeOf[f.path] = g.size; }));
      const upd = () => { sum.textContent = sel.size + ' 個，' + F.size([...sel].reduce((a, p) => a + (sizeOf[p] || 0), 0)); };
      upd();
      box.append(h('h2', {}, r.groups.length ? '找到 ' + r.groups.length + ' 組重複檔案，可以省下 ' + F.size(r.waste) : '沒有重複檔案 👍'),
        r.groups.slice(0, 200).map((g) => h('div', { class: 'dupe' }, h('div', { class: 'small muted' }, F.size(g.size) + ' × ' + g.files.length + ' 份（指紋 ' + g.hash + '）'),
          g.files.map((f, i) => h('label', { class: 'row-flex small' }, f.system ? h('span', {}, '🔒') : h('input', { type: 'checkbox', checked: sel.has(f.path), onchange: (e) => { if (e.target.checked) sel.add(f.path); else sel.delete(f.path); upd(); } }),
            h('span', { class: 'mono grow' }, App.disp(f.path)), h('span', { class: 'muted' }, f.mtime + (i === 0 ? '（最早，建議保留）' : '')))))),
        r.groups.length ? h('div', { class: 'sumbar' }, h('span', { class: 'grow' }, '勾選 ', sum), h('button', { class: 'danger', onclick: () => {
          const keepAll = r.groups.find((g) => g.files.every((f) => sel.has(f.path)));
          if (keepAll) return UI.alert('有一組重複檔全部都勾了，至少要留一份：\n' + keepAll.files[0].path);
          this.recycle([...sel], '重複檔案', () => this.dupRun(res, roots, kb));
        } }, '🗑 移到資源回收筒')) : null);
    },

    // ------------------------------------------------------------ 系統工具
    tools(body) {
      const T = (name, ic, t, s) => h('button', { class: 'qbtn', onclick: () => P.api('win_tool', { name }).then((r) => { if (!r.ok) UI.toast('這台電腦打不開這個工具', 'err'); }).catch(App.err) }, h('span', { class: 'ic' }, ic), h('b', {}, t), h('small', {}, s));
      if (P.mac) {
        App.card(body, 'macOS 內建工具', h('div', { class: 'quick-grid' },
          T('storage', '💾', '儲存空間管理', '系統設定 → 一般 → 儲存空間'), T('appwiz', '📦', '應用程式資料夾', '把 App 拖到垃圾桶'), T('taskmgr', '📈', '活動監視器', '看誰吃 CPU、記憶體'), T('security', '🔐', '隱私權與安全性', 'XProtect、防火牆')));
        return;
      }
      App.card(body, 'Windows 11 內建工具', h('p', { class: 'hint' }, '本程式清不到的地方（需要系統管理員、系統還原點、舊版 Windows），可以用 Windows 內建工具處理。'),
        h('div', { class: 'quick-grid' },
          T('ms-settings:storagesense', '💾', '儲存空間感知', '設定 → 系統 → 儲存體，自動清理'),
          T('cleanmgr', '🧽', '磁碟清理', '按「清理系統檔案」可以清 Windows.old、更新檔'),
          T('ms-settings:appsfeatures', '📦', '已安裝的應用程式', 'Windows 設定的解除安裝'),
          T('appwiz', '🗂️', '程式和功能', '傳統控制台的解除安裝'),
          T('ms-settings:startupapps', '🚀', '啟動應用程式', '關掉不需要開機自動執行的程式'),
          T('security', '🛡️', 'Windows 安全性', 'Defender 防毒、防火牆'),
          T('taskmgr', '📈', '工作管理員', '看誰在吃 CPU、記憶體、網路'),
          T('resmon', '📡', '資源監視器', '看哪個程式連到哪裡'),
          T('eventvwr', '📋', '事件檢視器', '安全性紀錄（登入失敗 4625）')));
      App.card(body, '進階：系統管理員才能做的清理', h('p', { class: 'hint' }, '以下指令要在「以系統管理員身分執行」的終端機裡打（按「開始」→ 輸入 Terminal → 右鍵 → 以系統管理員身分執行）：'),
        App.cmd('Dism.exe /Online /Cleanup-Image /StartComponentCleanup', '清理 WinSxS 元件存放區（舊的更新元件），通常可省 1～5 GB'),
        App.cmd('powercfg /hibernate off', '關閉休眠，刪除 hiberfil.sys（大小約等於記憶體；關閉後就沒有「休眠」與「快速啟動」）'),
        App.cmd('vssadmin delete shadows /for=C: /oldest', '刪除最舊的系統還原點（會少一個可以還原的時間點）'));
    },

    // ------------------------------------------------------------ 紀錄
    async logs(body) {
      const rows = await P.get('clean_logs');
      App.card(body, '清理紀錄', rows.length ? h('div', { class: 'tbl-wrap' }, h('table', { class: 'grid small' }, h('tr', {}, ['時間', '帳號', '項目', '檔案', '釋放', '方式', ''].map((t) => h('th', {}, t))),
        rows.map((r) => h('tr', {}, h('td', {}, r.at), h('td', {}, r.uid), h('td', {}, r.category), h('td', { class: 'num' }, r.files), h('td', { class: 'num' }, F.size(r.bytes)), h('td', {}, how(r.how)), h('td', {}, r.practice ? h('span', { class: 'pill' }, '練習') : null))))) : h('p', { class: 'muted' }, '還沒有清理過'));
    },
  };
  App.register('clean', Page);
})(window);
