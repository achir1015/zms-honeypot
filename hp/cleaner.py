"""釋放磁碟空間：磁碟總覽、可以清理的項目（暫存、快取、錯誤報告、更新快取、資源回收筒、舊下載）、
資料夾佔用分析、大檔案、重複檔案。

安全規則：
* 「暫存與快取」類：程式會自己重新產生，直接刪除；正在使用中的檔案刪不掉就略過（不會強制）。
* 「使用者的檔案」類（舊下載、大檔案、重複檔）：一律移到資源回收筒，後悔還能還原；而且只刪使用者勾選的檔案。
* 絕不碰 Windows、Program Files 底下的檔案（大檔案、重複檔會標示「系統檔，不能刪」）。
* 練習模式只在虛擬電腦（data/sandbox）裡面動作。
"""
import hashlib
import heapq
import os
import shutil
import stat as _st
import sys
import time

from . import winutil
from .core import BizError

REPARSE = 0x400
INSTALLER_EXT = {".exe", ".msi", ".msix", ".appx", ".zip", ".7z", ".rar", ".iso", ".img", ".dmg", ".pkg", ".apk", ".cab",
                 ".tar", ".gz", ".xz", ".bz2"}
SYSTEM_BIG = {"pagefile.sys": "虛擬記憶體分頁檔：Windows 自動管理，不要刪除（可在「系統 → 進階系統設定 → 效能 → 虛擬記憶體」調整大小）",
              "hiberfil.sys": "休眠檔：如果不用「休眠」，可以用系統管理員身分執行 powercfg -h off 關閉，會釋放和記憶體差不多大的空間",
              "swapfile.sys": "市集 App 使用的置換檔：Windows 自動管理，不要刪除",
              "memory.dmp": "當機記憶體傾印：可以在「暫存與快取 → 當機傾印」清除（需要系統管理員）"}


# ====================================================================== 走訪資料夾
def _walk_files(root, task=None, skip=()):
    """產生 (路徑, 大小, 修改時間)；不跟隨捷徑、連結（避免跑到別的磁碟或無窮迴圈）。"""
    stack = [root]
    n = 0
    while stack:
        d = stack.pop()
        try:
            it = os.scandir(d)
        except OSError:
            continue
        with it:
            for e in it:
                try:
                    if e.is_symlink():
                        continue
                    st = e.stat(follow_symlinks=False)
                    if getattr(st, "st_file_attributes", 0) & REPARSE:
                        continue
                    if e.is_dir(follow_symlinks=False):
                        if e.name not in skip and os.path.join(d, e.name) not in skip:
                            stack.append(e.path)
                    else:
                        yield e.path, st.st_size, st.st_mtime
                except OSError:
                    continue
        n += 1
        if task and n % 200 == 0:
            task.step()


def _dir_size(root, task=None):
    tot = cnt = 0
    for _, s, _ in _walk_files(root, task):
        tot += s
        cnt += 1
    return tot, cnt


# ====================================================================== 磁碟總覽
def drives(env):
    if env.get("drives"):                                    # 練習模式：虛擬 C:
        out = []
        for d in env["drives"]:
            used_real, _ = _dir_size(d["path"])
            base = _sandbox_base_used(env)
            used = base + used_real
            out.append(dict(path=d["path"], label=d["label"], total=d["total"], used=used, free=d["total"] - used,
                            fs="NTFS（虛擬）", system=True, virtual=True))
        return out
    import psutil
    out = []
    for p in psutil.disk_partitions(all=False):
        if "cdrom" in p.opts or not p.fstype:
            continue
        if sys.platform == "darwin" and (p.mountpoint.startswith("/System/Volumes") or p.mountpoint.startswith("/private/")
                                         or not (p.mountpoint == "/" or p.mountpoint.startswith("/Volumes/"))):
            continue
        try:
            u = psutil.disk_usage(p.mountpoint)
        except OSError:
            continue
        sysdrive = "/" if sys.platform == "darwin" else (os.environ.get("SystemDrive", "C:") + "\\").upper()
        out.append(dict(path=p.mountpoint, label=_vol_label(p.mountpoint), total=u.total, used=u.used, free=u.free,
                        fs=p.fstype, system=(p.mountpoint if sys.platform == "darwin" else p.mountpoint.upper()) == sysdrive, removable="removable" in p.opts))
    return out


