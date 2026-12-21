"""常駐偵測（程式開著就在背景執行，關閉程式就停止）：

1. 新下載的檔案：「下載」「桌面」出現新檔案 → 自動掃毒（內建規則＋KicomAV，可加 Defender）。
2. 開機自動執行：登錄 Run／RunOnce、啟動資料夾、排程工作多了新項目 → 警示（木馬最常用的常駐手法）。
3. 網路：有程式開始對外開放連接埠、連到可疑的連接埠（4444 等常見後門）→ 警示。
4. hosts 檔被竄改（把網銀、防毒更新導到假網站）→ 警示。
5. Microsoft Defender 即時保護被關閉 → 警示。
6. 蜜罐被連線（不是自己模擬的）→ 代表有人在掃描你的隔離網路 → 警示。

第一次執行時把目前的狀態記成「基準」（正常的樣子），之後只提醒「新出現」的項目。
練習模式：按「模擬駭客事件」會在虛擬電腦裡製造事件，再用同一套檢查抓出來。
"""
import hashlib
import json
import os
import re
import subprocess
import threading
import time
import traceback

from . import env as ENV
from . import scanner as S
from . import winutil

SUSPICIOUS_PORTS = {4444: "Metasploit 預設後門", 1337: "駭客常用", 31337: "Back Orifice 木馬", 6667: "IRC 殭屍網路控制",
                    6666: "IRC 殭屍網路控制", 5555: "Android ADB／後門", 12345: "NetBus 木馬", 9001: "Tor", 9050: "Tor 代理",
                    3333: "挖礦礦池", 14444: "挖礦礦池（Monero）", 45700: "挖礦礦池", 7777: "常見後門"}
PARTIAL = (".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload")


# ====================================================================== 取得目前的狀態
def startup_items(env):
    out = []
    if env["practice"]:
        reg = _preg(env)
        for r in reg.get("run", []):
            out.append(dict(id="reg:" + r["loc"] + ":" + r["name"], name=r["name"], cmd=r["cmd"], loc=r["loc"]))
    elif os.name == "nt":
        import winreg
        keys = [(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKCU\\Run", 0),
                (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\RunOnce", "HKCU\\RunOnce", 0),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", "HKLM\\Run", winreg.KEY_WOW64_64KEY),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", "HKLM\\Run(32)", winreg.KEY_WOW64_32KEY),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce", "HKLM\\RunOnce", winreg.KEY_WOW64_64KEY)]
        for hive, path, loc, flag in keys:
            try:
                k = winreg.OpenKey(hive, path, 0, winreg.KEY_READ | flag)
            except OSError:
                continue
            i = 0
            while True:
                try:
                    n, v, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                i += 1
                out.append(dict(id="reg:%s:%s" % (loc, n), name=n, cmd=str(v)[:500], loc=loc))
            winreg.CloseKey(k)
    for d in env["startup_dirs"]:
        if not os.path.isdir(d):
            continue
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            if n.lower() == "desktop.ini" or n.startswith("."):
                continue
            p = os.path.join(d, n)
            if env.get("mac"):
                loc = ("LaunchAgents（目前使用者）" if d.startswith(env["home"]) else
                       "LaunchDaemons（全電腦）" if d.endswith("LaunchDaemons") else "LaunchAgents（全電腦）")
                out.append(dict(id="dir:" + p, name=n, cmd=_launchd_cmd(p), path=p, loc=loc))
            else:
                out.append(dict(id="dir:" + p, name=n, cmd=p, loc="啟動資料夾"))
    return out


def _launchd_cmd(p):
    """macOS 的 LaunchAgent plist 會執行什麼。"""
    import plistlib
    try:
        with open(p, "rb") as f:
            pl = plistlib.load(f)
        args = pl.get("ProgramArguments") or ([pl["Program"]] if pl.get("Program") else [])
        return " ".join(str(x) for x in args)[:500] or p
    except Exception:
        return p


