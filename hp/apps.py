"""移除程式：列出已安裝的程式（傳統程式＋市集 App）、解除安裝、清除殘留檔案與登錄。

* 解除安裝一律執行程式「自己的」解除安裝程式（和 Windows 設定裡按「解除安裝」一樣），需要系統管理員時 Windows 會跳出確認。
* 解除安裝完成後再找殘留：安裝資料夾、AppData、ProgramData、開始功能表捷徑、目前使用者登錄 HKCU\\Software。
  只列出名稱完全對得上的項目，由使用者勾選；檔案移到資源回收筒、登錄先匯出 .reg 備份再刪除。
* 練習模式用虛擬電腦的 apps.json（假的程式），解除安裝只會動虛擬電腦的資料夾。
"""
import json
import os
import re
import shutil
import subprocess
import time

from . import winutil
from .core import BizError

UNINST = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
# 這些名字很多程式共用，不能因為名字相同就當成殘留
SHARED = {"microsoft", "windows", "common files", "intel", "amd", "nvidia", "realtek", "google", "mozilla", "adobe", "apple",
          "packages", "temp", "programs", "microsoft shared", "windowsapps", "installshield installation information",
          "package cache", "regid.1991-06.com.microsoft", "oracle", "java", "python", "nodejs", "steam", "epic games"}
# 程式名稱裡太常見的英文字，不能單獨拿來比對
GENERIC = {"reader", "player", "tools", "tool", "update", "updater", "setup", "lite", "free", "plus", "edition", "viewer", "office",
           "driver", "drivers", "service", "services", "client", "manager", "studio", "suite", "toolbar", "runtime", "system",
           "windows", "microsoft", "software", "application", "app", "apps", "security", "browser", "helper", "launcher", "desktop",
           "professional", "home", "basic", "standard", "premium", "ultimate", "express", "trial", "beta", "version", "files",
           "data", "media", "video", "audio", "music", "photo", "image", "game", "games", "online", "cloud", "sync", "backup",
           "remote", "connect", "agent", "framework", "library", "redistributable", "package", "support", "assistant"}


# ====================================================================== 已安裝的程式
def _reg_apps():
    import winreg
    out = {}
    views = [(winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY, "HKLM"), (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY, "HKLM32"),
             (winreg.HKEY_CURRENT_USER, 0, "HKCU")]
    for hive, flag, hname in views:
        try:
            k = winreg.OpenKey(hive, UNINST, 0, winreg.KEY_READ | flag)
        except OSError:
            continue
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(k, i)
            except OSError:
                break
            i += 1
            try:
                sk = winreg.OpenKey(k, sub)
            except OSError:
                continue
            v = {}
            j = 0
            while True:
                try:
                    n, val, _ = winreg.EnumValue(sk, j)
                except OSError:
                    break
                v[n] = val
                j += 1
            winreg.CloseKey(sk)
            name = str(v.get("DisplayName") or "").strip()
            if not name or v.get("SystemComponent") == 1 or v.get("ParentKeyName") or v.get("ReleaseType") in (
                    "Update", "Hotfix", "Security Update") or not (v.get("UninstallString") or v.get("QuietUninstallString")):
                continue
            if re.match(r"^(KB\d+|Security Update|Update for)", name):
                continue
            key = (name.lower(), str(v.get("DisplayVersion") or ""))
            if key in out:
                continue
            out[key] = dict(id="%s|%s" % (hname, sub), name=name, publisher=str(v.get("Publisher") or ""),
                            version=str(v.get("DisplayVersion") or ""), date=_date(v.get("InstallDate")),
                            size=int(v.get("EstimatedSize") or 0) * 1024, location=str(v.get("InstallLocation") or "").strip('"'),
                            uninstall=str(v.get("UninstallString") or ""), quiet=str(v.get("QuietUninstallString") or ""),
                            icon=str(v.get("DisplayIcon") or "").split(",")[0].strip('"'), hive=hname, key=sub,
                            msi=bool(v.get("WindowsInstaller")), kind="desktop", user=hname == "HKCU")
        winreg.CloseKey(k)
    return list(out.values())


def _date(s):
    s = str(s or "")
    return "%s-%s-%s" % (s[:4], s[4:6], s[6:8]) if re.match(r"^\d{8}$", s) else ""


