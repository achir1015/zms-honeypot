"""Windows 小工具：資源回收筒、系統管理員檢查、執行 PowerShell、以系統管理員身分執行。"""
import json
import os
import shutil
import subprocess
import sys
import time

NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def is_admin():
    if os.name != "nt":
        return os.geteuid() == 0 if hasattr(os, "geteuid") else False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def powershell(script, timeout=60):
    """執行 PowerShell，回傳文字（UTF-8）。"""
    if os.name != "nt":
        return ""
    cmd = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ProgressPreference='SilentlyContinue'; " + script
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                       capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
    return (r.stdout or b"").decode("utf-8", "replace")


def powershell_json(script, timeout=60):
    out = powershell(script + " | ConvertTo-Json -Depth 4 -Compress", timeout).strip()
    if not out:
        return []
    try:
        v = json.loads(out)
    except ValueError:
        return []
    return v if isinstance(v, list) else [v]


def run_elevated(exe, params="", wait=True):
    """以系統管理員身分執行（會跳出 Windows 的 UAC 確認視窗，由使用者自己按「是」）。回傳結束代碼或 None（使用者取消）。"""
    import ctypes
    from ctypes import wintypes

    class SHELLEXECUTEINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                    ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                    ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                    ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]
    sei = SHELLEXECUTEINFO()
    sei.cbSize = ctypes.sizeof(sei)
    sei.fMask = 0x00000040          # SEE_MASK_NOCLOSEPROCESS
    sei.lpVerb = "runas"
    sei.lpFile = exe
    sei.lpParameters = params
    sei.nShow = 1
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)):
        return None
    if not wait or not sei.hProcess:
        return 0
    ctypes.windll.kernel32.WaitForSingleObject(sei.hProcess, 0xFFFFFFFF)
    code = wintypes.DWORD()
    ctypes.windll.kernel32.GetExitCodeProcess(sei.hProcess, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(sei.hProcess)
    return code.value


# ====================================================================== 資源回收筒
def recycle_info():
    """真的資源回收筒：(檔案數, 位元組)。macOS 是 ~/.Trash（沒有「完整磁碟取用權」時讀不到，回傳 0）。"""
    if sys.platform == "darwin":
        n = s = 0
        for d, _, files in os.walk(os.path.expanduser("~/.Trash")):
            for f in files:
                try:
                    s += os.lstat(os.path.join(d, f)).st_size
                    n += 1
                except OSError:
                    pass
        return n, s
    if os.name != "nt":
        return 0, 0
    import ctypes
    from ctypes import wintypes

    class SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong), ("i64NumItems", ctypes.c_longlong)]
    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(info)
    if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) != 0:
        return 0, 0
    return int(info.i64NumItems), int(info.i64Size)


def _osascript(script, timeout=120):
    r = subprocess.run(["osascript", "-e", script], capture_output=True, timeout=timeout)
    return r.returncode == 0


def recycle_empty():
    if sys.platform == "darwin":        # 交給 Finder 清空（第一次會問要不要允許控制 Finder）
        try:
            return _osascript('tell application "Finder" to empty trash', 600)
        except Exception:
            return False
    if os.name != "nt":
        return False
    import ctypes
    # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
    r = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x1 | 0x2 | 0x4)
    return r in (0, -2147418113)        # S_OK、E_UNEXPECTED（本來就空的）


def to_recycle(paths):
    """把檔案或資料夾移到資源回收筒（可以還原）。回傳 (成功清單, 失敗清單)。"""
    ok, bad = [], []
    if os.name != "nt":
        tr = os.path.expanduser("~/.Trash")
        for p in paths:
            if not os.path.lexists(p):
                bad.append(p)
                continue
            try:                                         # 先用 Finder（可以在垃圾桶按「放回原處」）
                esc = os.path.abspath(p).replace("\\", "\\\\").replace('"', '\\"')
                if sys.platform == "darwin" and _osascript('tell application "Finder" to delete (POSIX file "%s")' % esc, 300) \
                        and not os.path.lexists(p):
                    ok.append(p)
                    continue
            except Exception:
                pass
            try:
                dst = os.path.join(tr, os.path.basename(p.rstrip("/")))
                if os.path.lexists(dst):
                    dst += " %d" % int(time.time())
                shutil.move(p, dst)
                ok.append(p)
            except Exception:
                bad.append(p)
        return ok, bad
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p),
                    ("lpszProgressTitle", wintypes.LPCWSTR)]
    for p in paths:
        if not os.path.exists(p):
            bad.append(p)
            continue
        op = SHFILEOPSTRUCTW()
        op.wFunc = 3                                    # FO_DELETE
        op.pFrom = os.path.abspath(p) + "\0"
        # FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_WANTNUKEWARNING
        op.fFlags = 0x40 | 0x10 | 0x4 | 0x400 | 0x4000
        r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        (ok if r == 0 and not op.fAnyOperationsAborted and not os.path.exists(p) else bad).append(p)
    return ok, bad


def sandbox_recycle(paths, bin_dir):
    """練習模式的資源回收筒：搬到虛擬電腦的 $Recycle.Bin（可以從那裡還原）。"""
    os.makedirs(bin_dir, exist_ok=True)
    ok, bad = [], []
    for p in paths:
        try:
            dst = os.path.join(bin_dir, "%d_%s" % (int(time.time() * 1000) % 10 ** 9, os.path.basename(p.rstrip("\\/"))))
            shutil.move(p, dst)
            ok.append(p)
        except Exception:
            bad.append(p)
    return ok, bad


def open_settings(uri):
    """開 Windows 設定頁（例如 ms-settings:storagesense）。"""
    if sys.platform == "darwin":
        return start_tool(str(uri).replace("ms-settings:", ""))
    if os.name == "nt" and str(uri).startswith("ms-settings:"):
        os.startfile(uri)
        return True
    return False


def start_tool(name):
    """開 Windows 內建工具：磁碟清理、程式和功能、Windows 安全性、防火牆。macOS 開對應的系統設定或工具。"""
    if sys.platform == "darwin":
        mac = {"storage": ["open", "x-apple.systempreferences:com.apple.settings.Storage"],
               "storagesense": ["open", "x-apple.systempreferences:com.apple.settings.Storage"],
               "appwiz": ["open", "/Applications"], "appsfeatures": ["open", "/Applications"],
               "startupapps": ["open", "x-apple.systempreferences:com.apple.LoginItems-Settings.extension"],
               "security": ["open", "x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension"],
               "firewall": ["open", "x-apple.systempreferences:com.apple.Network-Settings.extension?Firewall"],
               "taskmgr": ["open", "-a", "Activity Monitor"], "resmon": ["open", "-a", "Activity Monitor"],
               "eventvwr": ["open", "-a", "Console"]}
        if name not in mac:
            return False
        subprocess.Popen(mac[name])
        return True
    tools = {"cleanmgr": ["cleanmgr.exe"], "appwiz": ["control.exe", "appwiz.cpl"], "security": None,
             "firewall": ["control.exe", "firewall.cpl"], "taskmgr": ["taskmgr.exe"], "resmon": ["resmon.exe"],
             "eventvwr": ["eventvwr.msc"]}
    if os.name != "nt" or name not in tools:
        return False
    if name == "security":
        os.startfile("windowsdefender:")
        return True
    if name == "eventvwr":
        os.startfile("eventvwr.msc")
        return True
    subprocess.Popen(tools[name], creationflags=NO_WINDOW if name != "cleanmgr" else 0)
    return True


def platform_name():
    return "mac" if sys.platform == "darwin" else "win" if os.name == "nt" else "linux"