def _lsof():
    """macOS 沒有系統管理員時 psutil 讀不到連線：改用 lsof（看得到目前使用者的程式）。"""
    try:
        r = subprocess.run(["lsof", "-nP", "-iTCP", "-F", "pcnT"], capture_output=True, timeout=30)
    except Exception:
        return []
    rows, pid, cmd = [], 0, ""
    cur = None
    for ln in r.stdout.decode("utf-8", "replace").splitlines():
        if not ln:
            continue
        t, v = ln[0], ln[1:]
        if t == "p":
            pid = int(v or 0)
        elif t == "c":
            cmd = v
        elif t == "n":
            cur = dict(pid=pid, proc=cmd, name=v, state="")
            rows.append(cur)
        elif t == "T" and cur is not None and v.startswith("ST="):
            cur["state"] = v[3:]
    return rows


def sched_tasks(env):
    if env["practice"]:
        return [dict(id="task:" + t, name=t) for t in _preg(env).get("tasks", [])]
    if env.get("mac"):                                    # macOS：crontab 定時工作
        try:
            r = subprocess.run(["crontab", "-l"], capture_output=True, timeout=20)
            lines = [ln.strip() for ln in r.stdout.decode("utf-8", "replace").splitlines()]
        except Exception:
            return []
        return [dict(id="task:cron:" + ln, name="crontab：" + ln[:200]) for ln in lines if ln and not ln.startswith("#")]
    if os.name != "nt":
        return []
    try:
        r = subprocess.run(["schtasks", "/query", "/fo", "csv", "/nh"], capture_output=True, timeout=60,
                           creationflags=winutil.NO_WINDOW)
        text = r.stdout.decode("mbcs", "replace") if os.name == "nt" else r.stdout.decode("utf-8", "replace")
    except Exception:
        return []
    names = set()
    for line in text.splitlines():
        m = re.match(r'^"([^"]+)"', line)
        if m and not m.group(1).startswith("\\Microsoft\\"):
            names.add(m.group(1))
    return [dict(id="task:" + n, name=n) for n in sorted(names)]


_pname = {}


def _proc(pid):
    if not pid:
        return "System"
    if pid in _pname:
        return _pname[pid]
    try:
        import psutil
        n = psutil.Process(pid).name()
    except Exception:
        n = "PID %s" % pid
    _pname[pid] = n
    return n


def net_state(env, skip_ports=()):
    """(對外開放的連接埠, 可疑連線)。"""
    if env["practice"]:
        reg = _preg(env)
        return ([dict(id="port:%s:%s" % (p["proc"], p["port"]), proc=p["proc"], port=p["port"], ip=p.get("ip", "0.0.0.0"))
                 for p in reg.get("ports", [])],
                [dict(id="conn:%s:%s" % (c["proc"], c["raddr"]), proc=c["proc"], raddr=c["raddr"], port=c["port"],
                      why=SUSPICIOUS_PORTS.get(c["port"], "")) for c in reg.get("conns", [])])
    try:
        import psutil
        conns = psutil.net_connections(kind="inet")
    except Exception:
        if env.get("mac"):
            return _net_mac(skip_ports)
        return [], []
    listen, sus = {}, {}
    for c in conns:
        if c.status == "LISTEN" and c.laddr:
            ip, port = c.laddr.ip, c.laddr.port
            if ip.startswith("127.") or ip == "::1" or port in skip_ports:
                continue
            p = _proc(c.pid)
            listen["port:%s:%s" % (p, port)] = dict(id="port:%s:%s" % (p, port), proc=p, port=port, ip=ip, pid=c.pid)
        elif c.status == "ESTABLISHED" and c.raddr and c.raddr.port in SUSPICIOUS_PORTS:
            p = _proc(c.pid)
            k = "conn:%s:%s:%s" % (p, c.raddr.ip, c.raddr.port)
            sus[k] = dict(id=k, proc=p, raddr="%s:%s" % (c.raddr.ip, c.raddr.port), port=c.raddr.port, pid=c.pid,
                          why=SUSPICIOUS_PORTS[c.raddr.port])
    return list(listen.values()), list(sus.values())


def _split_addr(s):
    s = s.strip()
    if s.startswith("["):
        ip, _, port = s[1:].partition("]:")
    else:
        ip, _, port = s.rpartition(":")
    try:
        return ip, int(port)
    except ValueError:
        return ip, 0


