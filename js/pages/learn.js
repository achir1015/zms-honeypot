/* 教學：各平台怎麼釋放磁碟空間、移除 App、掃毒防駭；蜜罐 Cowrie 與 T-Pot 的架設步驟與安全隔離原則。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform;
  const App = global.App;

  const PLAT = [['win', '🪟 Windows 11'], ['mac', '🍎 macOS'], ['ios', '📱 iPhone／iPad'], ['android', '🤖 Android']];
  // 每一項：[標題, 說明, 指令（可省略）]
  const T = {
    space: {
      win: [
        ['開啟「儲存空間感知」', '設定 → 系統 → 儲存體 → 打開「儲存空間感知」，讓 Windows 定期自動刪暫存檔、清資源回收筒、把很久沒開的 OneDrive 檔案改成「只在線上」。'],
        ['清理建議', '設定 → 系統 → 儲存體 →「清理建議」：一次列出暫存檔、大型或未使用的檔案、已同步到雲端的檔案、沒在用的 App。'],
        ['磁碟清理（清理系統檔案）', '開始 → 輸入「磁碟清理」→ 選 C: →「清理系統檔案」，可以清掉 Windows Update 舊檔、Windows.old（升級後 10 天內可以退回舊版，之後可以刪）。'],
        ['用本程式一鍵清理', '「釋放空間 → 一鍵清理」：暫存檔、瀏覽器快取、縮圖快取、錯誤報告、當機傾印、開發工具快取（npm、pip、Gradle）、資源回收筒、下載資料夾的舊安裝檔。'],
        ['找出大檔案與重複檔', '「釋放空間 → 誰佔了空間」一層一層看哪個資料夾最大；「大檔案」找影片、ISO、舊備份；「重複檔案」找同樣的照片、文件。'],
        ['關閉休眠（進階）', '休眠檔 hiberfil.sys 大小約等於記憶體。不用「休眠」可以用系統管理員終端機關閉：', 'powercfg /hibernate off'],
        ['清理 WinSxS（進階）', '移除被新版取代的系統元件，通常可省 1～5 GB：', 'Dism.exe /Online /Cleanup-Image /StartComponentCleanup'],
      ],
      mac: [
        ['看看誰佔了空間', ' 選單 → 系統設定 → 一般 → 儲存空間：會依「應用程式、文件、照片、iCloud 雲碟、系統資料」分類，點 ⓘ 可以看明細並刪除。'],
        ['儲存在 iCloud／最佳化儲存空間', '同一頁打開「儲存在 iCloud」與「最佳化儲存空間」：舊的照片與文件只留在雲端，看過的 Apple TV 影片自動移除。'],
        ['自動清空垃圾桶', 'Finder → 設定 → 進階 → 勾選「30 天後從垃圾桶移除項目」。'],
        ['清除快取', 'Finder → 前往 → 前往檔案夾 → 輸入 ~/Library/Caches，可以刪除裡面各 App 的快取資料夾（程式會自動重建；不要刪整個 Library）。'],
        ['刪除 iPhone 舊備份', '系統設定 → 一般 → 儲存空間 →「iOS 檔案」，舊的 iPhone 備份與更新檔常常有幾十 GB。'],
        ['開發者：Xcode 與 Homebrew', 'Xcode 的 DerivedData、舊模擬器很大：', 'rm -rf ~/Library/Developer/Xcode/DerivedData && xcrun simctl delete unavailable && brew cleanup'],
      ],
      ios: [
        ['看看誰佔了空間', '設定 → 一般 → iPhone 儲存空間：上面是建議（卸載未使用的 App、檢視大型附件），下面是每個 App 用了多少。'],
        ['卸載未使用的 App', '同一頁打開「卸載未使用的 App」：很久沒用的 App 會被移除但保留資料，圖示還在，點一下就重新下載。'],
        ['照片與影片', '設定 → 照片 → 打開「iCloud 照片」並選「最佳化 iPhone 儲存空間」；照片 App →「最近刪除」要再清一次才會真的釋放。'],
        ['訊息與 LINE', '設定 → 訊息 →「保留訊息」改成 1 年；LINE → 設定 → 聊天 → 刪除資料（快取、照片、影片），常常可以省好幾 GB。'],
        ['Safari 與 App 快取', '設定 → Safari → 清除瀏覽紀錄和網站資料；很多 App（YouTube、Podcast）下載的離線內容要在 App 裡刪。'],
      ],
      android: [
        ['Files by Google 清理', '開啟「Files」App →「清理」：一次清垃圾檔案、重複檔、大型檔案、已備份的照片。'],
        ['看看誰佔了空間', '設定 → 儲存空間（三星：設定 → 電池與裝置維護 → 儲存空間），點分類可以直接刪除。'],
        ['清除 App 快取', '設定 → 應用程式 → 選 App → 儲存空間 →「清除快取」（不會刪掉帳號資料；「清除資料」才會重設 App）。'],
        ['Google 相簿', 'Google 相簿 → 個人頭像 →「釋出空間」：已備份到雲端的照片從手機移除。'],
        ['自動封存 App', '設定 → 應用程式 → 打開「自動封存應用程式」（Android 15 以上），很少用的 App 會被封存。'],
      ],
    },
    remove: {
      win: [
        ['設定裡解除安裝', '設定 → 應用程式 → 已安裝的應用程式 → 程式右邊「⋯」→ 解除安裝。'],
        ['用本程式解除安裝＋清殘留', '「移除程式」會列出傳統程式與 Microsoft Store App、依大小排序；解除安裝完成後幫你找留在 AppData、ProgramData、開始功能表、登錄的殘留，確認後再清掉（資料夾進資源回收筒、登錄先備份）。'],
        ['找以前移除的程式的殘留', '「移除程式 → 找殘留」輸入程式名稱，就算是以前用 Windows 移除的也找得到。'],
        ['關掉開機自動執行', '設定 → 應用程式 → 啟動，把不需要的關掉；工作管理員 → 啟動應用程式也可以。'],
        ['移除內建 App（進階）', '有些預先安裝的 App 可以用 PowerShell 移除（範例：移除「新聞」）：', 'Get-AppxPackage *BingNews* | Remove-AppxPackage'],
      ],
      mac: [
        ['從「應用程式」拖到垃圾桶', 'Finder → 應用程式 → 把 App 拖到垃圾桶（或按右鍵「丟到垃圾桶」）；從 App Store 下載的也可以在 Launchpad 長按圖示按 ✕。'],
        ['有自己的解除安裝程式的', 'Adobe、Microsoft Office、防毒軟體這類有「解除安裝程式」（在應用程式資料夾或安裝的 dmg 裡），要用它移除才乾淨。'],
        ['清殘留', '移除後的設定檔在 ~/Library/Application Support、~/Library/Preferences、~/Library/Caches、~/Library/LaunchAgents，可以搜尋 App 名稱刪除。'],
        ['登入項目', '系統設定 → 一般 → 登入項目與延伸功能：移除開機自動執行的項目，以及「允許在背景執行」裡不認識的。'],
      ],
      ios: [
        ['移除 App', '長按 App 圖示 →「移除 App」→「刪除 App」（「從主畫面移除」只是藏起來，空間不會釋放）。'],
        ['從儲存空間移除', '設定 → 一般 → iPhone 儲存空間 → 點 App →「卸載 App」（保留資料）或「刪除 App」（連資料一起刪）。'],
        ['描述檔與 VPN', '設定 → 一般 → VPN 與裝置管理：不認識的「描述檔」要刪除，駭客常用描述檔攔截網路流量。'],
      ],
      android: [
        ['解除安裝 App', '長按 App 圖示 →「解除安裝」，或設定 → 應用程式 → 選 App →「解除安裝」。'],
        ['停用預載 App', '不能解除安裝的系統 App 可以按「停用」，就不會在背景執行、也會移除更新檔。'],
        ['裝置管理員權限', '設定 → 安全性 → 裝置管理應用程式：不認識的要取消，有些惡意 App 拿到這個權限就移除不掉。'],
      ],
    },
    virus: {
      win: [
        ['Windows 安全性', '開始 → Windows 安全性 → 病毒與威脅防護：確認「即時保護」開啟、病毒碼是最新的；可以按「快速掃描」或「掃描選項 → 完整掃描」。'],
        ['離線掃描', '懷疑有很難清的病毒（rootkit）時：Windows 安全性 → 掃描選項 →「Microsoft Defender 離線版掃描」，會重新開機在 Windows 外面掃。'],
        ['用本程式掃毒', '「掃毒中心」可以同時用 Microsoft Defender、KicomAV 與內建規則（偽裝副檔名、反轉字元、藏巨集）；檔案總管右鍵也能掃。'],
        ['常駐偵測駭客', '「常駐偵測」在背景看開機項目、排程工作、開放的連接埠、可疑連線、hosts 檔、Defender 狀態、下載資料夾的新檔案，有變化就提醒。'],
        ['基本防駭設定', '開啟防火牆、不用時關掉遠端桌面、關閉 SMBv1、停用來賓帳戶、Windows Update 保持最新——首頁的「電腦健康檢查」會一項一項幫你看。'],
      ],
      mac: [
        ['內建 XProtect 與 Gatekeeper', 'macOS 會自動用 XProtect 擋已知惡意程式，Gatekeeper 只讓 App Store 與「已識別的開發者」的 App 執行。不要隨便按「強制打開」來路不明的 App。'],
        ['防火牆', '系統設定 → 網路 → 防火牆：打開，並在「選項」裡勾選「啟用隱形模式」。'],
        ['檢查登入項目與描述檔', '系統設定 → 一般 → 登入項目；系統設定 → 隱私權與安全性 → 描述檔：刪除不認識的。'],
        ['掃描', '可以用 Malwarebytes for Mac 等工具掃描；本程式的 Mac 版也會用內建規則掃。'],
      ],
      ios: [
        ['保持 iOS 最新', '設定 → 一般 → 軟體更新 → 打開自動更新。iPhone 沒有傳統病毒，主要風險是釣魚網站、假描述檔、被盜的 Apple 帳號。'],
        ['Safety Check（安全檢查）', '設定 → 隱私權與安全性 → 安全檢查：一次檢查誰能看你的位置、哪些 App 有權限、有哪些裝置登入你的帳號。'],
        ['鎖定模式', '如果你是高風險族群（記者、社運人士），設定 → 隱私權與安全性 → 鎖定模式，可以擋掉間諜軟體常用的攻擊管道。'],
      ],
      android: [
        ['Google Play 安全防護', 'Play 商店 → 個人頭像 → Play 安全防護 → 掃描。只從 Play 商店安裝 App，不要安裝來路不明的 APK。'],
        ['檢查權限', '設定 → 安全性與隱私權 → 權限管理員：看哪些 App 能讀簡訊、存取無障礙服務（盜帳號的 App 最愛要這個）。'],
        ['安全性更新', '設定 → 安全性 → 安全性更新；三星：設定 → 安全性與隱私權 → 裝置防護（內建 McAfee 掃描）。'],
      ],
    },
  };

  const Page = {
    async render(main, arg) {
      this._arg = arg || {};
      await App.subtabs(this, main, [['space', '💾 釋放磁碟空間'], ['remove', '🗑️ 移除程式／App'], ['virus', '🦠 掃毒與防駭'], ['honeypot', '🍯 蜜罐架設'], ['safety', '🔐 隔離與安全原則']], this._arg.sub || 'space');
    },
    platform() { return this._plat || (P.state && ['mac', 'ios', 'android'].includes(P.state.os) ? P.state.os : 'win'); },
    topic(body, key, title) {
      const plat = this.platform();
      body.append(h('div', { class: 'card' }, h('h2', {}, title),
        h('div', { class: 'plats' }, PLAT.map(([k, t]) => h('button', { class: k === plat ? 'on' : '', onclick: () => { this._plat = k; this.show(key); } }, t))),
        h('ol', { class: 'howto' }, T[key][plat].map(([t, d, c]) => h('li', {}, h('b', {}, t), h('p', {}, d), c ? App.cmd(c) : null)))));
      const jump = { space: ['clean', '🧹 用本程式釋放空間'], remove: ['apps', '🗑️ 用本程式移除程式'], virus: ['antivirus', '🦠 用本程式掃毒'] }[key];
      if (P.desktop && plat === (P.mac ? 'mac' : 'win')) body.append(h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: () => App.go(jump[0]) }, jump[1])));
    },
    space(body) { this.topic(body, 'space', '各平台怎麼釋放磁碟空間'); },
    remove(body) { this.topic(body, 'remove', '移除／解除應用程式，最後釋放空間'); },
    virus(body) { this.topic(body, 'virus', '掃描病毒與駭客、常駐偵測'); },
    honeypot(body) { this.honeypotGuide(body); },

    /** 蜜罐：Cowrie 與 T-Pot（規格書整理），honey.js 的「架設教學」也用這段 */
    honeypotGuide(body) {
      body.append(h('div', { class: 'card' }, h('h2', {}, '蜜罐（Honeypot）是什麼？'),
        h('p', {}, '蜜罐是一台「故意讓駭客攻擊」的假伺服器：看起來有漏洞、密碼很弱，駭客進來以後做的每一件事（猜了哪些密碼、打了什麼指令、想下載什麼病毒）都會被記錄下來。蜜罐上沒有真的資料，任何連線本來就不該出現，所以只要有人碰它，就是攻擊。'),
        h('table', { class: 'grid' }, h('tr', {}, h('th', {}, ''), h('th', {}, '🐄 Cowrie'), h('th', {}, '🍯 T-Pot')),
          h('tr', {}, h('td', {}, h('b', {}, '適合')), h('td', {}, '初學者，單一服務'), h('td', {}, '進階，一次跑二十幾種蜜罐')),
          h('tr', {}, h('td', {}, h('b', {}, '模擬')), h('td', {}, '中互動 SSH／Telnet：假的 Linux 命令列'), h('td', {}, 'SSH、網站、資料庫、工控、郵件…＋ Elastic Stack 視覺化')),
          h('tr', {}, h('td', {}, h('b', {}, '需求')), h('td', {}, '一台有 Docker 的電腦或虛擬機'), h('td', {}, 'Debian 12 虛擬機，8～16 GB 記憶體、128 GB 硬碟')),
          h('tr', {}, h('td', {}, h('b', {}, '看結果')), h('td', {}, 'cowrie.json 紀錄（可以匯入本程式）'), h('td', {}, 'https://<IP>:64297 的 Kibana 儀表板與攻擊地圖')))),
      h('div', { class: 'card' }, h('h2', {}, '方案一：Cowrie（Docker，最容易）'),
        h('ol', { class: 'howto' },
          h('li', {}, h('b', {}, '在虛擬機裝 Docker'), h('p', {}, '建議在 VirtualBox／Hyper-V 建一台 Ubuntu 虛擬機，網路設成「僅限主機（Host-Only）」或「內部網路」，不要用橋接。'), App.cmd('sudo apt update && sudo apt install -y docker.io')),
          h('li', {}, h('b', {}, '啟動 Cowrie'), h('p', {}, '把容器的 2222（SSH）、2223（Telnet）對應到虛擬機上：'), App.cmd('docker run -d --name cowrie -p 2222:2222 -p 2223:2223 cowrie/cowrie:latest')),
          h('li', {}, h('b', {}, '自己模擬攻擊'), h('p', {}, '從主機（或另一台虛擬機）連進去，隨便輸入帳號密碼，進去後打幾個指令：'), App.cmd('ssh -p 2222 root@<虛擬機的IP>')),
          h('li', {}, h('b', {}, '看紀錄'), h('p', {}, '即時看紀錄，或把 cowrie.json 複製出來匯入本程式分析：'), App.cmd('docker logs -f cowrie'), App.cmd('docker cp cowrie:/cowrie/cowrie-git/var/log/cowrie/cowrie.json ./cowrie.json')))),
      h('div', { class: 'card' }, h('h2', {}, '方案二：T-Pot（Telekom Security，全方位）'),
        h('ol', { class: 'howto' },
          h('li', {}, h('b', {}, '準備 Debian 12 虛擬機'), h('p', {}, '記憶體 8～16 GB、硬碟 128 GB 以上；用一般使用者登入（不要用 root）。')),
          h('li', {}, h('b', {}, '下載並安裝'), App.cmd('git clone https://github.com/telekom-security/tpotce && cd tpotce && ./install.sh'), h('p', { class: 'small' }, '安裝時選「Standard／Hive」，設定網頁管理員帳號密碼，完成後重新開機。注意：安裝後 SSH 管理埠會改成 64295。')),
          h('li', {}, h('b', {}, '看儀表板'), h('p', {}, '瀏覽器打開 https://<虛擬機IP>:64297，登入後可以看 Kibana 儀表板與即時攻擊地圖（Attack Map）。')),
          h('li', {}, h('b', {}, '帶回紀錄'), h('p', {}, 'T-Pot 裡的 Cowrie 紀錄在 ~/tpotce/data/cowrie/log/cowrie.json，可以匯入本程式。')))),
      P.desktop ? h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: () => App.go('honey', { sub: P.desktop ? 'control' : 'sim' }) }, '🍯 先用本程式的內建蜜罐練習')) : null);
    },
    safety(body) {
      body.append(h('div', { class: 'card note' }, h('h2', {}, '🔐 安全隔離原則（一定要看）'),
        h('p', {}, h('b', {}, '千萬不要直接把蜜罐暴露在家庭或公司的主內網中。'), '最安全且容易上手的做法，是先在「完全隔離的虛擬機網路」裡搭建並自己模擬攻擊。'),
        h('ol', { class: 'howto' },
          h('li', {}, h('b', {}, '使用完全隔離的虛擬機網路'), h('p', {}, 'VirtualBox 選「僅限主機介面卡」或「內部網路」；Hyper-V 用「內部」或「私人」虛擬交換器。蜜罐被攻破時，駭客只能待在虛擬機裡，碰不到家裡其他電腦、NAS、監視器。')),
          h('li', {}, h('b', {}, '不要在家用路由器開 DMZ 或通訊埠轉送到蜜罐'), h('p', {}, '一旦蜜罐被當成跳板，駭客就能直接掃描並攻擊同一個網路裡的所有裝置。')),
          h('li', {}, h('b', {}, '想觀察真正的網路攻擊：用雲端 VPS'), h('p', {}, '在 AWS、GCP、Linode 等雲端租一台獨立的主機架 T-Pot，與家裡的網路完全分開。用完記得關機，避免被拿去攻擊別人。')),
          h('li', {}, h('b', {}, '真正的管理埠只開放給自己的 IP'), h('p', {}, '在雲端的安全群組（Security Group）設定：T-Pot 的 64295（SSH 管理）與 64297（網頁儀表板）只允許你自己的 IP 連線；其他蜜罐連接埠才對外開放。')),
          h('li', {}, h('b', {}, '蜜罐裡不放任何真的資料'), h('p', {}, '不要用真的帳號密碼、不要掛載主機的資料夾、不要共用剪貼簿與拖放。')),
          h('li', {}, h('b', {}, '本程式的內建蜜罐怎麼保護你'), h('p', {}, '只能聽「127.0.0.1（本機）」或「虛擬機隔離網路卡」，拒絕 0.0.0.0；駭客的 wget／curl 只記下網址、不會真的下載；模擬攻擊從 127.0.1.x 出發，封包不會離開電腦。')))));
    },
  };
  App.register('learn', Page);
})(window);
