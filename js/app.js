/* 主程式：登入（電腦版）、上方分頁、練習模式切換、背景工作進度、右鍵選單動作、警示提醒、版本更新。 */
(function (global) {
  'use strict';
  const { $, h } = global.UI;
  const P = global.Platform;
  const UI = global.UI;

  const App = { pages: {}, cur: null, curName: '', practice: false };
  const TABS = [
    ['home', '🏠 首頁', null], ['clean', '🧹 釋放空間', 'CLEAN'], ['apps', '🗑️ 移除程式', 'APPS'], ['antivirus', '🦠 掃毒中心', 'SCAN'],
    ['guard', '🛡️ 常駐偵測', 'GUARD'], ['honey', '🍯 蜜罐實驗室', 'HONEY'], ['map', '🌍 威脅地圖', null], ['learn', '📚 教學', null],
    ['admin', '⚙️ 系統', null],
  ];
  const DESK_ONLY = ['clean', 'apps', 'antivirus', 'guard'];   // 要動到真的電腦：只有電腦版

  App.register = (name, page) => { App.pages[name] = page; };

  App.go = async function (name, arg) {
    if (App.cur && App.cur.leave) { try { App.cur.leave(); } catch (e) { /* 離開頁面時的清理錯誤不影響切換 */ } }
    if (!P.desktop && DESK_ONLY.includes(name)) name = 'learn';
    const page = App.pages[name] || App.pages.home;
    App.cur = page; App.curName = name;
    document.body.dataset.page = name;
    UI.$$('#tabs button').forEach((b) => { b.classList.toggle('on', b.dataset.p === name); if (b.dataset.p === name) b.scrollIntoView({ block: 'nearest', inline: 'nearest' }); });
    const main = $('#main');
    main.innerHTML = '';
    main.scrollTop = 0;
    try { await page.render(main, arg); } catch (e) { console.error(e); main.append(h('div', { class: 'card err' }, '畫面載入失敗：' + e.message)); }
    if (location.hash.slice(1) !== name) history.replaceState(null, '', '#' + name);
  };
  /** 重新畫目前這一頁（切換練習模式後） */
  App.reload = () => App.go(App.curName || 'home', App.cur && App.cur.sub ? { sub: App.cur.sub } : undefined);

  function buildTabs() {
    const nav = $('#tabs');
    nav.innerHTML = '';
    if (!nav._wheel) {
      nav._wheel = true;
      nav.addEventListener('wheel', (e) => { if (nav.scrollWidth > nav.clientWidth && Math.abs(e.deltaY) > Math.abs(e.deltaX)) { nav.scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });
    }
    for (const [p, label, func] of TABS) {
      if (func && !P.can(func, 1)) continue;
      if (!P.desktop && DESK_ONLY.includes(p)) continue;
      nav.append(h('button', { 'data-p': p, onclick: () => App.go(p) }, label, p === 'guard' ? h('span', { class: 'badge-n hide', id: 'alertBadge' }) : null,
        p === 'honey' ? h('span', { class: 'dot hide', id: 'honeyDot', title: '蜜罐執行中' }) : null));
    }
    const u = $('#btnUser');
    if (P.desktop && P.user) {
      u.textContent = '👤 ' + P.user.name;
      u.onclick = () => UI.menu(u, [
        { text: '修改密碼', run: changePw },
        { text: '登出', run: () => logout(false) },
        { text: '登出並取消「記住我」', run: () => logout(true) },
      ]);
    } else {
      u.textContent = P.mobileApp ? '📱 手機版' : '🌐 線上版';
      u.onclick = () => App.go('admin');
    }
    const pb = $('#btnPractice');
    pb.classList.toggle('hide', !P.desktop);
    pb.onclick = () => App.setPractice(!App.practice);
    $('#practiceOff').onclick = () => App.setPractice(false);
    paintPractice();
  }

  // ---------------------------------------------------------------- 練習模式（虛擬電腦）
  App.setPractice = async function (on, silent) {
    if (on && P.state && !P.state.sandbox) {
      const st = await P.get('state').catch(() => ({}));
      if (!st.sandbox) {
        if (P.can('SYS', 2)) {
          if (await UI.confirm('還沒有建立練習用的「虛擬電腦」。要現在到「系統 → 虛擬範例」一鍵建立嗎？（大約 10 秒，不會動到真的電腦）', '去建立')) App.go('admin', 'demo');
        } else UI.alert('還沒有建立練習用的虛擬電腦，請系統管理員到「系統 → 虛擬範例」建立。');
        return;
      }
      P.state.sandbox = true;
    }
    App.practice = !!on;
    sessionStorage.setItem('hp_practice', App.practice ? '1' : '');
    paintPractice();
    if (!silent) { UI.toast(App.practice ? '🧪 已切換到練習模式（虛擬電腦）' : '🖥 已回到真的電腦', 'ok'); App.reload(); }
  };
  function paintPractice() {
    const pb = $('#btnPractice');
    pb.textContent = App.practice ? '🧪 練習模式' : '🖥 這台電腦';
    pb.classList.toggle('on', App.practice);
    $('#practiceBar').classList.toggle('hide', !App.practice);
    document.body.classList.toggle('practice', App.practice);
  }
  /** API 參數加上 practice */
  App.body = (extra) => Object.assign({ practice: App.practice }, extra || {});

  // ---------------------------------------------------------------- 背景工作
  /**
   * 執行要花時間的工作：API 回傳 {task}，每 0.6 秒問一次進度。
   * opts.box：顯示進度的元素（沒有就跳出等待視窗，可以取消）。
   */
  App.task = async function (name, body, opts = {}) {
    const r = await P.api(name, body);
    if (!r || !r.task) return r;
    let box = opts.box, close = null, cancelled = false;
    const bar = h('div', { class: 'prog-bar' }, h('i', { style: { width: '2%' } }));
    const msg = h('div', { class: 'small muted' }, '開始…');
    const cancel = h('button', { class: 'small', onclick: () => { cancelled = true; P.api('task_cancel', { id: r.task }); msg.textContent = '取消中…'; } }, '取消');
    const ui = h('div', { class: 'taskui' }, h('div', { class: 'row-flex' }, h('b', { class: 'grow' }, opts.title || '處理中…'), cancel), bar, msg);
    if (box) { box.innerHTML = ''; box.append(ui); } else close = UI.dialog({ title: '⏳ 請稍候', body: ui, buttons: [], modal: true, width: '480px' });
    try {
      for (;;) {
        await new Promise((res) => setTimeout(res, 600));
        const t = await P.get('task', { id: r.task });
        bar.firstChild.style.width = Math.round((t.progress || 0) * 100) + '%';
        if (t.msg) msg.textContent = t.msg + '（' + t.secs + ' 秒）';
        if (t.status === 'done') return t.result;
        if (t.status === 'failed') throw new Error(t.error || '失敗');
        if (t.status === 'cancelled') throw new Error(cancelled ? '已取消' : '工作被停止了');
      }
    } finally {
      if (close) close();
      else if (box) box.innerHTML = '';
    }
  };

  async function changePw() {
    const o = h('input', { type: 'password', placeholder: '舊密碼' }), n = h('input', { type: 'password', placeholder: '新密碼（至少 6 個字）' });
    UI.dialog({ title: '修改密碼', body: h('div', { class: 'form' }, o, n), buttons: [{ text: '取消' }, { text: '儲存', cls: 'primary', onclick: async () => {
      try { await P.api('password', { old: o.value, new: n.value }); UI.toast('密碼已更新', 'ok'); } catch (e) { UI.toast(e.message, 'err'); return false; }
    } }] });
  }
  async function logout(forget) {
    await P.api('logout', { forget }).catch(() => 0);
    P.setSession(''); P.user = null;
    sessionStorage.setItem('hp_noauto', '1');
    location.reload();
  }

  // ---------------------------------------------------------------- 電腦版：等資料庫、建立管理員、登入
  async function waitReady() {
    const msg = $('#splashMsg');
    for (let i = 0; i < 400; i++) {
      try {
        const st = await P.get('state');
        P.state = st;
        if (st.error) { msg.textContent = st.error; return null; }
        if (st.ready) return st;
        msg.textContent = i > 6 ? '第一次使用要建立資料庫，大約 20～30 秒，請稍候…' : '資料庫啟動中…';
      } catch (e) { msg.textContent = e.message; }
      await new Promise((r) => setTimeout(r, 600));
    }
    return null;
  }
  function loginDialog(st) {
    return new Promise((resolve) => {
      const setup = !st.has_users;
      const uid = h('input', { placeholder: '帳號', value: setup ? 'admin' : (st.last_user || '') });
      const name = h('input', { placeholder: '姓名' });
      const pw = h('input', { type: 'password', placeholder: setup ? '密碼（至少 6 個字）' : '密碼' });
      const rem = h('input', { type: 'checkbox', checked: true });
      const err = h('div', { class: 'err-msg' });
      const go = async () => {
        try {
          const r = await P.api(setup ? 'setup' : 'login', { uid: uid.value, name: name.value || uid.value, pw: pw.value, remember: rem.checked });
          P.setSession(r.session); P.user = r.user; sessionStorage.removeItem('hp_noauto'); close(); resolve(r.user);
        } catch (e) { err.textContent = e.message; }
      };
      pw.addEventListener('keydown', (e) => { if (e.key === 'Enter') go(); });
      const body = h('div', { class: 'form login' },
        h('div', { class: 'login-logo' }, h('img', { src: 'icons/icon-192.png', alt: '' }), h('div', {}, h('b', {}, '資料助秘蜜罐觀測'), h('small', {}, 'v' + global.HP_VERSION))),
        setup ? h('p', { class: 'hint' }, '第一次使用：請建立系統管理員帳號。之後可以在「系統」新增同事的帳號與權限，或一鍵建立「虛擬範例」練習。') : null,
        uid, setup ? name : null, pw,
        h('label', { class: 'small' }, rem, ' 這台電腦記住我（從檔案總管右鍵叫出時不用再登入）'), err,
        !setup ? h('p', { class: 'hint small' }, '想先試用？請管理員在「系統 → 虛擬範例」建立範例帳號（demo_user／demo123）。') : null);
      const close = UI.dialog({ title: setup ? '建立系統管理員' : '登入', body, modal: true, width: '440px', buttons: [{ text: setup ? '建立並登入' : '登入', cls: 'primary', onclick: () => { go(); return false; } }] });
      setTimeout(() => (setup || uid.value ? pw : uid).focus(), 60);
    });
  }

  global.__zmsBack = function () {
    if (global.Guide && global.Guide.running && global.Guide.running()) { global.Guide.stop(); return true; }
    const dl = document.querySelectorAll('.dlg-back');
    if (dl.length) { const x = dl[dl.length - 1].querySelector('.dlg-x'); if (x) { x.click(); return true; } return false; }
    if (App.curName && App.curName !== 'home') { App.go('home'); return true; }
    return false;
  };
  global.__zmsPause = function () { if (global.Guide) global.Guide.stop(); };

  App.start = async function () {
    document.title = '資料助秘蜜罐觀測';
    if (P.desktop) {
      const st = await waitReady();
      if (!st) return;
      if (st.user && P.sid) P.user = st.user;
      else {
        let ok = false;
        if (st.remember_user && !sessionStorage.getItem('hp_noauto')) {
          try { const r = await P.api('login_auto'); P.setSession(r.session); P.user = r.user; ok = true; } catch (e) { /* 改用輸入密碼 */ }
        }
        if (!ok) await loginDialog(st);
      }
      P.state = await P.get('state');
      P.onLoggedOut = () => { UI.toast('登入已過期，請重新登入', 'err'); setTimeout(() => location.reload(), 1500); };
      App.practice = sessionStorage.getItem('hp_practice') === '1' && !!P.state.sandbox;
    } else {
      P.state = await P.get('state');
      if ('serviceWorker' in navigator && !P.mobileApp && location.protocol === 'https:') navigator.serviceWorker.register('sw.js').catch(() => 0);
    }
    $('#splash').remove();
    buildTabs();
    const first = (location.hash.slice(1) || 'home').split('/')[0];
    await App.go(App.pages[first] ? first : 'home');
    if (P.desktop) { setInterval(pollShell, 1000); setInterval(pollAlerts, 4000); pollAlerts(); }
    setTimeout(App.checkUpdate, 3000);
    setTimeout(() => global.Guide && global.Guide.autoStart(), 1200);
  };

  // ---------------------------------------------------------------- 警示提醒（常駐偵測）
  let lastAlert = -1;
  App.alertListeners = new Set();
  async function pollAlerts() {
    if (!P.user) return;
    try {
      const s = await P.get('stats');
      const b = $('#alertBadge');
      if (b) { b.textContent = s.alerts_danger ? '!' + s.alerts_danger : s.alerts_open; b.classList.toggle('hide', !s.alerts_open); b.classList.toggle('danger', !!s.alerts_danger); }
      const d = $('#honeyDot');
      if (d) d.classList.toggle('hide', !(s.honey && s.honey.running));
      if (P.can('GUARD', 1)) {
        const list = await P.get('alerts', { limit: 10, since: Math.max(0, lastAlert) });
        if (lastAlert >= 0) {
          list.slice().reverse().forEach((a) => {
            if (a.level === 'danger' || a.level === 'warn') UI.toast((a.level === 'danger' ? '🚨 ' : '⚠️ ') + a.title + (a.practice ? '（練習）' : ''), a.level === 'danger' ? 'err' : '');
          });
        }
        if (list.length) lastAlert = Math.max(lastAlert, ...list.map((a) => a.id));
        else if (lastAlert < 0) lastAlert = 0;
        if (list.length) App.alertListeners.forEach((fn) => { try { fn(list); } catch (e) { console.error(e); } });
      }
      App.lastStats = s;
    } catch (e) { /* 程式關閉中 */ }
  }

  // ---------------------------------------------------------------- 右鍵選單、拖放
  let polling = false;
  async function pollShell() {
    if (polling || !P.user) return;
    polling = true;
    try {
      const list = await P.get('shell_poll');
      for (const x of list || []) await App.handleShell(x.action, x.paths);
    } catch (e) { /* 程式關閉中 */ } finally { polling = false; }
  }

  /** 檔案總管右鍵「資料助秘：蜜罐觀測」的動作（一律對真的電腦） */
  App.handleShell = async function (action, paths) {
    if (App.practice) await App.setPractice(false, true);
    try {
      if (action === 'scan') return App.go('antivirus', { scan: paths });
      if (action === 'space') return App.go('clean', { sub: 'space', path: paths[0] });
      if (action === 'big') return App.go('clean', { sub: 'big', roots: paths });
      if (action === 'dups') return App.go('clean', { sub: 'dups', roots: paths });
      if (action === 'clean') return App.go('clean', { sub: 'quick', auto: true });
    } catch (e) { UI.toast(e.message, 'err'); }
  };
  /** 從檔案總管拖進視窗 */
  App.onDrop = async function (paths) {
    if (!paths || !paths.length) return;
    if (App.cur && App.cur.onDrop && App.cur.onDrop(paths) !== false) return;
    if (paths.length === 1 && /\.json(\.gz)?$/i.test(paths[0]) && P.can('HONEY', 1)) return App.go('honey', { sub: 'import', path: paths[0] });
    return App.go('antivirus', { scan: paths });
  };

  /** 版本更新：電腦版問程式核心（GitHub Releases）；線上版比對 version.json；手機 App 查 Release 檔案 */
  App.checkUpdate = async function (manual) {
    try {
      let info = null;
      if (P.desktop) {
        const r = await P.get('update_check');
        if (!r.latest && r.info) info = { version: r.info.version, notes: r.info.notes, install: P.can('SYS', 2) && !!r.info.name, page: r.info.page };
        else if (manual) UI.toast(r.note || '已經是最新版（' + r.current + '）', 'ok');
      } else if (P.mobileApp) {
        const r = await fetch('https://api.github.com/repos/achir1015/zms-honeypot/releases/latest').then((x) => x.json());
        const v = (r.tag_name || '').replace(/^v/, '');
        const want = P.ios ? 'ZMSHoneypot-ios.ipa' : '-android.apk';
        if (v && newer(v, global.HP_VERSION) && (r.assets || []).some((a) => a.name.includes(want))) info = { version: v, notes: r.body || '', page: P.ios ? 'https://achir1015.github.io/zms-honeypot/ios/' : r.html_url };
        else if (manual) UI.toast('已經是最新版（' + global.HP_VERSION + '）', 'ok');
      } else {
        const r = await fetch('version.json', { cache: 'no-store' }).then((x) => x.json());
        if (newer(r.version, global.HP_VERSION)) info = { version: r.version, notes: '線上版重新整理就會更新', reload: true };
        else if (manual) UI.toast('已經是最新版（' + global.HP_VERSION + '）', 'ok');
      }
      if (info) showUpdate(info);
    } catch (e) { if (manual) UI.toast('無法檢查更新：' + e.message, 'err'); }
  };
  function newer(a, b) {
    const x = String(a).split('.').map(Number), y = String(b).split('.').map(Number);
    for (let i = 0; i < 3; i++) { if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0); }
    return false;
  }
  function showUpdate(info) {
    const btns = [{ text: '稍後' }];
    if (info.reload) btns.push({ text: '立即更新', cls: 'primary', onclick: () => location.reload(true) });
    else if (info.install) btns.push({ text: '下載並安裝', cls: 'primary', onclick: async () => {
      UI.toast('下載中，完成後會自動關閉並安裝新版…', 'ok');
      try { await P.api('update_install'); } catch (e) { UI.toast(e.message, 'err'); }
    } });
    else if (info.page) btns.push({ text: '前往下載', cls: 'primary', onclick: () => P.openUrl(info.page) });
    UI.dialog({ title: '🎉 有新版本 ' + info.version, body: h('div', {}, h('p', {}, '目前版本 ' + global.HP_VERSION + '，可以更新到 ' + info.version + '。'), h('pre', { class: 'notes' }, (info.notes || '').slice(0, 1500))), buttons: btns });
  }

  // ---------------------------------------------------------------- 共用小元件
  /** 子分頁列：tabs=[[key, 文字]]，回傳 { bar, body, show(k) } */
  App.subtabs = function (page, main, tabs, first) {
    const bar = h('div', { class: 'subtabs' }, tabs.map(([k, t]) => h('button', { 'data-s': k, onclick: () => page.show(k) }, t)));
    const body = h('div');
    main.append(bar, body);
    page.bar = bar; page.body = body;
    page.show = async function (k, arg) {
      if (!tabs.some((t) => t[0] === k)) k = tabs[0][0];
      page.sub = k;
      if (page.stopTimers) page.stopTimers();
      UI.$$('button', bar).forEach((b) => b.classList.toggle('on', b.dataset.s === k));
      body.innerHTML = '';
      try { await page[k](body, arg); } catch (e) { console.error(e); body.append(h('div', { class: 'card err' }, e.message)); }
    };
    return page.show(first, page._arg);
  };
  App.card = (parent, title, ...kids) => { const c = h('div', { class: 'card' }, title ? h('h2', {}, title) : null, ...kids); parent.append(c); return c; };
  /** 長條（比例） */
  App.bar = (v, max, cls) => h('div', { class: 'hbar ' + (cls || '') }, h('i', { style: { width: Math.max(1, Math.round((v * 100) / Math.max(1, max))) + '%' } }));
  /** 統計清單：[{k, n}] → 橫條 */
  App.topList = (rows, fmt) => {
    const max = Math.max(1, ...rows.map((r) => r.n));
    if (!rows.length) return h('p', { class: 'muted small' }, '還沒有資料');
    return h('div', { class: 'toplist' }, rows.map((r) => h('div', { class: 'tl' }, h('span', { class: 'k', title: r.k }, fmt ? fmt(r) : r.k), App.bar(r.n, max), h('b', {}, r.n))));
  };
  App.copy = async (t) => {
    try { if (P.desktop) await P.api('copy_text', { text: t }); else await navigator.clipboard.writeText(t); UI.toast('已複製', 'ok'); } catch (e) { UI.toast('無法複製：' + e.message, 'err'); }
  };
  /** 指令框（可以複製） */
  App.cmd = (text, note) => h('div', { class: 'cmdbox' }, h('pre', {}, text), h('button', { class: 'small', onclick: () => App.copy(text) }, '📋 複製'), note ? h('div', { class: 'small muted' }, note) : null);
  App.pickRow = function (onAdd, opts = {}) {
    return h('div', { class: 'row-flex' },
      opts.file === false ? null : h('button', { onclick: async () => { const r = await P.pickFiles(opts.kind || 'any', true); if (r.length) onAdd(r); } }, opts.fileText || '➕ 選擇檔案'),
      opts.folder === false ? null : h('button', { onclick: async () => { const r = await P.pickFolder(); if (r) onAdd([r]); } }, opts.folderText || '📁 選擇資料夾'),
      h('span', { class: 'hint small' }, opts.hint || '也可以直接把檔案從檔案總管拖進來'));
  };
  App.err = (e) => UI.toast(e.message || String(e), 'err');
  /** 練習模式：把虛擬電腦的實際路徑顯示成「C:\…」 */
  App.disp = (p) => {
    const root = P.state && P.state.sandbox_root && P.state.sandbox_root.replace(/\//g, '\\');
    p = String(p || '').replace(/\//g, '\\');
    if (!root || p.toLowerCase().indexOf(root.toLowerCase()) !== 0) return p;
    const rest = p.slice(root.length).replace(/^[\\/]+/, '');
    return rest.replace(/^([A-Za-z])([\\/]|$)/, '$1:\\') || '（虛擬電腦）';
  };

  // macOS 電腦版：功能頁的 Windows 用語換成 Mac 用語（練習模式是虛擬 Windows 電腦，保留原本用語；教學頁各平台分開寫，不換）
  const MAC_WORDS = [['資源回收筒', '垃圾桶'], ['檔案總管', 'Finder'], ['工作列', 'Dock'], ['系統管理員身分執行', '系統管理員權限執行']];
  const MAC_PAGES = ['home', 'clean', 'apps', 'antivirus', 'guard', 'admin'];
  function macWords(root) {
    if (!P.mac || !P.desktop || App.practice || !MAC_PAGES.includes(document.body.dataset.page)) return;
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      let t = n.nodeValue;
      if (!/資源回收筒|檔案總管|工作列|系統管理員身分執行/.test(t)) continue;
      MAC_WORDS.forEach(([a, b]) => { t = t.split(a).join(b); });
      n.nodeValue = t;
    }
  }
  new MutationObserver((ms) => { for (const m of ms) m.addedNodes.forEach((x) => { if (x.nodeType === 1) macWords(x); else if (x.nodeType === 3 && x.parentNode) macWords(x.parentNode); }); })
    .observe(document.documentElement, { childList: true, subtree: true });

  global.App = App;
})(window);