def _sandbox_base_used(env):
    import json
    try:
        return int(json.load(open(os.path.join(env["root"], "sandbox.json"), encoding="utf-8")).get("used_base", 0))
    except Exception:
        return 0


def _vol_label(mp):
    if os.name != "nt":
        return "Macintosh HD" if mp == "/" else os.path.basename(mp.rstrip("/")) or mp
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.kernel32.GetVolumeInformationW(mp, buf, 260, None, None, None, None, 0):
            return buf.value or "本機磁碟"
    except Exception:
        pass
    return "本機磁碟"


def system_big_files(env):
    """磁碟根目錄的系統大檔（休眠檔、分頁檔）：只說明，不刪。"""
    root = env["drives"][0]["path"] if env.get("drives") else (os.environ.get("SystemDrive", "C:") + "\\")
    out = []
    try:
        for e in os.scandir(root):
            if e.name.lower() in SYSTEM_BIG:
                try:
                    out.append(dict(name=e.name, size=e.stat(follow_symlinks=False).st_size, note=SYSTEM_BIG[e.name.lower()]))
                except OSError:
                    out.append(dict(name=e.name, size=0, note=SYSTEM_BIG[e.name.lower()]))
    except OSError:
        pass
    return out


# ====================================================================== 可以清理的項目
def _browser_dirs(env):
    lad = env["localappdata"]
    out = []
    for vendor in (("Microsoft", "Edge"), ("Google", "Chrome"), ("BraveSoftware", "Brave-Browser")):
        ud = os.path.join(lad, *vendor, "User Data")
        if not os.path.isdir(ud):
            continue
        for prof in os.listdir(ud):
            if prof == "Default" or prof.startswith("Profile ") or prof == "Guest Profile":
                for sub in (("Cache",), ("Code Cache",), ("GPUCache",), ("Service Worker", "CacheStorage"),
                            ("Service Worker", "ScriptCache")):
                    p = os.path.join(ud, prof, *sub)
                    if os.path.isdir(p):
                        out.append(p)
        for sub in ("ShaderCache", "GrShaderCache"):
            p = os.path.join(ud, sub)
            if os.path.isdir(p):
                out.append(p)
    ff = os.path.join(lad, "Mozilla", "Firefox", "Profiles")
    if os.path.isdir(ff):
        for prof in os.listdir(ff):
            p = os.path.join(ff, prof, "cache2")
            if os.path.isdir(p):
                out.append(p)
    return out


def _exist(*ps):
    return [p for p in ps if p and os.path.isdir(p)]