def _net_mac(skip_ports=()):
    listen, sus = {}, {}
    for r in _lsof():
        if r["state"] == "LISTEN":
            ip, port = _split_addr(r["name"])
            if ip.startswith("127.") or ip in ("::1", "localhost") or port in skip_ports or not port:
                continue
            k = "port:%s:%s" % (r["proc"], port)
            listen[k] = dict(id=k, proc=r["proc"], port=port, ip=ip.replace("*", "0.0.0.0"), pid=r["pid"])
        elif r["state"] == "ESTABLISHED" and "->" in r["name"]:
            rip, rport = _split_addr(r["name"].split("->", 1)[1])
            if rport in SUSPICIOUS_PORTS:
                k = "conn:%s:%s:%s" % (r["proc"], rip, rport)
                sus[k] = dict(id=k, proc=r["proc"], raddr="%s:%s" % (rip, rport), port=rport, pid=r["pid"],
                              why=SUSPICIOUS_PORTS[rport])
    return list(listen.values()), list(sus.values())


def hosts_entries(env):
    try:
        with open(env["hosts"], encoding="utf-8", errors="replace") as f:
            lines = [ln.split("#")[0].strip() for ln in f]
        return sorted({re.sub(r"\s+", " ", ln) for ln in lines if ln})
    except OSError:
        return []


def defender_state(env):
    if env["practice"]:
        return dict(rt=_preg(env).get("defender_rt", True), av=True, sig_age=1)
    if env.get("mac"):
        return None                                       # macOS 用 XProtect，沒有可以關掉的即時保護開關
    rows = winutil.powershell_json("Get-MpComputerStatus | Select-Object RealTimeProtectionEnabled, AntivirusEnabled, "
                                   "AntivirusSignatureAge, AMServiceEnabled, QuickScanAge", timeout=40)
    if not rows:
        return None
    r = rows[0]
    return dict(rt=bool(r.get("RealTimeProtectionEnabled")), av=bool(r.get("AntivirusEnabled")),
                sig_age=r.get("AntivirusSignatureAge"), quick_age=r.get("QuickScanAge"))


def _preg(env):
    try:
        return json.load(open(env["registry"], encoding="utf-8"))
    except Exception:
        return {}


