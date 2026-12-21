/* 掃毒中心：快速掃描、自選檔案／資料夾、Defender 全機快速掃描、隔離區、掃描紀錄、掃毒引擎設定。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform;
  const UI = global.UI;
  const App = global.App;
  const ST = { clean: ['✅ 沒有發現問題', 'clean'], infected: ['🦠 發現病毒', 'infected'], suspicious: ['⚠️ 有可疑的檔案', 'suspicious'], error: ['❔ 無法完整掃描', ''] };
  const ENG_ALL = [['defender', 'Microsoft Defender', 'Windows 內建防毒，病毒碼每天更新'], ['kicom', 'KicomAV', '開源防毒引擎（MIT），可以再多一層檢查'], ['builtin', '內建規則', '偽裝副檔名、反轉字元、藏巨集、EICAR 測試檔']];
  // macOS 沒有 Defender（內建 XProtect 由系統自動執行），不顯示
  const engList = () => ENG_ALL.filter(([id]) => !(id === 'defender' && P.mac && !App.practice));

  const Page = {
    async render(main, arg) {
      this._arg = arg || {};
      await App.subtabs(this, main, [['scan', '🦠 掃描'], ['quar', '🔒 隔離區'], ['logs', '📜 掃描紀錄'], ['setting', '⚙️ 掃毒引擎']], this._arg.sub || 'scan');
      if (this._arg.scan) this.start({ paths: this._arg.scan });
      else if (this._arg.quick) this.start({ quick: true });
      this._arg = {};
    },
    onDrop(paths) { this.start({ paths }); },

    async scan(body) {
      const st = await P.get('scan_status');
      this._st = st;
      const eng = (st.policy.engines || []);
      App.card(body, '病毒掃描',
        h('div', { class: 'eng-row' }, engList().map(([id, n, d]) => {
          const ok = id === 'builtin' || (id === 'defender' ? st.defender : st.kicom);
          return h('span', { class: 'chip' + (ok && eng.includes(id) ? ' on' : ''), title: d }, (ok ? (eng.includes(id) ? '✅ ' : '⚪ ') : '🚫 ') + n);
        })),
        h('div', { class: 'quick-grid' },
          h('button', { class: 'qbtn', id: 'btnQuickScan', onclick: () => this.start({ quick: true }) }, h('span', { class: 'ic' }, '⚡'), h('b', {}, '快速掃描'), h('small', {}, '下載、桌面、暫存、開機資料夾（駭客最常放東西的地方）')),
          P.desktop && !App.practice ? h('button', { class: 'qbtn', onclick: async () => { const r = await P.pickFiles('any', true); if (r.length) this.start({ paths: r }); } }, h('span', { class: 'ic' }, '📄'), h('b', {}, '掃描檔案'), h('small', {}, '選一個或多個檔案')) : null,
          P.desktop && !App.practice ? h('button', { class: 'qbtn', onclick: async () => { const r = await P.pickFolder(); if (r) this.start({ paths: [r] }); } }, h('span', { class: 'ic' }, '📁'), h('b', {}, '掃描資料夾'), h('small', {}, '隨身碟、下載的壓縮檔解開後…')) : null,
          st.defender && !App.practice ? h('button', { class: 'qbtn', onclick: () => this.defender() }, h('span', { class: 'ic' }, '🛡️'), h('b', {}, 'Defender 全機快速掃描'), h('small', {}, '整台電腦的重點位置，約 3～10 分鐘')) : null),
        h('p', { class: 'hint small' }, App.practice ? '🧪 練習模式：虛擬電腦裡放了無害的「假病毒」（EICAR 測試檔、偽裝成 PDF 的程式），可以放心掃。' : (P.mac ? '也可以在 Finder 對檔案或資料夾按右鍵 →「快速動作」或「服務」→「蜜罐觀測：病毒掃描」，或直接把檔案拖進視窗。' : '也可以在檔案總管對檔案或資料夾按右鍵 →「資料助秘：蜜罐觀測」→「病毒掃描」，或直接把檔案拖進視窗。')));
      this.res = h('div');
      body.append(this.res);
    },
    async start(o) {
      if (!this.res || !this.res.isConnected) await this.show('scan');
      this.res.innerHTML = '';
      const box = h('div', { class: 'card' });
      this.res.append(box);
      let r;
      try { r = await App.task('scan', App.body(o), { box, title: o.quick ? '快速掃描中…' : '掃描 ' + (o.paths || []).length + ' 個位置…' }); } catch (e) { box.append(h('p', { class: 'err-msg' }, e.message)); return; }
      this.result(box, r);
    },
    result(box, r) {
      const s = ST[r.status] || ST.error;
      const bad = r.infected_files || [], sus = r.suspicious_files || [];
      box.className = 'card scan-res ' + s[1];
      box.append(h('h2', {}, s[0] + '　', h('small', { class: 'muted' }, '檢查了 ' + r.files + ' 個檔案')),
        r.threats.length ? h('div', {}, h('h3', {}, '🦠 威脅'), h('ul', {}, r.threats.map((t) => h('li', { class: 'bad' }, h('b', {}, t.name), '　', h('span', { class: 'mono small' }, App.disp(t.file)), t.engine ? h('span', { class: 'muted small' }, '（' + t.engine + '）') : null)))) : null,
        r.warnings.length ? h('div', {}, h('h3', {}, '⚠️ 可疑（不一定是病毒，請確認來源）'), h('ul', {}, r.warnings.map((t) => h('li', {}, h('b', {}, t.name), '　', h('span', { class: 'mono small' }, App.disp(t.file)))))) : null,
        h('details', {}, h('summary', { class: 'small' }, '各引擎結果'), h('ul', { class: 'small' }, (r.results || []).map((x) => h('li', {}, h('b', {}, x.engine), '：', x.message)))),
        bad.length || sus.length ? h('div', { class: 'acts' },
          bad.length ? h('button', { class: 'danger', onclick: () => this.quarantine(bad, r.log_id) }, '🔒 把 ' + bad.length + ' 個病毒檔關進隔離區') : null,
          sus.length ? h('button', { onclick: () => this.quarantine(sus, r.log_id) }, '🔒 可疑的 ' + sus.length + ' 個也隔離') : null) : null,
        h('p', { class: 'hint small' }, '隔離區的檔案被加密改名，不能執行；確定沒問題可以還原。'));
    },
    async quarantine(paths, logId) {
      try { const r = await P.api('quarantine_add', { paths, log_id: logId }); UI.toast('已隔離 ' + r.done + ' 個檔案', 'ok'); } catch (e) { App.err(e); }
    },
    async defender() {
      const box = h('div', { class: 'card' });
      this.res.innerHTML = ''; this.res.append(box);
      try {
        const r = await App.task('defender_scan', {}, { box, title: 'Defender 快速掃描整台電腦…' });
        box.className = 'card scan-res ' + (ST[r.status] || ST.error)[1];
        box.append(h('h2', {}, (ST[r.status] || ST.error)[0]), h('pre', { class: 'notes' }, r.message || ''), r.status === 'infected' ? h('p', {}, '請到「Windows 安全性 → 病毒與威脅防護 → 保護歷程記錄」處理。', h('button', { class: 'small', onclick: () => P.api('win_tool', { name: 'security' }) }, '開啟 Windows 安全性')) : null);
      } catch (e) { box.append(h('p', { class: 'err-msg' }, e.message)); }
    },

    async quar(body) {
      const list = await P.get('quarantine');
      const can = P.can('SCAN', 2);
      App.card(body, '隔離區（' + list.length + '）', list.length ? h('table', { class: 'grid small' }, h('tr', {}, ['隔離時間', '原本的位置', '大小', ''].map((t) => h('th', {}, t))),
        list.map((q) => h('tr', {}, h('td', {}, q.at), h('td', { class: 'mono' }, q.original), h('td', { class: 'num' }, F.size(q.size)),
          h('td', {}, can ? [h('button', { class: 'small', onclick: async () => { if (await UI.confirm('確定這個檔案安全，要還原到原本的位置？', '還原')) { await P.api('quarantine_act', { ids: [q.id], action: 'restore' }).catch(App.err); this.show('quar'); } } }, '還原'),
            h('button', { class: 'small danger', onclick: async () => { if (await UI.confirm('永久刪除這個隔離檔？刪除後不能復原。', '永久刪除')) { await P.api('quarantine_act', { ids: [q.id], action: 'delete' }).catch(App.err); this.show('quar'); } } }, '永久刪除')] : null)))) : h('p', { class: 'muted' }, '隔離區是空的'));
    },

    async logs(body) {
      const rows = await P.get('scan_logs', { limit: 200 });
      const PH = { quick: '快速掃描', manual: '手動', defender_quick: 'Defender 全機', guard: '常駐偵測', download: '新下載' };
      App.card(body, '掃描紀錄', rows.length ? h('div', { class: 'tbl-wrap' }, h('table', { class: 'grid small' }, h('tr', {}, ['時間', '帳號', '類型', '結果', '威脅', '位置', '處理'].map((t) => h('th', {}, t))),
        rows.map((r) => h('tr', { class: r.status === 'infected' ? 'bad' : '' }, h('td', {}, r.at), h('td', {}, r.uid), h('td', {}, PH[r.phase] || r.phase), h('td', {}, (ST[r.status] || [r.status])[0]), h('td', { class: 'num' }, r.threats || ''),
          h('td', { class: 'mono', title: r.target }, String(r.target).slice(0, 90)), h('td', {}, r.action === 'quarantined' ? '已隔離' : r.action)))))
        : h('p', { class: 'muted' }, '還沒有掃描紀錄'));
    },

    async setting(body) {
      const st = await P.get('scan_status');
      const eng = new Set(st.policy.engines || []);
      const blk = h('input', { type: 'checkbox', checked: !!st.policy.block_suspicious });
      const c = App.card(body, '掃毒引擎', h('table', { class: 'grid' }, engList().map(([id, n, d]) => {
        const ok = id === 'builtin' || (id === 'defender' ? st.defender : st.kicom);
        return h('tr', {}, h('td', {}, h('input', { type: 'checkbox', checked: eng.has(id), disabled: !ok || !st.can_edit, onchange: (e) => { if (e.target.checked) eng.add(id); else eng.delete(id); } })),
          h('td', {}, h('b', {}, n)), h('td', { class: 'small' }, d, !ok ? h('div', { class: 'bad-t' }, '這台電腦沒有') : null,
            id === 'defender' && st.defender_path ? h('div', { class: 'muted mono' }, st.defender_path) : null,
            id === 'kicom' && st.kicom_db && st.kicom_db.files ? h('div', { class: 'muted' }, '病毒碼 ' + st.kicom_db.files + ' 個檔案，更新於 ' + st.kicom_db.updated) : null));
      })), h('label', { class: 'small' }, blk, ' 常駐偵測發現「可疑」的新下載檔案時，也一起警示'));
      if (st.can_edit) c.append(h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { try { await P.api('scan_policy', { engines: [...eng], block_suspicious: blk.checked }); UI.toast('已儲存', 'ok'); } catch (e) { App.err(e); } } }, '儲存'),
        st.kicom ? h('button', { onclick: async (e) => { e.currentTarget.disabled = true; try { const r = await P.api('kicom_update'); UI.toast('KicomAV 病毒碼已更新：' + r.updated + ' 個檔案', 'ok'); } catch (er) { App.err(er); } e.currentTarget.disabled = false; } }, '⬇ 更新 KicomAV 病毒碼') : null));
    },
  };
  App.register('antivirus', Page);
})(window);