CATEGORIES = [
    dict(id="temp_user", name="使用者暫存檔", icon="🗑️", kind="cache", admin=False, older=1,
         desc="程式安裝、更新、開啟檔案時留下的暫存檔（%TEMP%）。只刪超過 1 天、沒在使用中的檔案。",
         roots=lambda e: _exist(e["temp"])),
    dict(id="browser", name="瀏覽器快取", icon="🌐", kind="cache", admin=False, older=0,
         desc="Edge、Chrome、Brave、Firefox 存下來的網頁圖片與程式碼。不會刪書籤、密碼與瀏覽紀錄；清完網頁第一次開會慢一點。建議先關掉瀏覽器。",
         roots=_browser_dirs),
    dict(id="thumbs", name="縮圖與圖示快取", icon="🖼️", kind="cache", admin=False, older=0,
         desc="檔案總管的照片縮圖快取，Windows 會自動重建。檔案總管開著時有些檔案刪不掉，屬正常。",
         roots=lambda e: _exist(os.path.join(e["localappdata"], "Microsoft", "Windows", "Explorer")),
         match=lambda p: os.path.basename(p).lower().startswith(("thumbcache_", "iconcache_"))),
    dict(id="wer", name="Windows 錯誤報告", icon="📝", kind="cache", admin=False, older=0,
         desc="程式當掉時 Windows 收集的錯誤報告（已經送出或不再需要）。",
         roots=lambda e: _exist(os.path.join(e["localappdata"], "Microsoft", "Windows", "WER"),
                                os.path.join(e["programdata"], "Microsoft", "Windows", "WER"))),
    dict(id="dumps", name="當機傾印", icon="💥", kind="cache", admin=False, older=0,
         desc="程式或系統當掉時的記憶體傾印檔（給工程師除錯用，一般人用不到）。",
         roots=lambda e: _exist(os.path.join(e["localappdata"], "CrashDumps"), os.path.join(e["windir"], "Minidump"))),
    dict(id="dev", name="開發工具快取", icon="🧰", kind="cache", admin=False, older=0,
         desc="pip、npm、Yarn、NuGet 下載過的套件快取；下次安裝時會重新下載。",
         roots=lambda e: _exist(os.path.join(e["localappdata"], "pip", "cache"), os.path.join(e["localappdata"], "npm-cache"),
                                os.path.join(e["appdata"], "npm-cache"), os.path.join(e["localappdata"], "Yarn", "Cache"),
                                os.path.join(e["localappdata"], "NuGet", "v3-cache"))),
    dict(id="temp_win", name="Windows 暫存檔", icon="🪟", kind="cache", admin=True, older=1,
         desc="C:\\Windows\\Temp。大部分要用系統管理員身分才刪得掉。",
         roots=lambda e: _exist(e["win_temp"])),
    dict(id="wu", name="Windows Update 下載快取", icon="🔄", kind="cache", admin=True, older=0,
         desc="已經安裝完成的更新安裝檔（SoftwareDistribution\\Download）。需要系統管理員身分。",
         roots=lambda e: _exist(os.path.join(e["windir"], "SoftwareDistribution", "Download"))),
    dict(id="delivery", name="傳遞最佳化快取", icon="📡", kind="cache", admin=True, older=0,
         desc="Windows 分享更新檔給區域網路其他電腦用的快取。需要系統管理員身分。",
         roots=lambda e: _exist(os.path.join(e["windir"], "ServiceProfiles", "NetworkService", "AppData", "Local", "Microsoft",
                                             "Windows", "DeliveryOptimization", "Cache"),
                                os.path.join(e["windir"], "SoftwareDistribution", "DeliveryOptimization"))),
    dict(id="recycle", name="資源回收筒", icon="♻️", kind="recycle", admin=False, older=0,
         desc="已經刪除、放在資源回收筒裡的檔案。清空後就不能還原，請先確認裡面沒有要的東西。",
         roots=lambda e: _exist(e["recycle"]) if e.get("recycle") else []),
    dict(id="old_downloads", name="下載資料夾的舊安裝檔", icon="⬇️", kind="user", admin=False, older=-1,
         desc="「下載」資料夾裡很久以前下載的安裝程式、壓縮檔、光碟映像（裝好就用不到了）。會移到資源回收筒。",
         roots=lambda e: _exist(e["downloads"]),
         match=lambda p: os.path.splitext(p)[1].lower() in INSTALLER_EXT, flat=True),
]
# ---------------------------------------------------------------------- macOS
MAC_BROWSER = {"google", "com.google.chrome", "microsoft edge", "com.microsoft.edgemac", "bravesoftware",
               "com.brave.browser", "firefox", "org.mozilla.firefox", "com.apple.safari"}
MAC_DEV = {"pip", "homebrew", "yarn", "com.apple.dt.xcode", "pypoetry", "go-build", "ms-playwright", "node-gyp"}


def _mac_cache_dirs(env):
    """~/Library/Caches 裡的各 App 快取（瀏覽器、開發工具另外列）。"""
    c = env["localappdata"]
    try:
        names = os.listdir(c)
    except OSError:
        return []
    return [os.path.join(c, n) for n in names if n.lower() not in MAC_BROWSER | MAC_DEV and os.path.isdir(os.path.join(c, n))]