# ====================================================================== 常駐偵測
class Guard:
    def __init__(self):
        self.thread = None
        self.stop_ev = threading.Event()
        self.db = None
        self.opts = {}
        self.last = {}          # 各項目最後檢查時間
        self.cycle = 0
        self.seen_files = {}
        self.status_msg = ""
        self.checked_at = 0
        self.honey_last = {}
        self.lock = threading.Lock()

    @property
    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self, db, opts):
        self.db, self.opts = db, dict(opts)
        if self.running:
            return
        self.stop_ev = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True, name="guard")
        self.thread.start()

    def stop(self):
        self.stop_ev.set()

    def _loop(self):
        while not self.stop_ev.is_set():
            try:
                self.check(ENV.real())
            except Exception:
                traceback.print_exc()
            self.stop_ev.wait(max(5, int(self.opts.get("guard_interval") or 20)))

    # ------------------------------------------------------------ 一次完整檢查
    def check(self, env, force=False):
        """回傳這次新增的警示數。練習模式（env['practice']）用另一組基準，不影響真的電腦。"""
        from .core import Base
        with self.lock:
            b = Base(self.db)
            o = dict(b.options(), **({} if env["practice"] else self.opts))
            pre = "p:" if env["practice"] else ""
            n = 0
            self.cycle += 1
            if o.get("guard_startup", True):
                n += self._diff(b, env, pre + "startup", startup_items(env), "startup", "danger",
                                lambda x: "新的開機自動執行：%s" % x["name"],
                                lambda x: "位置：%s\n指令：%s\n木馬、挖礦程式最常用這招讓自己每次開機都會執行。如果不是你剛安裝的程式，請按「停用」。" % (x["loc"], x["cmd"]))
                if force or env["practice"] or self.cycle % 15 == 1:
                    n += self._diff(b, env, pre + "tasks", sched_tasks(env), "task", "warn",
                                    lambda x: "新的排程工作：%s" % x["name"],
                                    lambda x: "排程工作可以定時執行程式，也是常見的常駐手法。用「工作排程器」檢查它會執行什麼。")
            if o.get("guard_network", True):
                from .honeypot import POT
                skip = tuple(s["port"] for s in POT.status()["services"] if s["port"])
                listen, sus = net_state(env, skip)
                n += self._diff(b, env, pre + "ports", listen, "port", "warn",
                                lambda x: "新的對外開放連接埠：%s 在 %s 埠" % (x["proc"], x["port"]),
                                lambda x: "程式 %s 開始在 %s:%s 等別人連進來。如果不是你知道的程式（例如遠端工具、遊戲伺服器），可能是後門。" % (x["proc"], x["ip"], x["port"]))
                n += self._diff(b, env, pre + "conns", sus, "conn", "danger",
                                lambda x: "可疑的對外連線：%s → %s" % (x["proc"], x["raddr"]),
                                lambda x: "連到 %s 埠（%s）。正常程式很少用這個連接埠，可能是木馬在跟駭客的主機聯絡。" % (x["port"], x["why"]),
                                keep_seen=False)
            if o.get("guard_hosts", True):
                cur = hosts_entries(env)
                base_h = b.baseline(pre + "hosts")
                if base_h is None:
                    b.baseline(pre + "hosts", cur)
                else:
                    new = [x for x in cur if x not in base_h]
                    for x in new:
                        level = "danger" if re.search(r"bank|google|microsoft|windowsupdate|facebook|line|apple|paypal|"
                                                      r"defender|kaspersky|avast|eset", x, re.I) else "warn"
                        b.alert("hosts", level, "hosts 檔被加入：%s" % x[:120],
                                "hosts 檔可以把網址導到別的 IP。惡意程式會用它把網銀、防毒更新導到假網站。檔案：%s" % env["hosts"],
                                ref=x, practice=env["practice"])
                        n += 1
                    if new:
                        b.baseline(pre + "hosts", cur)
            if o.get("guard_defender", True) and (force or env["practice"] or self.cycle % 10 == 1):
                d = defender_state(env)
                if d is not None:
                    prev = b.baseline(pre + "defender")
                    if not d["rt"] and (prev is None or prev.get("rt")):
                        b.alert("defender", "danger", "Microsoft Defender 即時保護被關閉了",
                                "很多惡意程式第一件事就是關掉防毒。如果不是你自己關的，請立刻到「Windows 安全性」重新開啟。",
                                practice=env["practice"])
                        n += 1
                    b.baseline(pre + "defender", d)
            if o.get("guard_downloads", True):
                n += self._downloads(b, env, o)
            self.checked_at = time.time()
            self.status_msg = "最後檢查 %s" % time.strftime("%H:%M:%S")
            return n

    def _diff(self, b, env, key, items, kind, level, title, detail, keep_seen=True):
        base = b.baseline(key)
        ids = [x["id"] for x in items]
        if base is None:
            b.baseline(key, ids)
            return 0
        new = [x for x in items if x["id"] not in base]
        for x in new:
            b.alert(kind, level, title(x)[:200], detail(x), ref=json.dumps(x, ensure_ascii=False)[:500], practice=env["practice"])
        if new:
            b.baseline(key, sorted(set(base) | set(ids)) if keep_seen else sorted(set(base) | set(ids)))
        return len(new)

    def _downloads(self, b, env, o):
        pre = "p:" if env["practice"] else ""
        n = 0
        for d in (env["downloads"], env["desktop"]):
            if not d or not os.path.isdir(d):
                continue
            key = pre + "files:" + hashlib.md5(d.encode("utf-8")).hexdigest()[:10]
            seen = self.seen_files.get(key)
            try:
                cur = {e.path: e.stat().st_mtime for e in os.scandir(d) if e.is_file(follow_symlinks=False)}
            except OSError:
                continue
            if seen is None:
                saved = b.baseline(key)
                if saved is None:
                    b.baseline(key, sorted(cur))
                    self.seen_files[key] = set(cur)
                    continue
                seen = self.seen_files[key] = set(saved)
            new = [p for p in cur if p not in seen and not p.lower().endswith(PARTIAL) and (env["practice"] or time.time() - cur[p] > 2)]
            for p in new:
                seen.add(p)
                engines = [e for e in (o.get("engines") or []) if e != "defender" or env["practice"] is False]
                try:
                    res = S.scan([p], tuple(engines or ("builtin",)), phase="guard")
                except Exception as e:
                    res = dict(status="error", threats=[], warnings=[], message=str(e))
                b.scan_log("guard", p, res, demo=int(env["practice"]))
                if res["status"] in ("infected", "suspicious"):
                    names = "、".join((t.get("name") or "") for t in (res.get("threats") or res.get("warnings") or [])[:3])
                    b.alert("download", "danger" if res["status"] == "infected" else "warn",
                            ("新檔案有病毒：%s" if res["status"] == "infected" else "新檔案可疑：%s") % os.path.basename(p),
                            "%s\n位置：%s\n建議：按「隔離」把它關進隔離區（可以還原）。" % (names, p), ref=p, practice=env["practice"])
                    n += 1
            if new:
                b.baseline(key, sorted(seen))
        return n

    # ------------------------------------------------------------ 蜜罐通知
    def on_honey(self, e):
        """蜜罐被連線：模擬攻擊（127.0.1.x）和自己測試（127.0.0.1）不警示；從虛擬機網路來的要警示。"""
        ip = str(e.get("src_ip", ""))
        if e.get("kind") != "connect" or ip.startswith("127.") or not self.db:
            return
        if not self.opts.get("guard_honeypot", True):
            return
        if time.time() - self.honey_last.get(ip, 0) < 600:
            return
        self.honey_last[ip] = time.time()
        from .core import Base
        Base(self.db).alert("honeypot", "warn", "蜜罐被連線：%s 連到 %s 服務" % (ip, e.get("service")),
                            "有一台機器（%s）主動連到你的蜜罐。蜜罐沒有任何正常用途，會連進來的通常是掃描工具或已經中毒的機器。"
                            "請到「蜜罐實驗室」看它做了什麼。" % ip, ref=ip)


