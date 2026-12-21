"""虛擬範例（學習與測試用）：

* 虛擬電腦 data/sandbox：模擬 C:\\ 的暫存檔、瀏覽器快取、錯誤報告、舊安裝檔、大檔案、重複照片、
  假的已安裝程式（解除安裝後會留下殘留）、虛擬登錄（開機啟動項目）。釋放空間、移除程式、常駐偵測都可以切到「練習模式」操作。
* 範例帳號：demo_sec（資安主管）、demo_it（資訊人員）、demo_user（一般使用者），密碼 demo123。
* 範例攻擊資料：過去 7 天、來自 30 個虛擬國家的蜜罐紀錄（IP 用文件專用網段，網路上不存在）。
* Cowrie 範例紀錄檔：練習「匯入 Cowrie／T-Pot 紀錄」。
"""
import datetime
import json
import os
import random
import shutil

from . import env as ENV
from . import geo
from .seed import ROLES

DEMO_USERS = [("demo_sec", "示範資安主管", "資安主管", "資訊室"), ("demo_it", "示範資訊人員", "資訊人員", "資訊室"),
              ("demo_user", "示範一般使用者", "一般使用者", "業務部")]
MB = 1024 * 1024

FAKE_APPS = [
    dict(name="超級影片轉檔大師", publisher="FreeVideoSoft", version="5.2.1", size=420 * MB, dir="FreeVideoSoft\\超級影片轉檔大師",
         data=["FreeVideoSoft"], reg=["HKCU\\Software\\FreeVideoSoft", "HKCU\\Software\\FreeVideoSoft\\超級影片轉檔大師"], date="2023-02-11"),
    dict(name="ToolbarPlus 瀏覽器工具列", publisher="ToolbarPlus Inc.", version="3.0", size=35 * MB, dir="ToolbarPlus",
         data=["ToolbarPlus"], reg=["HKCU\\Software\\ToolbarPlus"], date="2022-08-30", adware=True),
    dict(name="遊戲平台 GameHub", publisher="GameHub", version="12.4.0", size=1800 * MB, dir="GameHub", data=["GameHub"],
         reg=["HKCU\\Software\\GameHub"], date="2024-01-05"),
    dict(name="PDF 閱讀器 Lite", publisher="LiteDocs", version="9.1", size=150 * MB, dir="LiteDocs\\PDF Reader Lite",
         data=["LiteDocs"], reg=["HKCU\\Software\\LiteDocs"], date="2024-06-21"),
    dict(name="試用版防毒 30 天", publisher="TrialGuard", version="2021.1", size=610 * MB, dir="TrialGuard",
         data=["TrialGuard"], reg=["HKCU\\Software\\TrialGuard"], date="2021-12-01"),
    dict(name="辦公室小工具集", publisher="OfficeKit", version="1.8", size=80 * MB, dir="OfficeKit", data=["OfficeKit"],
         reg=["HKCU\\Software\\OfficeKit"], date="2025-03-15"),
]