def _mac_browser_dirs(env):
    c, sup = env["localappdata"], env["appdata"]
    out = _exist(*[os.path.join(c, n) for n in ("Google", "com.google.Chrome", "Microsoft Edge", "com.microsoft.edgemac",
                                                 "BraveSoftware", "com.brave.Browser", "Firefox", "org.mozilla.firefox",
                                                 "com.apple.Safari")])
    for vendor in (("Google", "Chrome"), ("Microsoft Edge",), ("BraveSoftware", "Brave-Browser")):
        ud = os.path.join(sup, *vendor)
        if not os.path.isdir(ud):
            continue
        for prof in os.listdir(ud):
            if prof == "Default" or prof.startswith("Profile ") or prof == "Guest Profile":
                out += _exist(*[os.path.join(ud, prof, *s) for s in (("Code Cache",), ("GPUCache",),
                                                                     ("Service Worker", "CacheStorage"), ("Service Worker", "ScriptCache"))])
    return out


def _mac_dev_dirs(env):
    c, h = env["localappdata"], env["home"]
    return _exist(os.path.join(c, "pip"), os.path.join(c, "Homebrew"), os.path.join(c, "Yarn"), os.path.join(c, "pypoetry"),
                  os.path.join(c, "go-build"), os.path.join(h, ".npm", "_cacache"), os.path.join(h, ".gradle", "caches"))


MAC_CATEGORIES = [
    dict(id="mac_caches", name="App 快取", icon="🗂️", kind="cache", admin=False, older=1,
         desc="~/Library/Caches 裡各個 App 的快取，App 會自己重新產生。只刪超過 1 天的檔案；建議先把 App 關掉。",
         roots=_mac_cache_dirs),
    dict(id="mac_browser", name="瀏覽器快取", icon="🌐", kind="cache", admin=False, older=0,
         desc="Safari、Chrome、Edge、Brave、Firefox 存下來的網頁圖片與程式碼。不會刪書籤、密碼與瀏覽紀錄。建議先關掉瀏覽器。"
              "（Safari 的快取要給本程式「完整磁碟取用權」才讀得到）",
         roots=_mac_browser_dirs),
    dict(id="mac_logs", name="App 紀錄檔", icon="📝", kind="cache", admin=False, older=1,
         desc="~/Library/Logs 裡 App 的執行紀錄與當機報告（給工程師除錯用）。",
         roots=lambda e: _exist(os.path.join(e["library"], "Logs"))),
    dict(id="mac_temp", name="暫存檔", icon="🗑️", kind="cache", admin=False, older=1,
         desc="程式放在暫存資料夾（$TMPDIR）的檔案。只刪超過 1 天、沒在使用中的檔案。",
         roots=lambda e: _exist(e["temp"])),
    dict(id="mac_dev", name="開發工具快取", icon="🧰", kind="cache", admin=False, older=0,
         desc="pip、Homebrew、npm、Yarn、Gradle 下載過的套件快取；下次安裝時會重新下載。",
         roots=_mac_dev_dirs),
    dict(id="mac_xcode", name="Xcode 暫存", icon="🔨", kind="cache", admin=False, older=0,
         desc="Xcode 的 DerivedData（編譯暫存）與模擬器快取，常常有好幾 GB；下次編譯會重新產生。不會刪 Archives。",
         roots=lambda e: _exist(os.path.join(e["library"], "Developer", "Xcode", "DerivedData"),
                                os.path.join(e["library"], "Developer", "CoreSimulator", "Caches"))),
    dict(id="mac_trash", name="垃圾桶", icon="♻️", kind="recycle", admin=False, older=0,
         desc="已經丟到垃圾桶的檔案。清空後就不能還原，請先確認裡面沒有要的東西。（第一次會問要不要允許控制 Finder）",
         roots=lambda e: []),
    dict(id="old_downloads", name="下載資料夾的舊安裝檔", icon="⬇️", kind="user", admin=False, older=-1,
         desc="「下載」資料夾裡很久以前下載的安裝檔（.dmg、.pkg）、壓縮檔（裝好就用不到了）。會移到垃圾桶。",
         roots=lambda e: _exist(e["downloads"]),
         match=lambda p: os.path.splitext(p)[1].lower() in INSTALLER_EXT, flat=True),
]


def categories(env):
    return MAC_CATEGORIES if env.get("mac") else CATEGORIES