def _store_apps():
    """市集 App（只有目前使用者裝的、可以移除的）。"""
    rows = winutil.powershell_json(
        "Get-AppxPackage | Where-Object { -not $_.IsFramework -and -not $_.NonRemovable -and $_.SignatureKind -eq 'Store' } | "
        "Select-Object Name, PackageFullName, Version, Publisher, InstallLocation", timeout=90)
    out = []
    for r in rows:
        name = r.get("Name") or ""
        pub = re.sub(r"^CN=([^,]+).*$", r"\1", r.get("Publisher") or "")
        out.append(dict(id="APPX|" + (r.get("PackageFullName") or ""), name=_pretty_appx(name), publisher=pub,
                        version=r.get("Version") or "", date="", size=0, location=r.get("InstallLocation") or "",
                        uninstall="", quiet="", icon="", hive="APPX", key=r.get("PackageFullName") or "", msi=False,
                        kind="store", user=True, pkg=name))
    return out


def _pretty_appx(n):
    n = re.sub(r"^(Microsoft|MicrosoftCorporationII|Clipchamp|[0-9A-F]{4,}\.)\.?", "", n)
    return n.replace(".", " ").strip() or n


# ====================================================================== macOS：/Applications 裡的 .app
def _mac_app_info(path):
    import plistlib
    try:
        with open(os.path.join(path, "Contents", "Info.plist"), "rb") as f:
            pl = plistlib.load(f)
    except Exception:
        pl = {}
    bid = str(pl.get("CFBundleIdentifier") or "")
    name = str(pl.get("CFBundleDisplayName") or pl.get("CFBundleName") or "").strip() or os.path.splitext(os.path.basename(path))[0]
    stem = os.path.splitext(os.path.basename(path))[0]
    if len(stem) > len(name) or re.search(r"[\u4e00-\u9fff]", stem):
        name = stem                                       # 資料夾名稱通常比較完整（例如中文名稱）
    parts = bid.split(".")
    pub = parts[1] if len(parts) >= 3 and parts[0] in ("com", "org", "net", "io", "jp", "tw", "de", "co") else ""
    try:
        mt = time.strftime("%Y-%m-%d", time.localtime(os.stat(path).st_mtime))
    except OSError:
        mt = ""
    mas = os.path.exists(os.path.join(path, "Contents", "_MASReceipt"))
    return dict(id="MAC|" + path, name=name, publisher=pub, version=str(pl.get("CFBundleShortVersionString") or ""),
                date=mt, size=0, location=path, uninstall="", quiet="", icon="", hive="MAC", key=bid, bid=bid, msi=False,
                kind="store" if mas else "desktop", user=path.startswith(os.path.expanduser("~")))


def _mac_apps():
    out, seen = [], set()
    for base in ("/Applications", os.path.expanduser("~/Applications")):
        try:
            names = sorted(os.listdir(base))
        except OSError:
            continue
        cands = []
        for n in names:
            p = os.path.join(base, n)
            if n.endswith(".app"):
                cands.append(p)
            elif os.path.isdir(p) and not os.path.islink(p) and n != "Utilities":   # 放在資料夾裡的 App（例如 Adobe）
                try:
                    cands += [os.path.join(p, s) for s in os.listdir(p) if s.endswith(".app")]
                except OSError:
                    pass
        for p in cands:
            a = _mac_app_info(p)
            if a["bid"].startswith("com.apple.") or p in seen:
                continue                                  # 系統內建 App（Safari 等）不能移除
            seen.add(p)
            out.append(a)
    return out


def _mac_running(a):
    try:
        import psutil
        loc = a["location"].rstrip("/") + "/"
        for p in psutil.process_iter(["exe"]):
            if (p.info.get("exe") or "").startswith(loc):
                return True
    except Exception:
        pass
    return False


def _mac_uninstall(task, base, a):
    if _mac_running(a):
        raise BizError("「%s」還開著，請先結束它（在 Dock 圖示按右鍵 →「結束」）再移除" % a["name"])
    task.step(0.3, "把「%s」移到垃圾桶…（如果是系統管理員安裝的，macOS 會請你輸入密碼）" % a["name"])
    ok, bad = winutil.to_recycle([a["location"]])
    gone = not os.path.exists(a["location"])
    result = "ok" if gone else "failed"
    base.app_log(False, a["name"], "uninstall", result, publisher=a["publisher"], version=a["version"],
                 nbytes=a["size"] if gone else 0, detail="trash")
    base.log("uninstall", a["name"], result)
    out = dict(app=a, removed=gone, code=0 if gone else 1)
    if gone:
        task.step(0.9, "尋找殘留檔案…")
        from . import env as ENV
        out["leftovers"] = leftovers(task, ENV.real(), a)
    else:
        raise BizError("沒有移到垃圾桶（可能取消了密碼視窗，或沒有允許本程式控制 Finder）")
    return out


