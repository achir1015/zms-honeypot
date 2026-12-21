/* 語音動態教學的課程：每一句都有預先用真人聲音樣本產生的 assets/voice/<id>-<第幾句>.mp3（tools/make_voice.py）。
 * do：go:頁面:子分頁（切換畫面）、sub:子分頁、click:選擇器；sel：要框起來的元素；voice：沿用別課已經產生的語音檔（同一句話）。 */
window.HP_LESSONS = [
  {
    id: 'intro', title: '認識蜜罐觀測', desc: '首頁、練習模式、安全提醒', only: 'desktop',
    steps: [
      { do: 'go:home', sel: '.hp-hero', say: '歡迎使用資料助秘蜜罐觀測，我是小柯。這個程式可以幫你釋放磁碟空間、移除程式、掃毒、常駐偵測駭客，還可以建立蜜罐，看清楚駭客怎麼攻擊。' },
      { sel: '#btnPractice', say: '右上角這個按鈕可以切換到練習模式。練習模式操作的是程式裡的虛擬電腦，清理、解除安裝、駭客事件都是假的，可以放心練習。' },
      { sel: '#homeQuick', say: '這裡是快速開始，一鍵釋放空間、移除程式、快速掃毒、常駐偵測、蜜罐實驗室和威脅地圖，都可以從這裡進去。' },
      { sel: '#btnHealth', say: '按電腦健康檢查，會幫你看防毒、防火牆、遠端桌面、老舊的 SMB 協定、開放的連接埠和磁碟剩餘空間，最後給你一個分數。' },
      { sel: '.card.note', say: '最重要的提醒：千萬不要把蜜罐直接暴露在家裡或公司的內網。本程式的蜜罐只能聽本機或虛擬機的隔離網路。' },
    ],
  },
  {
    id: 'clean', title: '釋放磁碟空間', desc: '一鍵清理、誰佔了空間、大檔案、重複檔', only: 'desktop',
    steps: [
      { do: 'go:clean:quick', sel: '#tabs [data-p=clean]', say: '先來釋放磁碟空間。點上面的釋放空間。' },
      { sel: '#btnAnalyze', say: '按分析可以清理的空間，程式會算出暫存檔、瀏覽器快取、縮圖快取、資源回收筒、下載資料夾的舊安裝檔各有多大。' },
      { sel: '.subtabs [data-s=space]', say: '誰佔了空間，會列出每個資料夾的大小，可以一層一層往下點，很快就知道空間被誰吃掉了。' },
      { sel: '.subtabs [data-s=big]', say: '大檔案和重複檔案，可以找出很久以前的影片、光碟映像和重複的照片，勾選後移到資源回收筒，需要時還能還原。' },
      { sel: '.subtabs [data-s=tools]', say: '系統工具裡有 Windows 內建的儲存空間感知、磁碟清理和啟動應用程式，需要系統管理員的清理也可以在這裡做。' },
    ],
  },
  {
    id: 'apps', title: '移除程式與殘留', desc: '解除安裝後，把留下來的檔案和登錄清乾淨', only: 'desktop',
    steps: [
      { do: 'go:apps:list', sel: '#tabs [data-p=apps]', say: '再來是移除程式。這裡會列出電腦裡所有已安裝的程式，包括 Microsoft Store 的 App，可以依大小排序。' },
      { sel: 'table.apps', say: '按解除安裝，會先執行程式自己的解除安裝程式。完成以後，小柯會幫你找它留在 AppData、開始功能表和登錄的殘留。' },
      { sel: '.subtabs [data-s=left]', say: '以前移除過的程式也可以到找殘留，輸入程式名稱就找得到。資料夾會移到資源回收筒，登錄會先備份再刪。' },
    ],
  },
  {
    id: 'virus', title: '掃毒與常駐偵測', desc: '快速掃描、隔離區、模擬駭客事件', only: 'desktop',
    steps: [
      { do: 'go:antivirus:scan', sel: '#btnQuickScan', say: '掃毒中心的快速掃描，會檢查下載、桌面、暫存和開機資料夾，這些是駭客最常放東西的地方。同時用 Defender、KicomAV 和內建規則。' },
      { do: 'go:guard:alerts', sel: '#tabs [data-p=guard]', say: '常駐偵測會在背景一直看電腦有沒有被改：新的開機項目、排程工作、後門連接埠、hosts 檔、防毒被關掉，或是下載了偽裝的程式。' },
      { do: 'sub:hack', sel: '.quick-grid', say: '想看看它抓不抓得到？到模擬駭客事件，每個按鈕都會在虛擬電腦裡做一件駭客會做的事，然後立刻檢查。' },
      { do: 'sub:alerts', sel: '#btnGuardCheck', say: '回到警示清單，就能看到剛剛的事件。危險的開機項目可以直接停用，可疑的檔案可以關進隔離區。' },
    ],
  },
  {
    id: 'honey', title: '蜜罐實驗室', desc: '開蜜罐、模擬攻擊、看紀錄與重播', only: 'desktop',
    steps: [
      { do: 'go:honey', sel: '#tabs [data-p=honey]', say: '蜜罐是一台故意讓駭客攻擊的假伺服器，看起來有漏洞，駭客進來以後做的每一件事都會被記錄下來。' },
      { do: 'go:honey:control', sel: '#btnHoneyStart', say: '按啟動蜜罐，假的 SSH、Telnet、網站、FTP、遠端桌面和資料庫服務就會開始等人上門。為了安全，只能聽本機或虛擬機的隔離網路。' },
      { do: 'sub:sim', sel: '.quick-grid', say: '模擬攻擊會扮演世界各地的駭客，攻擊你自己的蜜罐：SSH 字典攻擊、Mirai 殭屍網路、網站漏洞掃描都有。封包不會離開你的電腦。' },
      { do: 'sub:live', sel: '.tbl-wrap:has(> table.live)', say: '即時紀錄會一直更新。點任何一列，可以重播那次連線：駭客猜了哪些密碼、打了什麼指令、想下載什麼病毒。' },
      { do: 'sub:stats', sel: '.kpis', say: '統計分析會告訴你最常被猜的帳號和密碼、最常見的指令和攻擊手法。如果你的密碼出現在這裡，請馬上換掉。' },
      { do: 'sub:import', sel: '.subtabs [data-s=import]', say: '在虛擬機或雲端架好 Cowrie 或 T-Pot 以後，可以把 cowrie 點 json 紀錄匯入這裡分析。架設步驟在架設教學。' },
    ],
  },
  {
    /* 手機版與線上版：沒有真的蜜罐，只有模擬；每一句都重新指定頁面，中途被點到別頁也會回來 */
    id: 'honeyweb', title: '蜜罐實驗室', desc: '模擬攻擊、看紀錄與重播、統計分析', only: 'web',
    steps: [
      { do: 'go:honey:sim', sel: '#tabs [data-p=honey]', voice: 'honey-1', say: '蜜罐是一台故意讓駭客攻擊的假伺服器，看起來有漏洞，駭客進來以後做的每一件事都會被記錄下來。' },
      { do: 'go:honey:sim', sel: '.quick-grid', say: '手機版和線上版不會真的開蜜罐，而是在這台裝置裡模擬世界各地的駭客，產生和真的蜜罐一樣的紀錄，完全不會連上網路。點一個情境試試看，例如 SSH 字典攻擊或 Mirai 殭屍網路。' },
      { do: 'go:honey:live', sel: '.tbl-wrap:has(> table.live)', voice: 'honey-4', say: '即時紀錄會一直更新。點任何一列，可以重播那次連線：駭客猜了哪些密碼、打了什麼指令、想下載什麼病毒。' },
      { do: 'go:honey:stats', sel: '.kpis', voice: 'honey-5', say: '統計分析會告訴你最常被猜的帳號和密碼、最常見的指令和攻擊手法。如果你的密碼出現在這裡，請馬上換掉。' },
      { do: 'go:honey:import', sel: '.subtabs [data-s=import]', voice: 'honey-6', say: '在虛擬機或雲端架好 Cowrie 或 T-Pot 以後，可以把 cowrie 點 json 紀錄匯入這裡分析。架設步驟在架設教學。' },
    ],
  },
  {
    id: 'map', title: '威脅地圖', desc: '攻擊來源動畫與各大資安廠商的即時地圖',
    steps: [
      { do: 'go:map', sel: '#worldMap', say: '威脅地圖會把蜜罐紀錄畫成動畫：紅點是攻擊從哪裡來，越大代表越多次，綠色是你的蜜罐。' },
      { do: 'go:map', sel: '.tmaps', say: '下面還有卡巴斯基、Check Point、FortiGuard、Radware、NETSCOUT 和 Imperva 的即時網路威脅地圖，按開啟地圖就能看到全世界現在正在發生的攻擊。' },
      { do: 'go:learn:safety', sel: '.howto', say: '最後，記得看教學裡的隔離與安全原則：先在完全隔離的虛擬機網路練習；想看真的攻擊，請用雲端主機，並把管理埠只開給自己的 IP。教學到這裡，祝你使用愉快。' },
    ],
  },
];