CAT = {c["id"]: c for c in CATEGORIES}
CAT.update({c["id"]: c for c in MAC_CATEGORIES if c["id"] not in CAT})


def _items(env, c, opts, task=None):
    """某個類別裡可以清理的檔案：[(路徑, 大小, 修改時間)]。"""
    now = time.time()
    days = c["older"] if c["older"] >= 0 else int(opts.get("old_download_days") or 90)
    out = []
    for root in c["roots"](env):
        if c.get("flat"):
            try:
                it = [(e.path, e.stat().st_size, e.stat().st_mtime) for e in os.scandir(root) if e.is_file(follow_symlinks=False)]
            except OSError:
                it = []
        else:
            it = _walk_files(root, task)
        for p, s, m in it:
            if days and now - m < days * 86400:
                continue
            if c.get("match") and not c["match"](p):
                continue
            out.append((p, s, m))
    return out


def analyze(task, env, opts):
    """每個類別有多少可以清：回傳 [{id, name, size, count, top:[最大的幾個檔案]}]。"""
    out = []
    cats = list(categories(env))
    for i, c in enumerate(cats):
        task.step(i / len(cats), "分析：" + c["name"])
        if c["kind"] == "recycle" and not env["practice"]:
            n, s = winutil.recycle_info()
            out.append(dict(_cat_out(c), size=s, count=n, top=[], roots=[]))
            continue
        items = _items(env, c, opts, task)
        top = heapq.nlargest(12, items, key=lambda x: x[1])
        out.append(dict(_cat_out(c), size=sum(x[1] for x in items), count=len(items),
                        roots=c["roots"](env), top=[dict(path=p, size=s, mtime=_t(m)) for p, s, m in top]))
    out.append(dict(id="_sys", name="系統大檔", sysfiles=system_big_files(env)))
    return dict(categories=out, admin=winutil.is_admin(), practice=env["practice"])


def _cat_out(c):
    return dict(id=c["id"], name=c["name"], icon=c["icon"], kind=c["kind"], admin=c["admin"], desc=c["desc"])


def _t(m):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(m))


def _rm_empty_dirs(root):
    for d, subs, files in os.walk(root, topdown=False):
        if d == root:
            continue
        try:
            if not os.listdir(d):
                os.rmdir(d)
        except OSError:
            pass


def clean(task, base, env, ids, opts):
    """清理勾選的類別。回傳每類的結果，並寫入清理紀錄。"""
    results = []
    for i, cid in enumerate(ids):
        c = next((x for x in categories(env) if x["id"] == cid), None)
        if not c:
            continue
        task.step(i / max(1, len(ids)), "清理：" + c["name"])
        if c["admin"] and not env["practice"]:
            base.need("CLEAN", 2)
        freed = files = failed = 0
        how = "delete"
        if c["kind"] == "recycle":
            if env["practice"]:
                for root in c["roots"](env):
                    s, n = _dir_size(root)
                    shutil.rmtree(root, ignore_errors=True)
                    os.makedirs(root, exist_ok=True)
                    freed, files = freed + s, files + n
            else:
                files, freed = winutil.recycle_info()
                if not winutil.recycle_empty():
                    failed = files
                    freed = files = 0
        else:
            items = _items(env, c, opts, task)
            if c["kind"] == "user":
                how = "recycle"
                paths = [p for p, _, _ in items]
                sizes = {p: s for p, s, _ in items}
                ok, bad = (winutil.sandbox_recycle(paths, env["recycle"]) if env["practice"] else winutil.to_recycle(paths))
                freed, files, failed = sum(sizes[p] for p in ok), len(ok), len(bad)
            else:
                for k, (p, s, _) in enumerate(items):
                    if k % 300 == 0:
                        task.step(None, "清理：%s（%d／%d）" % (c["name"], k, len(items)))
                    try:
                        try:
                            os.remove(p)
                        except PermissionError:
                            os.chmod(p, _st.S_IWRITE)
                            os.remove(p)
                        freed += s
                        files += 1
                    except OSError:
                        failed += 1
                for root in c["roots"](env):
                    _rm_empty_dirs(root)
        base.clean_log(env["practice"], c["name"], files, freed, how, failed)
        results.append(dict(id=cid, name=c["name"], freed=freed, files=files, failed=failed, how=how))
    base.log("clean", "練習" if env["practice"] else "這台電腦",
             "；".join("%s %d 個 %d bytes" % (r["name"], r["files"], r["freed"]) for r in results))
    return dict(results=results, freed=sum(r["freed"] for r in results), files=sum(r["files"] for r in results),
                failed=sum(r["failed"] for r in results), admin=winutil.is_admin())