MAC_LIB_DIRS = [("Application Support", "App 的資料", True), ("Caches", "App 的快取", True), ("Logs", "App 的紀錄檔", True),
                ("Preferences", "App 的設定檔", False), ("Saved Application State", "視窗狀態", False),
                ("Containers", "App Store App 的資料", False), ("Group Containers", "App 群組共用資料", False),
                ("HTTPStorages", "網路連線資料", False), ("WebKit", "內建網頁資料", False), ("Cookies", "Cookies", False),
                ("Application Scripts", "App 腳本", False), ("LaunchAgents", "開機自動執行（殘留的背景程式）", False)]


def _mac_leftovers(env, a, toks, add):
    lib = env.get("library") or os.path.expanduser("~/Library")
    bid = (a.get("bid") or a.get("key") or "").lower()
    for sub, why, by_name in MAC_LIB_DIRS:
        d = os.path.join(lib, sub)
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            low = n.lower()
            stem = re.sub(r"\.(plist|savedstate|binarycookies)$", "", low)
            hit = bool(bid) and (stem == bid or stem.startswith(bid + ".") or (sub == "Group Containers" and stem.endswith("." + bid)))
            if not hit and by_name and stem in toks:
                hit = True
            if hit:
                p = os.path.join(d, n)
                add("dir" if os.path.isdir(p) else "file", p, why)


def list_apps(task, env, with_store=True, measure=False):
    if env["practice"]:
        apps = _practice_apps(env)
    elif env.get("mac"):
        task.step(0.1, "讀取「應用程式」資料夾…")
        apps = _mac_apps()
    else:
        if os.name != "nt":
            raise BizError("移除程式目前只支援 Windows 與 macOS")
        task.step(0.1, "讀取已安裝的程式…")
        apps = _reg_apps()
        if with_store:
            task.step(0.4, "讀取市集 App…")
            try:
                apps += _store_apps()
            except Exception:
                pass
    if measure:                      # 沒有登記大小的程式，量安裝資料夾
        todo = [a for a in apps if not a["size"] and a["location"] and os.path.isdir(a["location"])]
        for i, a in enumerate(todo):
            task.step(0.5 + 0.5 * i / max(1, len(todo)), "計算大小：" + a["name"])
            from .cleaner import _dir_size
            a["size"], _ = _dir_size(a["location"], task)
            a["measured"] = True
    apps.sort(key=lambda a: (-a["size"], a["name"].lower()))
    return dict(apps=apps, admin=winutil.is_admin(), practice=env["practice"])


def _practice_apps(env):
    try:
        return json.load(open(env["apps"], encoding="utf-8"))
    except Exception:
        return []


def _find(env, app_id):
    if env["practice"]:
        a = next((x for x in _practice_apps(env) if x["id"] == app_id), None)
    elif app_id.startswith("MAC|"):
        p = app_id[4:]
        a = _mac_app_info(p) if p.endswith(".app") and os.path.isdir(p) else None
    elif app_id.startswith("APPX|"):
        a = next((x for x in _store_apps() if x["id"] == app_id), None)
    else:
        a = next((x for x in _reg_apps() if x["id"] == app_id), None)
    if not a:
        raise BizError("找不到這個程式（可能已經移除了），請重新整理清單")
    return a


# ====================================================================== 解除安裝
def _msi_cmd(cmd):
    """MsiExec /I{GUID} 是「修改」：換成 /X{GUID}（移除）。"""
    m = re.search(r"msiexec(\.exe)?\s+/[IiXx]\s*(\{[0-9A-Fa-f-]+\})", cmd)
    if m:
        return "MsiExec.exe /X%s" % m.group(2)
    return cmd


