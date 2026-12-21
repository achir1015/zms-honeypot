/* 系統：關於與更新、右鍵選單與捷徑、虛擬範例、使用者與權限、公司與備份、操作紀錄。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform;
  const UI = global.UI;

  const Page = {
    async render(main, arg) {
      this.main = main;
      const tabs = [['about', '關於與更新']];
      if (P.desktop) tabs.push(['shell', '右鍵選單與捷徑']);
      if (P.desktop && P.can('SYS', 2)) tabs.push(['demo', '虛擬範例']);
      if (P.desktop && P.can('SYS', 1)) tabs.push(['users', '使用者與權限'], ['company', '公司與備份'], ['audit', '操作紀錄']);
      this.bar = h('div', { class: 'subtabs' }, tabs.map(([k, t]) => h('button', { 'data-s': k, onclick: () => this.show(k) }, t)));
      this.body = h('div');
      main.append(this.bar, this.body);
      const want = typeof arg === 'string' ? arg : arg && arg.sub;
      this.show(tabs.some((t) => t[0] === want) ? want : 'about');
    },
    show(k) {
      UI.$$('button', this.bar).forEach((b) => b.classList.toggle('on', b.dataset.s === k));
      this.body.innerHTML = '';
      this[k]();
    },
    card(title, ...kids) { const c = h('div', { class: 'card' }, h('h2', {}, title), ...kids); this.body.append(c); return c; },

    about() {
      this.card('資料助秘蜜罐觀測',
        h('div', { class: 'about' }, h('img', { src: 'icons/icon-192.png', alt: '' }), h('div', {},
          h('p', {}, '版本 ', h('b', {}, global.HP_VERSION), '　', P.desktop ? '電腦版（內建 MariaDB 資料庫）' : P.mobileApp ? '手機版' : '線上版'),
          h('p', {}, '開發：吳玉柱 先生 與 Claude AI Opus 5.5'),
          h('p', { class: 'muted small' }, '掃毒：Microsoft Defender、KicomAV（開源防毒，MIT）與內建規則。蜜罐：自行撰寫的假 SSH（paramiko）、Telnet、網站、FTP、遠端桌面、MySQL 服務；概念參考 Cowrie 與 T-Pot（Telekom Security）。威脅地圖連結 Kaspersky、Check Point、FortiGuard、Radware、NETSCOUT、Imperva 公開的即時地圖。教學語音以 IndexTTS 依真人聲音樣本產生。'))),
        h('div', { class: 'acts' },
          h('button', { class: 'primary', onclick: () => global.App.checkUpdate(true) }, '🔄 檢查更新'),
          P.desktop ? h('button', { onclick: async () => { try { await P.api('shortcut'); UI.toast('已在桌面建立捷徑', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '🖥 建立桌面捷徑') : null,
          h('button', { onclick: () => { if (global.Guide) global.Guide.menu(); } }, '🔊 播放語音教學'),
          !P.desktop ? h('button', { onclick: () => P.openUrl('https://github.com/achir1015/zms-honeypot/releases/latest') }, '⬇ 下載電腦版') : null));
      this.card('功能', h('ul', {},
        h('li', {}, '🧹 釋放空間：一鍵清理暫存與快取、誰佔了空間、大檔案、重複檔案、Windows 內建工具'),
        h('li', {}, '🗑️ 移除程式：解除安裝傳統程式與 Store App，並清除殘留檔案、捷徑與登錄（先備份）'),
        h('li', {}, '🦠 掃毒中心：Defender＋KicomAV＋內建規則、隔離區、掃描紀錄'),
        h('li', {}, '🛡️ 常駐偵測：開機項目、排程、連接埠、可疑連線、hosts、防毒狀態、新下載檔案'),
        h('li', {}, '🍯 蜜罐實驗室：只限本機／虛擬機隔離網路的假服務、模擬攻擊、即時紀錄與重播、統計、匯入 Cowrie／T-Pot'),
        h('li', {}, '🌍 威脅地圖：自己蜜罐的攻擊來源動畫，加上各大資安廠商的即時地圖'),
        h('li', {}, '🧪 練習模式：虛擬電腦（假的 C: 槽、程式、登錄）讓你放心練習清理、解除安裝與抓駭客')));
    },

    async shell() {
      const s = await P.get('shell_status');
      const btn = () => h('button', { class: s.installed ? '' : 'primary', onclick: async () => { try { const r = await P.api('shell_install', { on: !s.installed }); UI.toast(r.installed ? '右鍵選單已啟用' : '右鍵選單已移除', 'ok'); this.show('shell'); } catch (e) { UI.toast(e.message, 'err'); } } }, s.installed ? '移除右鍵選單' : '啟用右鍵選單');
      if (P.mac) {
        this.card('Finder 右鍵「快速動作」', h('p', {}, '開啟後，在 Finder 對檔案或資料夾按右鍵 →「快速動作」會出現：蜜罐觀測：病毒掃描、分析佔用空間、找大檔案、找重複檔案、釋放空間。'),
          h('p', { class: 'hint small' }, '沒看到的話：系統設定 → 鍵盤 → 鍵盤快速鍵 → 服務，勾選「蜜罐觀測：…」。'),
          h('div', { class: 'acts' }, s.installed ? h('span', { class: 'pill ok' }, '✅ 已啟用') : h('span', { class: 'pill' }, '未啟用'), btn()));
        this.card('Dock 與桌面', h('p', {}, '在桌面建立「資料助秘蜜罐觀測」的替身，也可以把程式拖到 Dock 固定。'),
          h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { try { await P.api('shortcut'); UI.toast('已在桌面建立替身', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '🖥 建立桌面替身')));
        return;
      }
      this.card('檔案總管右鍵選單', h('p', {}, '開啟後，在檔案總管按右鍵會出現蜜罐觀測的圖示「資料助秘：蜜罐觀測」：'),
        h('ul', { class: 'small' }, h('li', {}, '對磁碟（C:、D:…）：釋放空間、分析佔用空間、找大檔案、病毒掃描'),
          h('li', {}, '對資料夾或資料夾空白處：病毒掃描、分析佔用空間、找大檔案、找重複檔案'),
          h('li', {}, '對檔案：病毒掃描')),
        h('p', { class: 'hint small' }, 'Windows 11 的新式右鍵選單要先按「顯示其他選項」（或 Shift＋右鍵）才看得到。選單只裝在目前登入的使用者，不需要系統管理員權限。'),
        h('div', { class: 'acts' }, s.installed ? h('span', { class: 'pill ok' }, '✅ 已啟用') : h('span', { class: 'pill' }, '未啟用'), btn()));
      this.card('桌面捷徑與開機啟動', h('p', {}, '在桌面建立「資料助秘蜜罐觀測」的捷徑；想讓常駐偵測一開機就保護電腦，到「常駐偵測 → 偵測設定」打開「開機自動啟動」。'),
        h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { try { await P.api('shortcut'); UI.toast('已在桌面建立捷徑', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '🖥 建立桌面捷徑')));
    },

    async demo() {
      const out = h('div', { class: 'hint msg' });
      this.card('虛擬範例（練習與測試用）',
        h('p', {}, '一鍵建立練習用的資料，不會動到真的電腦：'),
        h('ul', {},
          h('li', {}, '🧪 虛擬電腦：假的 C: 槽（使用者暫存、瀏覽器快取、下載資料夾的舊安裝檔、大檔案、重複照片、資源回收筒），右上角切到「練習模式」就能放心清理'),
          h('li', {}, '🧪 6 個假的已安裝程式（含 AppData、開始功能表、登錄殘留），練習解除安裝與清殘留'),
          h('li', {}, '🧪 無害的「假病毒」（EICAR 測試檔、偽裝成 PDF 的程式），練習掃毒與隔離；「常駐偵測 → 模擬駭客事件」可以製造 9 種駭客行為'),
          h('li', {}, '📦 一週份的蜜罐攻擊範例資料（30 個國家，用 RFC 5737 文件專用 IP，網路上不存在），以及一份 cowrie.json 範例檔'),
          h('li', {}, '👤 範例帳號：demo_sec（資安主管）、demo_it（資訊人員）、demo_user（一般使用者），密碼都是 ', h('code', {}, 'demo123'))),
        h('div', { class: 'acts' },
          h('button', { class: 'primary', id: 'demoMake', onclick: async (e) => {
            const b = e.currentTarget; b.disabled = true; out.textContent = '';
            try {
              const r = await global.App.task('demo_make', {}, { box: out, title: '建立虛擬範例…' });
              out.textContent = '✅ 已建立虛擬電腦、' + r.apps + ' 個假程式、' + r.events + ' 筆蜜罐範例事件、' + (Array.isArray(r.users) ? r.users.length : r.users) + ' 個範例帳號。\ncowrie 範例檔：' + r.cowrie + '\n現在可以按右上角「🖥 這台電腦」切換到練習模式。';
              P.state.sandbox = true;
            } catch (er) { out.textContent = ''; UI.toast(er.message, 'err'); }
            b.disabled = false;
          } }, '建立／重建虛擬範例'),
          h('button', { onclick: async () => {
            if (!(await UI.confirm('清除虛擬電腦、範例帳號與蜜罐範例資料？（真正的資料不會被刪）', '清除'))) return;
            try { const r = await P.api('demo_clear'); P.state.sandbox = false; if (global.App.practice) global.App.setPractice(false, true); out.textContent = '已清除 ' + r.users + ' 個範例帳號與範例資料。'; } catch (e) { UI.toast(e.message, 'err'); }
          } }, '清除虛擬範例')), out);
    },

    async users() {
      const st = P.state || {};
      const list = h('div');
      this.card('使用者與權限', h('div', { class: 'acts' }, P.can('SYS', 2) ? h('button', { class: 'primary', onclick: () => this.editUser({ is_new: true, role: '一般使用者', perms: st.roles['一般使用者'], active: 1 }) }, '＋ 新增使用者') : null), list);
      const rows = await P.get('users');
      list.append(h('div', { class: 'tbl-wrap' }, h('table', { class: 'grid' }, h('tr', {}, ['帳號', '姓名', '角色', '部門', '狀態', '最近登入', ''].map((t) => h('th', {}, t))),
        rows.map((u) => h('tr', { class: u.demo ? 'demo' : '' }, h('td', {}, u.uid), h('td', {}, u.name + (u.demo ? '（範例）' : '')), h('td', {}, u.is_admin ? '系統管理員' : u.role), h('td', {}, u.dept),
          h('td', {}, u.active ? '啟用' : '停用'), h('td', {}, u.last_login), h('td', {}, P.can('SYS', 2) ? h('button', { class: 'small', onclick: () => this.editUser(u) }, '修改') : null))))));
    },
    editUser(u) {
      const st = P.state;
      const uid = h('input', { value: u.uid || '', placeholder: '帳號', disabled: !u.is_new });
      const name = h('input', { value: u.name || '', placeholder: '姓名' });
      const dept = h('input', { value: u.dept || '', placeholder: '部門' });
      const pw = h('input', { type: 'password', placeholder: u.is_new ? '密碼（至少 6 個字）' : '新密碼（不改請留白）' });
      const role = h('select', {}, Object.keys(st.roles).map((r) => h('option', { selected: r === (u.is_admin ? '系統管理員' : u.role) }, r)));
      const active = h('input', { type: 'checkbox', checked: u.active !== 0 });
      const perms = Object.assign({}, u.perms || st.roles[role.value]);
      const grid = h('table', { class: 'grid small' });
      const drawPerms = () => {
        grid.innerHTML = '';
        grid.append(h('tr', {}, h('th', {}, '功能'), ['無', '使用', '維護'].map((t) => h('th', {}, t))), st.funcs.map((f) => h('tr', { title: f.desc }, h('td', {}, f.name, h('div', { class: 'muted small' }, f.desc)),
          [0, 1, 2].map((l) => h('td', {}, h('input', { type: 'radio', name: 'p_' + f.id, checked: Number(perms[f.id] || 0) === l, onchange: () => { perms[f.id] = l; } }))))));
      };
      role.onchange = () => { Object.assign(perms, st.roles[role.value]); drawPerms(); };
      drawPerms();
      UI.dialog({ title: u.is_new ? '新增使用者' : '修改使用者', width: '640px', body: h('div', { class: 'form' }, uid, name, dept, pw, h('label', {}, '角色範本 ', role), h('label', { class: 'chk' }, active, '啟用'), grid),
        buttons: [!u.is_new ? { text: '刪除', onclick: async () => { if (!(await UI.confirm('刪除帳號 ' + u.uid + '？', '刪除'))) return false; try { await P.api('user_delete', { uid: u.uid }); this.show('users'); } catch (e) { UI.toast(e.message, 'err'); return false; } } } : null,
          { text: '取消' }, { text: '儲存', cls: 'primary', onclick: async () => {
            try { await P.api('user_save', { uid: uid.value, name: name.value, dept: dept.value, pw: pw.value, role: role.value, is_admin: role.value === '系統管理員', active: active.checked ? 1 : 0, perms, is_new: !!u.is_new }); UI.toast('已儲存', 'ok'); this.show('users'); }
            catch (e) { UI.toast(e.message, 'err'); return false; }
          } }].filter(Boolean) });
    },

    async company() {
      const c = await P.get('company');
      const name = h('input', { value: c.name, placeholder: '公司名稱' });
      const out = h('input', { value: c.out_dir, placeholder: c.default_out });
      this.card('公司設定', h('div', { class: 'form' }, h('label', {}, '公司名稱 ', name), h('label', {}, '匯出檔案資料夾（蜜罐紀錄 CSV、報表、範例、登錄備份） ', out)),
        h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { try { await P.api('company', { name: name.value, out_dir: out.value }); P.state.company = { name: name.value }; UI.toast('已儲存', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '儲存'),
          h('button', { onclick: async () => { const d = await P.pickFolder(out.value || c.default_out); if (d) out.value = d; } }, '選資料夾…')));
      this.card('備份與還原', h('p', {}, '備份會把帳號、權限、清理與移除紀錄、掃毒紀錄、常駐偵測警示、蜜罐紀錄存成一個 .sql.gz 檔。'),
        h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { try { const r = await P.api('backup'); UI.toast('已備份：' + r.paths[0], 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '💾 立即備份'),
          h('button', { onclick: async () => {
            const paths = await P.pickFiles('backup', false);
            if (!paths || !paths[0]) return;
            if (!(await UI.confirm('還原會用備份檔的內容取代目前的資料，確定嗎？', '還原'))) return;
            try { await P.api('restore', { path: paths[0] }); UI.toast('還原完成，請重新登入', 'ok'); setTimeout(() => location.reload(), 1500); } catch (e) { UI.toast(e.message, 'err'); }
          } }, '♻ 從備份還原')));
    },

    async audit() {
      const rows = await P.get('audit');
      this.card('操作紀錄（最近 400 筆）', h('div', { class: 'tbl-wrap' }, h('table', { class: 'grid' }, h('tr', {}, ['時間', '帳號', '動作', '對象', '內容'].map((t) => h('th', {}, t))),
        rows.map((r) => h('tr', {}, h('td', {}, r.at), h('td', {}, r.uid), h('td', {}, r.action), h('td', {}, r.target), h('td', { class: 'small' }, (r.detail || '').slice(0, 120)))))));
    },
  };
  global.App.register('admin', Page);
})(window);