# ====================================================================== 資料夾佔用分析
def folder_sizes(task, path):
    """列出資料夾裡每個子資料夾（和這層的檔案）佔多少空間。"""
    if not os.path.isdir(path):
        raise BizError("找不到資料夾：%s" % path)
    try:
        entries = list(os.scandir(path))
    except OSError as e:
        raise BizError("沒有權限開啟這個資料夾：%s" % e)
    dirs = [e for e in entries if e.is_dir(follow_symlinks=False) and not e.is_symlink()]
    files_here = tot_here = 0
    for e in entries:
        try:
            if e.is_file(follow_symlinks=False):
                files_here += 1
                tot_here += e.stat(follow_symlinks=False).st_size
        except OSError:
            pass
    out = []
    for i, e in enumerate(dirs):
        task.step(i / max(1, len(dirs)), "計算：" + e.name)
        try:
            if getattr(e.stat(follow_symlinks=False), "st_file_attributes", 0) & REPARSE:
                continue
        except OSError:
            continue
        s, n = _dir_size(e.path, task)
        out.append(dict(name=e.name, path=e.path, size=s, files=n, dir=True, note=_folder_note(e.path)))
    if files_here:
        out.append(dict(name="（這一層的檔案）", path=path, size=tot_here, files=files_here, dir=False, note=""))
    out.sort(key=lambda x: -x["size"])
    return dict(path=path, total=sum(x["size"] for x in out), items=out)


def _folder_note(p):
    n = os.path.basename(p).lower()
    notes = {"windows": "系統資料夾，不要手動刪除", "program files": "已安裝的程式：請用「移除程式」解除安裝",
             "program files (x86)": "已安裝的 32 位元程式：請用「移除程式」解除安裝", "programdata": "程式共用資料（大部分不要手動刪）",
             "appdata": "程式設定與快取：可以用「暫存與快取」清理", "temp": "暫存檔：可以用「暫存與快取」清理",
             "downloads": "下載的檔案：看看有沒有用不到的安裝檔", "onedrive": "OneDrive 雲端同步資料夾",
             "$recycle.bin": "資源回收筒", "system volume information": "系統還原點（用「磁碟清理」管理）",
             "node_modules": "程式開發套件，可重新安裝", ".gradle": "開發工具快取", "videos": "影片通常最佔空間",
             "library": "App 的設定、快取與資料（Caches、Logs 可以用「暫存與快取」清理）", "caches": "快取：可以用「暫存與快取」清理",
             "movies": "影片通常最佔空間", "applications": "已安裝的 App：請用「移除程式」移除", ".trash": "垃圾桶",
             "deriveddata": "Xcode 編譯暫存，可以清理", "mobilesync": "iPhone／iPad 備份（在 Finder 管理）",
             "developer": "開發工具資料（Xcode、模擬器）", "containers": "App Store App 的資料"}
    return notes.get(n, "")


# ====================================================================== 大檔案
def _forbidden(env, path):
    """系統資料夾：Windows、Program Files 底下的檔案不讓使用者在這裡刪。"""
    p = os.path.normcase(os.path.abspath(path))
    bad = [env["windir"]] + list(env["program_files"])
    return any(p.startswith(os.path.normcase(os.path.abspath(b)) + os.sep) for b in bad if b)


