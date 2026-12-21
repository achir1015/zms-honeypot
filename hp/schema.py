"""資料表定義（唯一來源）：建表 SQL 與欄位中文說明。

資料庫 zms_honeypot：使用者、權限、操作紀錄、公司設定、個人偏好、清理紀錄、移除程式紀錄、
病毒掃描紀錄、常駐偵測警示與基準、蜜罐事件（本機蜜罐、模擬攻擊、匯入的 Cowrie／T-Pot 紀錄）。
"""

# (表名, 中文名稱, [(欄位, SQL 型別與屬性, 中文說明)], 其他限制)
TABLES = [
    ("sys_meta", "系統參數", [
        ("k", "VARCHAR(40) NOT NULL PRIMARY KEY", "參數代號"),
        ("v", "TEXT", "參數值")], []),
    ("sys_company", "公司設定（單一公司）", [
        ("id", "INT NOT NULL PRIMARY KEY", "固定 1"),
        ("name", "VARCHAR(120) NOT NULL DEFAULT ''", "公司名稱"),
        ("out_dir", "VARCHAR(400) NOT NULL DEFAULT ''", "匯出檔案資料夾"),
        ("options", "TEXT", "全公司設定（JSON：掃毒政策、常駐偵測、蜜罐設定…）")], []),
    ("sys_user", "使用者", [
        ("uid", "VARCHAR(30) NOT NULL PRIMARY KEY", "帳號"),
        ("name", "VARCHAR(60) NOT NULL", "姓名"),
        ("pw_hash", "VARCHAR(200) NOT NULL", "密碼雜湊（PBKDF2）"),
        ("role", "VARCHAR(30) NOT NULL DEFAULT ''", "角色範本"),
        ("dept", "VARCHAR(30) NOT NULL DEFAULT ''", "部門"),
        ("is_admin", "TINYINT NOT NULL DEFAULT 0", "系統管理員"),
        ("active", "TINYINT NOT NULL DEFAULT 1", "啟用"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例帳號（可一鍵清除）"),
        ("remember", "VARCHAR(80) NOT NULL DEFAULT ''", "「這台電腦記住我」的權杖雜湊"),
        ("last_login", "DATETIME NULL", "最近登入"),
        ("created_at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "建立時間")], []),
    ("sys_user_perm", "使用者權限", [
        ("uid", "VARCHAR(30) NOT NULL", "帳號"),
        ("func", "VARCHAR(10) NOT NULL", "功能代號"),
        ("lvl", "TINYINT NOT NULL DEFAULT 0", "等級 0 無、1 使用、2 維護")], ["PRIMARY KEY (uid, func)"]),
    ("sys_audit_log", "操作紀錄", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "時間"),
        ("uid", "VARCHAR(30) NOT NULL DEFAULT ''", "使用者"),
        ("action", "VARCHAR(30) NOT NULL", "動作"),
        ("target", "VARCHAR(200) NOT NULL DEFAULT ''", "對象"),
        ("detail", "TEXT", "內容")], ["KEY ix_at (at)"]),
    ("hp_pref", "個人偏好（教學是否看過、上次的選擇）", [
        ("uid", "VARCHAR(30) NOT NULL PRIMARY KEY", "帳號"),
        ("data", "TEXT", "設定（JSON）")], []),
    ("hp_clean_log", "釋放空間紀錄", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "時間"),
        ("uid", "VARCHAR(30) NOT NULL DEFAULT ''", "使用者"),
        ("practice", "TINYINT NOT NULL DEFAULT 0", "練習模式（虛擬電腦）"),
        ("category", "VARCHAR(40) NOT NULL DEFAULT ''", "類別（暫存、快取、大檔案、重複檔…）"),
        ("files", "INT NOT NULL DEFAULT 0", "清掉幾個檔案"),
        ("bytes", "BIGINT NOT NULL DEFAULT 0", "釋放的空間（位元組）"),
        ("how", "VARCHAR(12) NOT NULL DEFAULT ''", "recycle 資源回收筒、delete 直接刪除"),
        ("failed", "INT NOT NULL DEFAULT 0", "刪不掉（使用中）的檔案數"),
        ("detail", "TEXT", "內容")], ["KEY ix_at (at)"]),
    ("hp_app_log", "移除程式紀錄", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "時間"),
        ("uid", "VARCHAR(30) NOT NULL DEFAULT ''", "使用者"),
        ("practice", "TINYINT NOT NULL DEFAULT 0", "練習模式（虛擬電腦）"),
        ("app", "VARCHAR(200) NOT NULL DEFAULT ''", "程式名稱"),
        ("publisher", "VARCHAR(120) NOT NULL DEFAULT ''", "發行者"),
        ("version", "VARCHAR(60) NOT NULL DEFAULT ''", "版本"),
        ("action", "VARCHAR(16) NOT NULL", "uninstall 解除安裝、leftover 清除殘留、store 移除市集 App"),
        ("result", "VARCHAR(16) NOT NULL DEFAULT ''", "ok、failed、cancelled"),
        ("items", "INT NOT NULL DEFAULT 0", "殘留項目數"),
        ("bytes", "BIGINT NOT NULL DEFAULT 0", "釋放的空間（位元組）"),
        ("detail", "TEXT", "內容")], ["KEY ix_at (at)"]),
    ("hp_scan_log", "病毒掃描紀錄", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "時間"),
        ("uid", "VARCHAR(30) NOT NULL DEFAULT ''", "使用者（guard＝常駐偵測自動掃）"),
        ("phase", "VARCHAR(20) NOT NULL DEFAULT ''", "manual 手動、quick 快速掃描、guard 常駐偵測、shell 右鍵"),
        ("target", "VARCHAR(500) NOT NULL DEFAULT ''", "掃描對象"),
        ("status", "VARCHAR(12) NOT NULL", "clean、suspicious、infected、error"),
        ("threats", "INT NOT NULL DEFAULT 0", "威脅數"),
        ("detail", "MEDIUMTEXT", "結果（JSON）"),
        ("action", "VARCHAR(20) NOT NULL DEFAULT ''", "處理：quarantined 隔離、deleted 刪除、kept 保留"),
        ("demo", "TINYINT NOT NULL DEFAULT 0", "虛擬範例資料")], ["KEY ix_at (at)"]),
    ("hp_alert", "常駐偵測警示", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "時間"),
        ("kind", "VARCHAR(16) NOT NULL", "download 新下載、startup 開機啟動、task 排程工作、port 開放連接埠、conn 可疑連線、hosts、defender、honeypot 蜜罐被連、logon 登入失敗"),
        ("level", "VARCHAR(8) NOT NULL DEFAULT 'warn'", "info、warn、danger"),
        ("title", "VARCHAR(200) NOT NULL DEFAULT ''", "標題"),
        ("detail", "TEXT", "內容"),
        ("ref", "VARCHAR(500) NOT NULL DEFAULT ''", "相關路徑或代號（可處理）"),
        ("ack", "TINYINT NOT NULL DEFAULT 0", "已處理"),
        ("ack_by", "VARCHAR(30) NOT NULL DEFAULT ''", "處理人"),
        ("note", "VARCHAR(300) NOT NULL DEFAULT ''", "處理說明"),
        ("practice", "TINYINT NOT NULL DEFAULT 0", "練習模式（虛擬電腦）")], ["KEY ix_at (at)"]),
    ("hp_baseline", "常駐偵測基準（開機啟動項目、連接埠、排程工作、hosts 的「正常樣子」）", [
        ("k", "VARCHAR(40) NOT NULL PRIMARY KEY", "代號"),
        ("v", "MEDIUMTEXT", "內容（JSON）"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP", "更新時間")], []),
    ("hp_honey_event", "蜜罐事件", [
        ("id", "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", "流水號"),
        ("at", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", "時間"),
        ("source", "VARCHAR(10) NOT NULL DEFAULT 'local'", "local 本機蜜罐、sim 模擬攻擊、cowrie、tpot、demo 虛擬範例"),
        ("service", "VARCHAR(10) NOT NULL DEFAULT ''", "ssh、telnet、http、ftp、rdp、mysql"),
        ("kind", "VARCHAR(12) NOT NULL DEFAULT ''", "connect 連線、login 登入嘗試、command 指令、request 網頁請求、download 下載惡意程式、scan 掃描"),
        ("session", "VARCHAR(24) NOT NULL DEFAULT ''", "連線代號"),
        ("src_ip", "VARCHAR(45) NOT NULL DEFAULT ''", "來源 IP"),
        ("src_port", "INT NOT NULL DEFAULT 0", "來源連接埠"),
        ("dst_port", "INT NOT NULL DEFAULT 0", "蜜罐連接埠"),
        ("username", "VARCHAR(80) NOT NULL DEFAULT ''", "嘗試的帳號"),
        ("password", "VARCHAR(120) NOT NULL DEFAULT ''", "嘗試的密碼"),
        ("ok", "TINYINT NOT NULL DEFAULT 0", "蜜罐假裝登入成功"),
        ("command", "VARCHAR(1000) NOT NULL DEFAULT ''", "輸入的指令或請求路徑"),
        ("client", "VARCHAR(200) NOT NULL DEFAULT ''", "用戶端版本／瀏覽器"),
        ("tactic", "VARCHAR(40) NOT NULL DEFAULT ''", "攻擊手法分類"),
        ("cc", "CHAR(2) NOT NULL DEFAULT ''", "國家代碼"),
        ("country", "VARCHAR(60) NOT NULL DEFAULT ''", "國家"),
        ("lat", "FLOAT NOT NULL DEFAULT 0", "緯度"),
        ("lon", "FLOAT NOT NULL DEFAULT 0", "經度")], ["KEY ix_at (at)", "KEY ix_src (src_ip)", "KEY ix_source (source)"]),
]


def ddl():
    out = []
    for name, title, cols, extra in TABLES:
        body = ["  `%s` %s COMMENT '%s'" % (c, t, d.replace("'", "''")) for c, t, d in cols]
        body += ["  " + x for x in extra]
        out.append("CREATE TABLE IF NOT EXISTS `%s` (\n%s\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 "
                   "COLLATE=utf8mb4_bin COMMENT='%s'" % (name, ",\n".join(body), title.replace("'", "''")))
    return out