def _split_cmd(cmd):
    cmd = cmd.strip()
    if cmd.startswith('"'):
        i = cmd.find('"', 1)
        return cmd[1:i], cmd[i + 1:].strip()
    m = re.match(r"^(.+?\.(exe|cmd|bat))(\s+.*)?$", cmd, re.I)
    if m:
        return m.group(1), (m.group(3) or "").strip()
    parts = cmd.split(" ", 1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def uninstall(task, base, env, app_id):
    a = _find(env, app_id)
    base.need("APPS", 2)
    if env["practice"]:
        return _practice_uninstall(task, base, env, a)
    if a["hive"] == "MAC":
        return _mac_uninstall(task, base, a)
    task.step(0.1, "執行「%s」的解除安裝程式…請照著畫面上的解除安裝視窗操作" % a["name"])
    t0 = time.time()
    if a["kind"] == "store":
        winutil.powershell("Remove-AppxPackage -Package '%s'" % a["key"].replace("'", "''"), timeout=600)
        code = 0
    else:
        cmd = _msi_cmd(a["uninstall"] or a["quiet"])
        exe, args = _split_cmd(cmd)
        try:
            p = subprocess.Popen(cmd if not exe.lower().endswith("msiexec.exe") else ["msiexec.exe"] + args.split(),
                                 creationflags=0)
            while p.poll() is None:
                task.step(None)
                time.sleep(0.5)
            code = p.returncode
        except OSError as e:
            if getattr(e, "winerror", 0) == 740:          # 需要提升權限 → 跳出 Windows 的確認視窗（由使用者按「是」）
                code = winutil.run_elevated(exe, args)
                if code is None:
                    base.app_log(False, a["name"], "uninstall", "cancelled", publisher=a["publisher"], version=a["version"])
                    raise BizError("已取消（沒有允許以系統管理員身分執行）")
            else:
                raise BizError("無法執行解除安裝程式：%s" % e)
        # 有些解除安裝程式會另外開一個程序（例如複製到暫存再執行），等登錄的項目消失
        for _ in range(240):
            task.step(None, "等待解除安裝完成…")
            if not _still_installed(a):
                break
            if time.time() - t0 > 20 and code not in (0, None):
                break
            time.sleep(1)
    gone = not _still_installed(a)
    result = "ok" if gone else ("cancelled" if code not in (0, None) else "failed")
    base.app_log(False, a["name"], "uninstall", result, publisher=a["publisher"], version=a["version"],
                 nbytes=a["size"] if gone else 0, detail="exit=%s" % code)
    base.log("uninstall", a["name"], result)
    out = dict(app=a, removed=gone, code=code)
    if gone:
        task.step(0.9, "尋找殘留檔案…")
        out["leftovers"] = leftovers(task, env, a)
    return out


def _still_installed(a):
    if a["kind"] == "store":
        return bool(winutil.powershell("(Get-AppxPackage | Where-Object { $_.PackageFullName -eq '%s' }).Name" % a["key"]).strip())
    import winreg
    hive = winreg.HKEY_CURRENT_USER if a["hive"] == "HKCU" else winreg.HKEY_LOCAL_MACHINE
    flag = winreg.KEY_WOW64_32KEY if a["hive"] == "HKLM32" else (winreg.KEY_WOW64_64KEY if a["hive"] == "HKLM" else 0)
    try:
        winreg.CloseKey(winreg.OpenKey(hive, UNINST + "\\" + a["key"], 0, winreg.KEY_READ | flag))
        return True
    except OSError:
        return False


# ====================================================================== 殘留
def _tokens(a):
    """拿來比對資料夾名稱的關鍵字：程式名稱（去掉版本、位元數）、發行者。"""
    name = re.sub(r"\(.*?\)|\bv?\d+(\.\d+)+\b|\bx64\b|\bx86\b|\b64-bit\b|\b32-bit\b|\bversion\b", "", a["name"], flags=re.I)
    name = re.sub(r"\s+", " ", name).strip(" -_")
    toks = {name.lower()}
    words = name.split()
    if len(words) > 1:
        toks.add(words[0].lower())
        toks |= {w.lower() for w in words if re.match(r"^[A-Za-z][A-Za-z0-9]{3,}$", w) and w.lower() not in GENERIC}
    pub = re.sub(r",?\s*(inc|ltd|llc|corp|corporation|co|gmbh|limited)\.?$", "", a["publisher"] or "", flags=re.I).strip()
    pubs = {pub.lower()} if pub else set()
    if a.get("location"):
        toks.add(os.path.basename(a["location"].rstrip("\\/")).lower())
    toks = {t for t in toks if len(t) >= 3 and t not in SHARED}
    pubs = {p for p in pubs if len(p) >= 3 and p not in SHARED}
    return toks, pubs


def leftovers(task, env, a):
    toks, pubs = _tokens(a)
    found = []

    def add(kind, path, why):
        if any(f["path"].lower() == path.lower() for f in found):
            return
        size = 0
        if kind == "dir":
            from .cleaner import _dir_size
            size, _ = _dir_size(path)
        elif kind == "file":
            size = os.path.getsize(path)
        found.append(dict(kind=kind, path=path, size=size, why=why))

    if a.get("location") and os.path.isdir(a["location"]):
        add("dir", a["location"], "原本的安裝資料夾")
    if env.get("mac"):
        _mac_leftovers(env, a, toks, add)
        return found
    bases = list(env["program_files"]) + [env["appdata"], env["localappdata"], env["programdata"],
                                         os.path.join(os.path.dirname(env["localappdata"]), "LocalLow")]
    for b in bases:
        if not os.path.isdir(b):
            continue
        try:
            names = os.listdir(b)
        except OSError:
            continue
        for n in names:
            low = n.lower()
            p = os.path.join(b, n)
            if not os.path.isdir(p):
                continue
            if low in toks:
                add("dir", p, "名稱和程式相同")
            elif low in pubs:                        # 發行者資料夾：裡面只剩這個程式（或已經空了）才算
                try:
                    subs = [s.lower() for s in os.listdir(p)]
                except OSError:
                    continue
                dirs = [s for s in subs if os.path.isdir(os.path.join(p, s))]
                if not dirs or all(s in toks for s in dirs):
                    add("dir", p, "發行者的資料夾（裡面只剩這個程式的東西）")
                else:
                    for s in os.listdir(p):
                        if s.lower() in toks:
                            add("dir", os.path.join(p, s), "發行者資料夾裡的程式資料夾")
    for sm in env["start_menu"]:
        if not os.path.isdir(sm):
            continue
        for n in os.listdir(sm):
            p = os.path.join(sm, n)
            base = os.path.splitext(n)[0].lower()
            if base in toks or any(base.startswith(t) for t in toks if len(t) >= 5):
                add("dir" if os.path.isdir(p) else "file", p, "開始功能表的捷徑")
    # 目前使用者的登錄：HKCU\Software\<名稱> 或 HKCU\Software\<發行者>\<名稱>
    for rk in _reg_leftovers(env, toks, pubs):
        found.append(dict(kind="reg", path=rk, size=0, why="目前使用者的程式設定（登錄）"))
    return found


def _reg_leftovers(env, toks, pubs):
    if env["practice"]:
        try:
            reg = json.load(open(env["registry"], encoding="utf-8"))
        except Exception:
            return []
        return [k for k in reg.get("software", []) if k.split("\\")[-1].lower() in toks or
                (k.split("\\")[-1].lower() in pubs and not any(x.lower().startswith(k.lower() + "\\") for x in reg.get("software", [])
                                                              if x.split("\\")[-1].lower() not in toks))]
    import winreg
    out = []
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software")
    except OSError:
        return out
    i = 0
    while True:
        try:
            n = winreg.EnumKey(k, i)
        except OSError:
            break
        i += 1
        low = n.lower()
        if low in toks:
            out.append("HKCU\\Software\\" + n)
        elif low in pubs:
            try:
                pk = winreg.OpenKey(k, n)
                j = 0
                subs = []
                while True:
                    try:
                        subs.append(winreg.EnumKey(pk, j))
                    except OSError:
                        break
                    j += 1
                winreg.CloseKey(pk)
                for s in subs:
                    if s.lower() in toks:
                        out.append("HKCU\\Software\\%s\\%s" % (n, s))
            except OSError:
                pass
    winreg.CloseKey(k)
    return out


def leftovers_for(task, env, app_name, publisher="", location=""):
    """手動找某個名稱的殘留（程式已經移除，但想再檢查一次）。"""
    return leftovers(task, env, dict(name=app_name, publisher=publisher, location=location))


def remove_leftovers(base, env, items, app_name=""):
    """移除使用者勾選的殘留：檔案、資料夾移到資源回收筒；登錄先匯出備份再刪。"""
    base.need("APPS", 2)
    files = [i["path"] for i in items if i.get("kind") in ("dir", "file")]
    regs = [i["path"] for i in items if i.get("kind") == "reg"]
    from .cleaner import _dir_size
    sizes = {}
    for p in files:
        if not os.path.exists(p):
            continue
        if _protected(env, p):
            raise BizError("這個位置不能刪除：%s" % p)
        sizes[p] = _dir_size(p)[0] if os.path.isdir(p) else os.path.getsize(p)
    ok, bad = winutil.sandbox_recycle(list(sizes), env["recycle"]) if env["practice"] else winutil.to_recycle(list(sizes))
    reg_ok, reg_bad, backup = [], [], ""
    if regs:
        if env["practice"]:
            reg = json.load(open(env["registry"], encoding="utf-8"))
            keep = [k for k in reg.get("software", []) if not any(k == r or k.startswith(r + "\\") for r in regs)]
            reg_ok = [r for r in regs]
            reg["software"] = keep
            json.dump(reg, open(env["registry"], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        else:
            backup = _reg_backup(base, regs)
            for r in regs:
                if not r.startswith("HKCU\\Software\\") or r.count("\\") < 2:
                    reg_bad.append(r)
                    continue
                rr = subprocess.run(["reg", "delete", r, "/f"], capture_output=True, creationflags=winutil.NO_WINDOW)
                (reg_ok if rr.returncode == 0 else reg_bad).append(r)
    freed = sum(sizes[p] for p in ok)
    base.app_log(env["practice"], app_name or "殘留清理", "leftover", "ok" if not bad and not reg_bad else "failed",
                 items=len(ok) + len(reg_ok), nbytes=freed, detail=json.dumps(dict(files=ok, regs=reg_ok, backup=backup),
                                                                             ensure_ascii=False))
    base.log("leftover", app_name, "%d 個檔案、%d 個登錄" % (len(ok), len(reg_ok)))
    return dict(ok=ok, failed=bad, reg_ok=reg_ok, reg_failed=reg_bad, freed=freed, backup=backup)


def _protected(env, p):
    p = os.path.normcase(os.path.abspath(p))
    roots = [env["windir"], env["home"], env["appdata"], env["localappdata"], env["programdata"]] + list(env["program_files"])
    if any(p == os.path.normcase(os.path.abspath(r)) for r in roots if r):
        return True                                    # 不能整個刪掉這些根資料夾
    if p.startswith(os.path.normcase(os.path.abspath(env["windir"])) + os.sep):
        return True
    lib = env.get("library")
    if lib and (p == os.path.normcase(lib) or os.path.dirname(p) == os.path.normcase(lib)):
        return True                                    # ~/Library 和它底下的 Caches、Preferences… 本身不能刪
    if len(p) <= 3:
        return True
    return False


def _reg_backup(base, regs):
    d = os.path.join(base.out_dir(), "登錄備份")
    os.makedirs(d, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(d, "殘留登錄-%s.reg" % stamp)
    parts = []
    for i, r in enumerate(regs):
        tmp = os.path.join(d, "_tmp%d.reg" % i)
        rr = subprocess.run(["reg", "export", r, tmp, "/y"], capture_output=True, creationflags=winutil.NO_WINDOW)
        if rr.returncode == 0 and os.path.isfile(tmp):
            with open(tmp, encoding="utf-16") as f:
                t = f.read()
            parts.append(t if not parts else t.split("\n", 1)[1])
            os.remove(tmp)
    if parts:
        with open(path, "w", encoding="utf-16") as f:
            f.write("\n".join(parts))
        return path
    return ""


# ====================================================================== 練習模式
def _practice_uninstall(task, base, env, a):
    """虛擬程式：刪掉 Program Files 裡的資料夾（像真的解除安裝程式一樣），但故意留下 AppData 殘留讓使用者練習清除。"""
    for i in range(6):
        task.step(0.1 + i * 0.12, "（練習）執行「%s」的解除安裝程式…" % a["name"])
        time.sleep(0.35)
    if a.get("location") and os.path.isdir(a["location"]):
        shutil.rmtree(a["location"], ignore_errors=True)
    for lnk in a.get("shortcuts_removed_by_uninstaller", []):
        try:
            os.remove(lnk)
        except OSError:
            pass
    apps = [x for x in _practice_apps(env) if x["id"] != a["id"]]
    json.dump(apps, open(env["apps"], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    base.app_log(True, a["name"], "uninstall", "ok", publisher=a["publisher"], version=a["version"], nbytes=a["size"])
    base.log("uninstall", "（練習）" + a["name"], "ok")
    task.step(0.9, "尋找殘留檔案…")
    return dict(app=a, removed=True, code=0, leftovers=leftovers(task, env, dict(a, location="")))