GUARD = Guard()


# ====================================================================== 處理警示：停用開機項目、隔離檔案
def disable_startup(base, env, item):
    base.need("GUARD", 2)
    loc, name = item.get("loc", ""), item.get("name", "")
    if env["practice"]:
        reg = _preg(env)
        reg["run"] = [r for r in reg.get("run", []) if not (r["name"] == name and r["loc"] == loc)]
        json.dump(reg, open(env["registry"], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        if loc == "啟動資料夾" and os.path.isfile(item.get("cmd", "")):
            winutil.sandbox_recycle([item["cmd"]], env["recycle"])
        base.log("startup_disable", "（練習）" + name)
        return dict(ok=True, how="已從虛擬電腦的開機項目移除")
    if loc.startswith("LaunchAgents（目前使用者）"):
        p = item.get("path") or item.get("id", "")[4:]
        if not os.path.isfile(p):
            return dict(ok=False, how="找不到這個 plist（可能已經移除了）")
        try:
            subprocess.run(["launchctl", "bootout", "gui/%d" % os.getuid(), p], capture_output=True, timeout=30)
        except Exception:
            pass
        ok, bad = winutil.to_recycle([p])
        base.log("startup_disable", name, "LaunchAgents")
        return dict(ok=bool(ok), how="已停止並把 plist 移到垃圾桶（可以放回原處）")
    if loc.startswith("Launch"):
        return dict(ok=False, how="這是全電腦的背景程式（/Library），需要系統管理員：在「系統設定 → 一般 → 登入項目與延伸功能」關閉，"
                                  "或用終端機 sudo 移除 %s" % (item.get("path") or ""))
    if loc == "啟動資料夾":
        ok, bad = winutil.to_recycle([item["cmd"]])
        base.log("startup_disable", name, "啟動資料夾")
        return dict(ok=bool(ok), how="捷徑已移到資源回收筒（可以還原）")
    if loc.startswith("HKCU"):
        key = r"HKCU\Software\Microsoft\Windows\CurrentVersion\%s" % ("RunOnce" if "RunOnce" in loc else "Run")
        bk = os.path.join(base.out_dir(), "登錄備份")
        os.makedirs(bk, exist_ok=True)
        with open(os.path.join(bk, "開機項目-%s-%s.txt" % (re.sub(r'[\\/:*?"<>|]', "_", name), time.strftime("%Y%m%d%H%M%S"))),
                  "w", encoding="utf-8") as f:
            f.write("%s\n%s\n%s\n" % (key, name, item.get("cmd", "")))
        r = subprocess.run(["reg", "delete", key, "/v", name, "/f"], capture_output=True, creationflags=winutil.NO_WINDOW)
        base.log("startup_disable", name, key)
        return dict(ok=r.returncode == 0, how="已從登錄移除（原本的指令備份在「文件\\資料助秘蜜罐觀測\\登錄備份」）")
    return dict(ok=False, how="這是全電腦的開機項目（HKLM），請用系統管理員身分在「工作管理員 → 啟動應用程式」停用")


def quarantine_file(base, env, path):
    base.need("SCAN", 1)
    if not os.path.isfile(path):
        return dict(ok=False, how="檔案已經不在了（可能已被 Defender 處理）")
    q = S.quarantine(path)
    base.log("quarantine", path)
    return dict(ok=True, how="已關進隔離區", q=q)


# ====================================================================== 電腦健康檢查
def health(env):
    items = []

    def add(state, title, detail, fix=""):
        items.append(dict(state=state, title=title, detail=detail, fix=fix))
    if env["practice"]:
        h = _preg(env).get("health", {})
        d = defender_state(env)
        add("ok" if d["rt"] else "bad", "Defender 即時保護", "開啟中" if d["rt"] else "已關閉（虛擬電腦）", "security")
        add("ok" if h.get("firewall", True) else "bad", "Windows 防火牆", "全部開啟" if h.get("firewall", True) else "公用網路的防火牆被關閉", "firewall")
        add("warn" if h.get("rdp") else "ok", "遠端桌面", "已開啟：駭客最常掃的服務（3389）" if h.get("rdp") else "關閉", "")
        add("bad" if h.get("smb1") else "ok", "SMBv1（WannaCry 勒索病毒利用的老舊協定）", "已開啟，請關閉" if h.get("smb1") else "關閉", "")
        add("ok" if h.get("uac", True) else "bad", "使用者帳戶控制（UAC）", "開啟" if h.get("uac", True) else "關閉", "")
        add("warn" if h.get("guest") else "ok", "來賓帳戶", "已啟用" if h.get("guest") else "停用", "")
    elif env.get("mac"):
        _health_mac(add)
    else:
        d = defender_state(env)
        if d is None:
            add("warn", "Microsoft Defender", "讀不到 Defender 狀態（可能用了其他防毒軟體）", "security")
        else:
            add("ok" if d["rt"] else "bad", "Defender 即時保護", "開啟中" if d["rt"] else "已關閉！請到 Windows 安全性開啟", "security")
            age = d.get("sig_age")
            if age is not None:
                add("ok" if age <= 3 else "warn", "病毒碼", "%s 天前更新" % age, "security")
        fw = winutil.powershell_json("Get-NetFirewallProfile | Select-Object Name, Enabled", 30)
        if fw:
            off = [x["Name"] for x in fw if not x.get("Enabled")]
            add("bad" if off else "ok", "Windows 防火牆", ("這些網路的防火牆被關閉：" + "、".join(off)) if off else "網域、私人、公用網路全部開啟", "firewall")
        if os.name == "nt":
            import winreg

            def rv(path, name, hive=winreg.HKEY_LOCAL_MACHINE):
                try:
                    k = winreg.OpenKey(hive, path)
                    v = winreg.QueryValueEx(k, name)[0]
                    winreg.CloseKey(k)
                    return v
                except OSError:
                    return None
            rdp = rv(r"SYSTEM\CurrentControlSet\Control\Terminal Server", "fDenyTSConnections")
            add("warn" if rdp == 0 else "ok", "遠端桌面", "已開啟：駭客最常掃的服務（3389）；不用時建議關閉" if rdp == 0 else "關閉")
            smb1 = rv(r"SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters", "SMB1")
            mrx = rv(r"SYSTEM\CurrentControlSet\Services\mrxsmb10", "Start")
            add("bad" if smb1 == 1 or mrx in (2, 3) else "ok", "SMBv1（WannaCry 勒索病毒利用的老舊協定）",
                "可能已開啟，建議在「開啟或關閉 Windows 功能」取消 SMB 1.0" if smb1 == 1 or mrx in (2, 3) else "關閉")
            uac = rv(r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System", "EnableLUA")
            add("ok" if uac != 0 else "bad", "使用者帳戶控制（UAC）", "開啟" if uac != 0 else "已關閉：程式可以不經你同意取得系統權限")
            g = winutil.powershell_json("Get-LocalUser | Where-Object { $_.SID -like '*-501' } | Select-Object Enabled", 20)
            if g:
                add("warn" if g[0].get("Enabled") else "ok", "來賓帳戶", "已啟用，建議停用" if g[0].get("Enabled") else "停用")
    listen, _ = net_state(env)
    add("ok" if len(listen) <= 6 else "warn", "對外開放的連接埠", "%d 個：%s" % (len(listen), "、".join(
        "%s:%s" % (x["proc"], x["port"]) for x in listen[:12])) if listen else "沒有")
    st = startup_items(env)
    add("ok" if len(st) <= 12 else "warn", "開機自動執行項目", "%d 個（太多會拖慢開機；看看有沒有不認識的）" % len(st))
    from .cleaner import drives
    for dv in drives(env)[:3]:
        pct = dv["free"] * 100 / max(1, dv["total"])
        add("ok" if pct >= 15 else "warn" if pct >= 7 else "bad", "磁碟 %s 剩餘空間" % dv["path"],
            "剩 %.0f%%（%.1f GB）" % (pct, dv["free"] / 1024 ** 3) + ("：建議用「釋放空間」清理" if pct < 15 else ""))
    score = max(0, 100 - sum(18 if i["state"] == "bad" else 6 if i["state"] == "warn" else 0 for i in items))
    return dict(items=items, score=score, admin=winutil.is_admin(), practice=env["practice"])


def _sh(cmd, timeout=20):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return (r.stdout + r.stderr).decode("utf-8", "replace").strip()
    except Exception:
        return ""


def _health_mac(add):
    fw = _sh(["/usr/libexec/ApplicationFirewall/socketfilterfw", "--getglobalstate"])
    on = "enabled" in fw.lower() or "State = 1" in fw or "State = 2" in fw
    add("ok" if on else "warn", "macOS 防火牆", "開啟" if on else "關閉：建議到「系統設定 → 網路 → 防火牆」開啟", "firewall")
    gk = _sh(["spctl", "--status"])
    add("ok" if "enabled" in gk else "bad", "Gatekeeper（只允許安全的 App）", "開啟" if "enabled" in gk else
        "已關閉：任何來路不明的 App 都能直接執行", "security")
    fv = _sh(["fdesetup", "status"])
    add("ok" if "On" in fv else "warn", "FileVault 磁碟加密", "開啟" if "On" in fv else "關閉：電腦遺失時資料可能被讀走", "security")
    sip = _sh(["csrutil", "status"])
    add("ok" if "enabled" in sip else "bad", "系統完整性保護（SIP）", "開啟" if "enabled" in sip else "已關閉：系統檔案可能被竄改")
    xp = _sh(["defaults", "read", "/Library/Apple/System/Library/CoreServices/XProtect.bundle/Contents/Info.plist",
              "CFBundleShortVersionString"])
    add("ok" if xp and re.match(r"^\d", xp) else "warn", "XProtect 內建防毒", ("版本 " + xp) if xp and re.match(r"^\d", xp)
        else "讀不到版本：請確認「系統設定 → 一般 → 軟體更新 → 自動更新」有打開安全性回應", "security")
    ssh = any(x["port"] == 22 for x in _net_mac()[0])
    add("warn" if ssh else "ok", "遠端登入（SSH）", "已開啟：不用時建議到「系統設定 → 一般 → 共享」關閉" if ssh else "沒有偵測到開啟")


def failed_logons(limit=20):
    """Windows 登入失敗紀錄（事件 4625，需要系統管理員身分才讀得到）。"""
    if os.name != "nt":
        return dict(ok=False, rows=[], note="macOS 不提供這項紀錄：可以用「主控台」App 搜尋 authentication failure")
    if not winutil.is_admin():
        return dict(ok=False, rows=[], note="讀取安全性紀錄需要用系統管理員身分開啟本程式")
    rows = winutil.powershell_json("Get-WinEvent -FilterHashtable @{LogName='Security';Id=4625} -MaxEvents %d -ErrorAction "
                                   "SilentlyContinue | Select-Object TimeCreated, @{n='User';e={$_.Properties[5].Value}}, "
                                   "@{n='IP';e={$_.Properties[19].Value}}" % int(limit), 60)
    return dict(ok=True, rows=rows, note="")