def _w(path, size=0, text=None, mtime_days=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if text is not None:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        with open(path, "wb") as f:
            chunk = os.urandom(min(size, 65536)) if size else b""
            left = size
            while left > 0:
                f.write(chunk[:left])
                left -= len(chunk)
    if mtime_days:
        t = datetime.datetime.now().timestamp() - mtime_days * 86400
        os.utime(path, (t, t))


def make_sandbox():
    root = ENV.sandbox_root()
    shutil.rmtree(root, ignore_errors=True)
    e = ENV.practice()
    rnd = random.Random(7)
    # 暫存檔
    for i in range(40):
        _w(os.path.join(e["temp"], "setup_%04d.tmp" % i), rnd.randint(20, 400) * 1024, mtime_days=rnd.randint(2, 200))
    _w(os.path.join(e["temp"], "VSD1234", "installer.cab"), 8 * MB, mtime_days=40)
    _w(os.path.join(e["temp"], "使用中的檔案.lock"), 1024)                       # 今天的，不會被刪
    _w(os.path.join(e["win_temp"], "CBS_log_old.log"), 3 * MB, mtime_days=30)
    # 瀏覽器快取
    for b in (("Microsoft", "Edge"), ("Google", "Chrome")):
        for sub in ("Cache\\Cache_Data", "Code Cache\\js", "GPUCache"):
            for i in range(25):
                _w(os.path.join(e["localappdata"], *b, "User Data", "Default", *sub.split("\\"), "f_%06x" % rnd.randint(0, 0xFFFFFF)),
                   rnd.randint(10, 300) * 1024)
    _w(os.path.join(e["localappdata"], "Microsoft", "Windows", "Explorer", "thumbcache_256.db"), 12 * MB)
    _w(os.path.join(e["localappdata"], "Microsoft", "Windows", "WER", "ReportArchive", "AppCrash_game.exe_1", "Report.wer"), 2 * MB)
    _w(os.path.join(e["localappdata"], "CrashDumps", "game.exe.4512.dmp"), 18 * MB)
    _w(os.path.join(e["localappdata"], "pip", "cache", "http", "a", "b", "pkg.whl"), 6 * MB)
    _w(os.path.join(e["windir"], "SoftwareDistribution", "Download", "KB5031234", "windows10.0-kb5031234.cab"), 24 * MB)
    # 下載資料夾的舊安裝檔
    for n, sz, d in (("ChromeSetup.exe", 2, 400), ("影片轉檔大師_setup.exe", 45, 700), ("驅動程式.zip", 30, 300),
                     ("Ubuntu-22.04-desktop.iso", 60, 500), ("報名表.pdf", 1, 20), ("會議簡報.pptx", 5, 3)):
        _w(os.path.join(e["downloads"], n), sz * MB, mtime_days=d)
    # 大檔案、重複照片
    _w(os.path.join(e["videos"], "家庭旅遊_原始檔.mp4"), 80 * MB, mtime_days=600)
    _w(os.path.join(e["documents"], "舊電腦備份.zip"), 70 * MB, mtime_days=900)
    photo = os.urandom(900 * 1024)
    for p in ("Pictures\\2024 墾丁\\IMG_0001.jpg", "Pictures\\手機備份\\IMG_0001.jpg", "Desktop\\IMG_0001 - 複製.jpg",
              "Pictures\\2024 墾丁\\IMG_0002.jpg", "Pictures\\手機備份\\IMG_0002.jpg"):
        fp = os.path.join(e["home"], *p.split("\\"))
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "wb") as f:
            f.write(photo if "0001" in p else photo[::-1])
    _w(os.path.join(e["documents"], "合約.docx"), 300 * 1024)
    _w(os.path.join(e["documents"], "合約 (1).docx"), 0)
    shutil.copy(os.path.join(e["documents"], "合約.docx"), os.path.join(e["documents"], "合約 (1).docx"))
    # 資源回收筒
    _w(os.path.join(e["recycle"], "1_舊報表.xlsx"), 4 * MB)
    _w(os.path.join(e["recycle"], "2_不要的影片.mp4"), 22 * MB)
    # 系統大檔（說明用，很小）
    _w(os.path.join(root, "C", "hiberfil.sys"), 1024)
    _w(os.path.join(root, "C", "pagefile.sys"), 1024)
    # 假的已安裝程式（解除安裝後會留下 AppData 與登錄殘留）
    apps = []
    software = ["HKCU\\Software\\Microsoft", "HKCU\\Software\\Policies"]
    for i, a in enumerate(FAKE_APPS):
        loc = os.path.join(e["program_files"][i % 2], *a["dir"].split("\\"))
        _w(os.path.join(loc, "app.exe"), 2 * MB)
        _w(os.path.join(loc, "data.pak"), max(1, a["size"] // 400))
        for d in a["data"]:
            _w(os.path.join(e["appdata"], d, "settings.ini"), text="[main]\nlast=2024\n")
            _w(os.path.join(e["localappdata"], d, "cache", "c.bin"), 3 * MB)
        sm = os.path.join(e["start_menu"][0], a["name"])
        _w(os.path.join(sm, a["name"] + ".lnk"), 2048)
        software += a["reg"]
        apps.append(dict(id="DEMO|%d" % i, name=a["name"], publisher=a["publisher"], version=a["version"], date=a["date"],
                         size=a["size"], location=loc, uninstall="（練習）", quiet="", icon="", hive="DEMO", key=str(i),
                         msi=False, kind="desktop", user=False, practice=True, adware=bool(a.get("adware"))))
    json.dump(apps, open(e["apps"], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # 虛擬登錄：開機啟動、排程工作、網路、hosts、Defender、健康檢查
    reg = dict(software=software,
               run=[dict(loc="HKCU\\Run", name="OneDrive", cmd='"C:\\Users\\示範使用者\\AppData\\Local\\Microsoft\\OneDrive\\OneDrive.exe" /background'),
                    dict(loc="HKLM\\Run", name="SecurityHealth", cmd="%windir%\\system32\\SecurityHealthSystray.exe")],
               tasks=["\\GoogleUpdateTaskMachineCore", "\\OfficeKit 更新檢查"],
               ports=[dict(proc="svchost.exe", port=135), dict(proc="System", port=445)],
               conns=[], defender_rt=True,
               health=dict(firewall=True, rdp=False, smb1=False, uac=True, guest=False))
    json.dump(reg, open(e["registry"], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    _w(e["hosts"], text="# Copyright (c) Microsoft Corp.\n# 127.0.0.1 localhost\n")
    for d in (e["desktop"], e["music"], e["startup_dirs"][0]):
        os.makedirs(d, exist_ok=True)
    json.dump(dict(created=datetime.datetime.now().isoformat(), used_base=180 * 1024 ** 3),
              open(os.path.join(root, "sandbox.json"), "w", encoding="utf-8"))
    return root


# ====================================================================== 練習：模擬駭客事件（只動虛擬電腦）
HACK_EVENTS = [
    dict(id="trojan_run", name="木馬加入開機自動執行", desc="在虛擬登錄 Run 加入 svch0st（注意是數字 0）"),
    dict(id="startup_lnk", name="啟動資料夾被放捷徑", desc="啟動資料夾出現 update.lnk"),
    dict(id="fake_pdf", name="下載偽裝成 PDF 的程式", desc="下載資料夾出現「發票.pdf.exe」（雙副檔名）"),
    dict(id="rlo", name="檔名反轉字元攻擊", desc="下載「照片‮gpj.exe」，看起來像 .jpg 其實是 .exe"),
    dict(id="backdoor_port", name="後門開放連接埠", desc="不明程式 svch0st.exe 在 4444 埠等駭客連進來"),
    dict(id="c2_conn", name="木馬連回駭客主機", desc="rundll32.exe 連到 203.0.113.50:6667（IRC 殭屍網路）"),
    dict(id="hosts", name="hosts 檔被竄改", desc="把網路銀行網址導到假網站"),
    dict(id="defender_off", name="防毒被關閉", desc="Defender 即時保護被關掉"),
    dict(id="task", name="可疑的排程工作", desc="新增每 5 分鐘執行的「SystemCheck」排程"),
]


def hack(event_id):
    e = ENV.get(True)
    reg = json.load(open(e["registry"], encoding="utf-8"))
    if event_id == "trojan_run":
        reg["run"].append(dict(loc="HKCU\\Run", name="svch0st", cmd="C:\\Users\\示範使用者\\AppData\\Roaming\\svch0st.exe -silent"))
    elif event_id == "startup_lnk":
        _w(os.path.join(e["startup_dirs"][0], "update.lnk"), 1024)
    elif event_id == "fake_pdf":
        _w(os.path.join(e["downloads"], "發票.pdf.exe"), 200 * 1024)
    elif event_id == "rlo":
        _w(os.path.join(e["downloads"], "照片\u202egpj.exe"), 150 * 1024)
    elif event_id == "backdoor_port":
        reg["ports"].append(dict(proc="svch0st.exe", port=4444))
    elif event_id == "c2_conn":
        reg["conns"].append(dict(proc="rundll32.exe", raddr="203.0.113.50:6667", port=6667))
    elif event_id == "hosts":
        with open(e["hosts"], "a", encoding="utf-8") as f:
            f.write("203.0.113.99 www.mybank-online.example\n")
    elif event_id == "defender_off":
        reg["defender_rt"] = False
        reg["health"]["firewall"] = False
    elif event_id == "task":
        reg["tasks"].append("\\SystemCheck")
    else:
        raise ValueError("沒有這個事件")
    json.dump(reg, open(e["registry"], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return e

# 每個事件在基準紀錄裡的特徵字（讓同一個事件可以重複練習）
HACK_MARK = {"trojan_run": "Run:svch0st", "startup_lnk": "update.lnk", "fake_pdf": "發票.pdf.exe", "rlo": "gpj.exe",
             "backdoor_port": "svch0st.exe:4444", "c2_conn": "203.0.113.50", "hosts": "mybank", "task": "SystemCheck"}


def undo(event_id):
    """把虛擬電腦恢復成這個事件發生前的樣子。"""
    e = ENV.get(True)
    reg = json.load(open(e["registry"], encoding="utf-8"))
    if event_id == "trojan_run":
        reg["run"] = [x for x in reg["run"] if x.get("name") != "svch0st"]
    elif event_id == "backdoor_port":
        reg["ports"] = [x for x in reg["ports"] if x.get("port") != 4444]
    elif event_id == "c2_conn":
        reg["conns"] = [x for x in reg["conns"] if "203.0.113.50" not in x.get("raddr", "")]
    elif event_id == "task":
        reg["tasks"] = [x for x in reg["tasks"] if "SystemCheck" not in x]
    elif event_id == "defender_off":
        reg["defender_rt"] = True
        reg["health"]["firewall"] = True
    elif event_id == "hosts":
        with open(e["hosts"], encoding="utf-8") as f:
            lines = [x for x in f if "mybank" not in x]
        with open(e["hosts"], "w", encoding="utf-8") as f:
            f.writelines(lines)
    else:
        for p in (os.path.join(e["startup_dirs"][0], "update.lnk"), os.path.join(e["downloads"], "發票.pdf.exe"),
                  os.path.join(e["downloads"], "照片\u202egpj.exe")):
            if HACK_MARK.get(event_id, "\0") in p and os.path.exists(p):
                os.remove(p)
    json.dump(reg, open(e["registry"], "w", encoding="utf-8"), ensure_ascii=False, indent=1)


# ====================================================================== 範例攻擊資料
def demo_events(days=7, n=900):
    rnd = random.Random(11)
    from .simulate import EVIL, PWS, RECON, USERS, WEB
    now = datetime.datetime.now()
    out = []
    weights = [30, 22, 14, 9, 9, 8, 6, 6, 5, 5, 5, 4, 4, 4, 3, 3, 3, 3, 2, 2, 2, 2, 2, 2, 1, 1, 1, 1, 1, 1]
    for i in range(n):
        ci = rnd.choices(range(len(geo.COUNTRIES)), weights)[0]
        t = rnd.randrange(3)                     # 三個文件專用網段，geo.locate 依最後一碼對應國家
        ip = ("192.0.2.", "198.51.100.", "203.0.113.")[t] + str((ci - t * 10) % 30 + 30 * rnd.randint(1, 7))
        cc, country, lat, lon = geo.locate(ip)
        at = now - datetime.timedelta(minutes=rnd.randint(0, days * 1440))
        svc = rnd.choices(["ssh", "telnet", "http", "ftp", "rdp", "mysql"], [40, 20, 20, 7, 8, 5])[0]
        sess = "%08x" % rnd.getrandbits(32)
        base = dict(source="demo", service=svc, session=sess, src_ip=ip, src_port=rnd.randint(30000, 65000),
                    dst_port={"ssh": 22, "telnet": 23, "http": 80, "ftp": 21, "rdp": 3389, "mysql": 3306}[svc],
                    cc=cc, country=country, lat=lat, lon=lon, at=at)
        out.append(dict(base, kind="connect"))
        if svc in ("ssh", "telnet", "ftp", "mysql", "rdp"):
            for k in range(rnd.randint(1, 4)):
                u = rnd.choice(USERS) if svc != "telnet" else rnd.choice(["root", "admin", "support", "guest"])
                p = rnd.choice(PWS) if svc != "telnet" else rnd.choice(["xc3511", "vizxv", "admin", "12345", "888888"])
                out.append(dict(base, kind="login", username=u, password=p if svc != "mysql" else "（雜湊，看不到明文）",
                                ok=int(k > 1), tactic="暴力破解密碼", at=at + datetime.timedelta(seconds=k * 3)))
            if svc in ("ssh", "telnet") and rnd.random() < 0.45:
                for j, c in enumerate(rnd.sample(RECON, 2) + rnd.sample(EVIL, 1)):
                    kind = "download" if c.startswith(("cd /tmp && wget", "curl")) else "command"
                    out.append(dict(base, kind="command", command=c, tactic=geo.tactic_cmd(c),
                                    at=at + datetime.timedelta(seconds=20 + j * 4)))
                    if kind == "download":
                        url = [x for x in c.split() if x.startswith("http")][0]
                        out.append(dict(base, kind="download", command=url, tactic="下載惡意程式",
                                        at=at + datetime.timedelta(seconds=21 + j * 4)))
        elif svc == "http":
            for j, pth in enumerate(rnd.sample(WEB, rnd.randint(1, 4))):
                from urllib.parse import unquote_plus
                pth = unquote_plus(pth)
                out.append(dict(base, kind="request", command="GET " + pth, tactic=geo.tactic_http(pth),
                                client=rnd.choice(["zgrab/0.x", "python-requests/2.31", "curl/7.88.1", "Go-http-client/1.1"]),
                                at=at + datetime.timedelta(seconds=j)))
    return out


COWRIE_SAMPLE_IPS = ["198.51.100.%d" % i for i in (7, 23, 41, 66, 88)] + ["203.0.113.%d" % i for i in (5, 19, 120)]


def cowrie_sample(path):
    """產生一份像真的 cowrie.json（虛擬資料），練習匯入。"""
    rnd = random.Random(3)
    from .simulate import EVIL, PWS, RECON, USERS
    now = datetime.datetime.utcnow()
    lines = []
    for s in range(60):
        ip = rnd.choice(COWRIE_SAMPLE_IPS)
        sess = "%012x" % rnd.getrandbits(48)
        t = now - datetime.timedelta(minutes=rnd.randint(0, 3 * 1440))
        ts = lambda d: (t + datetime.timedelta(seconds=d)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")  # noqa: E731
        lines.append(dict(eventid="cowrie.session.connect", src_ip=ip, src_port=rnd.randint(30000, 65000), dst_ip="10.0.0.25",
                          dst_port=2222, session=sess, protocol="ssh", timestamp=ts(0)))
        lines.append(dict(eventid="cowrie.client.version", version="SSH-2.0-libssh2_1.10.0", session=sess, src_ip=ip, timestamp=ts(1)))
        for k in range(rnd.randint(1, 5)):
            ok = k >= 2 and rnd.random() < 0.6
            lines.append(dict(eventid="cowrie.login.success" if ok else "cowrie.login.failed", username=rnd.choice(USERS),
                              password=rnd.choice(PWS), session=sess, src_ip=ip, timestamp=ts(2 + k)))
            if ok:
                for j, c in enumerate(rnd.sample(RECON, 3) + rnd.sample(EVIL, 1)):
                    lines.append(dict(eventid="cowrie.command.input", input=c, session=sess, src_ip=ip, timestamp=ts(10 + j * 3)))
                    if "wget http" in c or "curl" in c:
                        url = [x for x in c.split() if x.startswith("http")][0]
                        lines.append(dict(eventid="cowrie.session.file_download", url=url, shasum="0" * 64, session=sess,
                                          src_ip=ip, timestamp=ts(11 + j * 3)))
                break
        lines.append(dict(eventid="cowrie.session.closed", duration=30.2, session=sess, src_ip=ip, timestamp=ts(60)))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for ln in lines:
            f.write(json.dumps(ln, ensure_ascii=False) + "\n")
    return path


# ====================================================================== 一鍵建立／清除
def make(base):
    from .core import BizError
    root = make_sandbox()
    users = []
    for uid, name, role, dept in DEMO_USERS:
        if not base.db.value("SELECT 1 FROM sys_user WHERE uid=%s", (uid,)):
            base._insert_user(uid, name, "demo123", role, False, ROLES[role], dept)
            base.db.exec("UPDATE sys_user SET demo=1 WHERE uid=%s", (uid,))
        users.append(uid)
    base.db.exec("DELETE FROM hp_honey_event WHERE source='demo'")
    n = 0
    evs = demo_events()
    for k in range(0, len(evs), 1000):
        n += base.honey_add(evs[k:k + 1000])
    sample = cowrie_sample(os.path.join(base.out_dir(), "虛擬範例", "cowrie-範例.json"))
    # 練習模式的常駐偵測基準＝剛建立好的虛擬電腦
    base.db.exec("DELETE FROM hp_baseline WHERE k LIKE 'p:%'")
    base.db.exec("DELETE FROM hp_alert WHERE practice=1")
    from .guard import GUARD
    GUARD.seen_files = {k: v for k, v in GUARD.seen_files.items() if not k.startswith("p:")}
    if GUARD.db is None:
        GUARD.db = base.db
    GUARD.check(ENV.practice(), force=True)
    base.log("demo_make", "", "虛擬電腦、%d 個帳號、%d 筆攻擊資料" % (len(users), n))
    if not os.path.isdir(root):
        raise BizError("虛擬電腦建立失敗")
    return dict(root=root, users=users, events=n, cowrie=sample, apps=len(FAKE_APPS))


def clear(base):
    shutil.rmtree(ENV.sandbox_root(), ignore_errors=True)
    n = 0
    for uid, _, _, _ in DEMO_USERS:
        if base.db.value("SELECT 1 FROM sys_audit_log WHERE uid=%s AND action NOT IN ('login','logout','login_fail') LIMIT 1", (uid,)):
            base.db.exec("UPDATE sys_user SET active=0 WHERE uid=%s", (uid,))
        else:
            base.db.exec("DELETE FROM sys_user_perm WHERE uid=%s", (uid,))
            n += base.db.exec("DELETE FROM sys_user WHERE uid=%s", (uid,))
    base.db.exec("DELETE FROM hp_honey_event WHERE source='demo'")
    base.db.exec("DELETE FROM hp_baseline WHERE k LIKE 'p:%'")
    base.db.exec("DELETE FROM hp_alert WHERE practice=1")
    base.db.exec("DELETE FROM hp_clean_log WHERE practice=1")
    base.db.exec("DELETE FROM hp_app_log WHERE practice=1")
    base.db.exec("DELETE FROM hp_scan_log WHERE demo=1")
    base.log("demo_clear", "", "%d 個帳號" % n)
    return dict(users=n)