def big_files(task, env, roots, min_mb=500, limit=200):
    min_b = int(min_mb) * 1024 * 1024
    heap = []
    for k, root in enumerate(roots):
        for i, (p, s, m) in enumerate(_walk_files(root, task, skip=("$Recycle.Bin", "System Volume Information"))):
            if i % 2000 == 0:
                task.step(k / max(1, len(roots)), "搜尋大檔案：" + os.path.dirname(p)[-80:])
            if s >= min_b:
                if len(heap) < limit:
                    heapq.heappush(heap, (s, p, m))
                elif s > heap[0][0]:
                    heapq.heapreplace(heap, (s, p, m))
    out = []
    for s, p, m in sorted(heap, reverse=True):
        sysf = _forbidden(env, p) or os.path.basename(p).lower() in SYSTEM_BIG
        out.append(dict(path=p, size=s, mtime=_t(m), ext=os.path.splitext(p)[1].lower(), system=sysf,
                        note=SYSTEM_BIG.get(os.path.basename(p).lower(), "系統或程式的檔案，不能在這裡刪" if sysf else "")))
    return dict(items=out, min_mb=min_mb, roots=roots)


# ====================================================================== 重複檔案
def _hash(p, partial=False):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        if partial:
            h.update(f.read(65536))
            try:
                f.seek(-65536, 2)
            except OSError:
                pass
            h.update(f.read(65536))
        else:
            for b in iter(lambda: f.read(1024 * 1024), b""):
                h.update(b)
    return h.hexdigest()


def duplicates(task, env, roots, min_kb=100):
    by_size = {}
    min_b = int(min_kb) * 1024
    for k, root in enumerate(roots):
        for i, (p, s, m) in enumerate(_walk_files(root, task, skip=("$Recycle.Bin",))):
            if i % 2000 == 0:
                task.step(0.4 * k / max(1, len(roots)), "收集檔案：" + os.path.dirname(p)[-80:])
            if s >= min_b:
                by_size.setdefault(s, []).append((p, m))
    cands = [v for v in by_size.values() if len(v) > 1]
    groups = []
    for i, files in enumerate(cands):
        task.step(0.4 + 0.6 * i / max(1, len(cands)), "比對內容（%d／%d）" % (i + 1, len(cands)))
        part = {}
        for p, m in files:
            try:
                part.setdefault(_hash(p, True), []).append((p, m))
            except OSError:
                pass
        for v in part.values():
            if len(v) < 2:
                continue
            full = {}
            for p, m in v:
                try:
                    full.setdefault(_hash(p), []).append((p, m))
                except OSError:
                    pass
            for hsh, same in full.items():
                if len(same) > 1:
                    same.sort(key=lambda x: x[1])
                    size = os.path.getsize(same[0][0])
                    groups.append(dict(hash=hsh[:12], size=size, waste=size * (len(same) - 1),
                                       files=[dict(path=p, mtime=_t(m), system=_forbidden(env, p)) for p, m in same]))
    groups.sort(key=lambda g: -g["waste"])
    return dict(groups=groups[:500], waste=sum(g["waste"] for g in groups), roots=roots)


# ====================================================================== 刪除勾選的使用者檔案
def recycle_files(base, env, paths, category):
    """大檔案、重複檔、舊下載：使用者勾選的檔案移到資源回收筒。"""
    if not paths:
        raise BizError("請先勾選要刪除的檔案")
    root = env.get("root")
    clean_paths, sizes = [], {}
    for p in paths:
        if not os.path.isfile(p):
            continue
        if _forbidden(env, p) or os.path.basename(p).lower() in SYSTEM_BIG:
            raise BizError("這是系統或程式的檔案，不能在這裡刪除：%s" % p)
        if env["practice"] and not os.path.normcase(os.path.abspath(p)).startswith(os.path.normcase(os.path.abspath(root))):
            raise BizError("練習模式只能刪虛擬電腦裡的檔案")
        clean_paths.append(p)
        sizes[p] = os.path.getsize(p)
    ok, bad = winutil.sandbox_recycle(clean_paths, env["recycle"]) if env["practice"] else winutil.to_recycle(clean_paths)
    freed = sum(sizes[p] for p in ok)
    base.clean_log(env["practice"], category, len(ok), freed, "recycle", len(bad), "\n".join(ok)[:3800])
    base.log("recycle_files", category, "%d 個 %d bytes" % (len(ok), freed))
    return dict(ok=ok, failed=bad, freed=freed)
