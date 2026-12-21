"""權限功能、角色範本、公司預設值。"""

# 權限功能：(代號, 名稱, 說明)；等級 0 無、1 使用、2 維護
FUNCS = [
    ("CLEAN", "釋放磁碟空間", "等級 1 可以分析空間、找大檔案與重複檔、清理暫存與快取；等級 2 另可清理系統資料夾（Windows 更新快取等）、永久刪除"),
    ("APPS", "移除程式", "等級 1 可以看已安裝的程式與佔用空間；等級 2 可以解除安裝程式、清除殘留檔案與登錄"),
    ("SCAN", "掃毒中心", "等級 1 可以手動掃描、看紀錄；等級 2 可以處理隔離區、更新病毒碼、設定掃毒政策"),
    ("GUARD", "常駐偵測", "等級 1 可以看警示與電腦健康檢查；等級 2 可以開關常駐偵測、設定基準、處理警示"),
    ("HONEY", "蜜罐實驗室", "等級 1 可以看蜜罐紀錄、攻擊地圖、模擬攻擊；等級 2 可以啟動與設定蜜罐、匯入 Cowrie／T-Pot 紀錄、清除紀錄"),
    ("SYS", "系統管理", "使用者與權限、公司設定、右鍵選單、虛擬範例、備份還原、版本更新、操作紀錄"),
]
FUNC_NAMES = {f[0]: f[1] for f in FUNCS}
LEVEL_NAMES = {0: "無", 1: "使用", 2: "維護"}


def _r(**kw):
    return {f[0]: kw.get(f[0], 0) for f in FUNCS}


ROLES = {
    "系統管理員": {f[0]: 2 for f in FUNCS},
    "資安主管": _r(CLEAN=2, APPS=2, SCAN=2, GUARD=2, HONEY=2),
    "資訊人員": _r(CLEAN=2, APPS=2, SCAN=2, GUARD=1, HONEY=1),
    "一般使用者": _r(CLEAN=1, APPS=1, SCAN=1, GUARD=1, HONEY=1),
    "學員（只能看）": _r(CLEAN=1, APPS=1, SCAN=1, GUARD=1, HONEY=1),
}

# 全公司預設設定（存在 sys_company.options）
DEFAULT_OPTIONS = {
    "engines": ["defender", "kicom", "builtin"],     # 掃毒引擎
    "block_suspicious": False,                      # 可疑（偽裝副檔名等）也當作有問題
    "guard_on": True,                               # 開程式就啟動常駐偵測
    "guard_interval": 20,                           # 常駐偵測每幾秒檢查一次
    "guard_downloads": True,                        # 新下載的檔案自動掃毒
    "guard_startup": True,                          # 監看開機自動執行（登錄 Run、啟動資料夾、排程工作）
    "guard_network": True,                          # 監看新的對外開放連接埠、可疑的對外連線
    "guard_hosts": True,                            # 監看 hosts 檔被竄改
    "guard_defender": True,                         # Defender 即時保護被關閉時警示
    "guard_honeypot": True,                         # 蜜罐被連線時警示（代表有人在掃描）
    "honey_bind": "127.0.0.1",                      # 蜜罐只聽這個位址（預設只有本機；只能選本機或虛擬機隔離網路）
    "honey_autostart": False,                       # 開程式就啟動蜜罐
    "honey_services": {"ssh": 2222, "telnet": 2323, "http": 8088, "ftp": 2121, "rdp": 33890, "mysql": 33306},
    "recycle": True,                                # 刪除使用者檔案時放到資源回收筒（暫存與快取直接刪）
    "old_download_days": 90,                        # 「下載」資料夾裡超過幾天的安裝檔算舊的
    "big_file_mb": 500,                             # 大檔案的門檻
    "autorun": False,                               # 開機自動啟動（縮小到工作列，常駐偵測）
}


def seed_all(db, first=False):
    """每次開啟都會補上缺的參考資料（INSERT IGNORE，不覆蓋使用者修改過的內容）。"""
    import json
    db.exec("INSERT IGNORE INTO sys_company (id, name, options) VALUES (1, '', %s)",
            (json.dumps(DEFAULT_OPTIONS, ensure_ascii=False),))
