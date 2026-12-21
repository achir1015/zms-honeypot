"""「這台電腦」與「練習模式（虛擬電腦）」的路徑。

釋放空間、移除程式、常駐偵測都透過這裡拿路徑：練習模式時一律指向資料夾裡的虛擬電腦
（data/sandbox，由「系統 → 虛擬範例」建立），所以怎麼練習都不會動到真的檔案、程式與登錄。
"""
import os
import sys

from .settings import data_dir


def sandbox_root():
    return os.path.join(data_dir(), "sandbox")


def sandbox_ready():
    return os.path.isfile(os.path.join(sandbox_root(), "sandbox.json"))


def _home():
    return os.path.expanduser("~")


def _known(name):
    """使用者資料夾（下載、桌面、文件）：OneDrive 備份會把桌面、文件搬到 OneDrive 底下。"""
    home = _home()
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            guids = {"Downloads": "{374DE290-123F-4565-9164-39C4925E467B}", "Desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
                     "Documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}", "Pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
                     "Videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}", "Music": "{4BD8D571-6D19-48D3-BE97-422220080E43}"}

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]
            g = GUID()
            ctypes.windll.ole32.CLSIDFromString(guids[name], ctypes.byref(g))
            p = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
                v = p.value
                ctypes.windll.ole32.CoTaskMemFree(p)
                if v and os.path.isdir(v):
                    return v
        except Exception:
            pass
    return os.path.join(home, name)


def real_mac():
    """macOS：沒有 AppData／Program Files，對應到 ~/Library 與 /Applications。"""
    home = _home()
    lib = os.path.join(home, "Library")
    import tempfile
    return dict(
        practice=False, label="這台電腦", home=home, mac=True, library=lib,
        temp=os.environ.get("TMPDIR") or tempfile.gettempdir(), win_temp="",
        localappdata=os.path.join(lib, "Caches"), appdata=os.path.join(lib, "Application Support"),
        programdata="/Library", windir="/System",
        downloads=os.path.join(home, "Downloads"), desktop=os.path.join(home, "Desktop"),
        documents=os.path.join(home, "Documents"), pictures=os.path.join(home, "Pictures"),
        videos=os.path.join(home, "Movies"), music=os.path.join(home, "Music"),
        program_files=["/Applications", os.path.join(home, "Applications")],
        start_menu=[],
        startup_dirs=[os.path.join(lib, "LaunchAgents"), "/Library/LaunchAgents", "/Library/LaunchDaemons"],
        hosts="/etc/hosts",
        recycle=None, trash=os.path.join(home, ".Trash"),
        drives=None,
    )


def real():
    if sys.platform == "darwin":
        return real_mac()
    e = os.environ
    lad = e.get("LOCALAPPDATA") or os.path.join(_home(), "AppData", "Local")
    rad = e.get("APPDATA") or os.path.join(_home(), "AppData", "Roaming")
    win = e.get("WINDIR") or r"C:\Windows"
    pd = e.get("ProgramData") or r"C:\ProgramData"
    return dict(
        practice=False, label="這台電腦", home=_home(),
        temp=os.environ.get("TEMP") or os.path.join(lad, "Temp"),
        win_temp=os.path.join(win, "Temp"),
        localappdata=lad, appdata=rad, programdata=pd, windir=win,
        downloads=_known("Downloads"), desktop=_known("Desktop"), documents=_known("Documents"),
        pictures=_known("Pictures"), videos=_known("Videos"), music=_known("Music"),
        program_files=[p for p in {e.get("ProgramFiles"), e.get("ProgramFiles(x86)"), e.get("ProgramW6432")} if p],
        start_menu=[os.path.join(rad, "Microsoft", "Windows", "Start Menu", "Programs"),
                    os.path.join(pd, "Microsoft", "Windows", "Start Menu", "Programs")],
        startup_dirs=[os.path.join(rad, "Microsoft", "Windows", "Start Menu", "Programs", "Startup"),
                      os.path.join(pd, "Microsoft", "Windows", "Start Menu", "Programs", "StartUp")],
        hosts=os.path.join(win, "System32", "drivers", "etc", "hosts") if os.name == "nt" else "/etc/hosts",
        recycle=None,                         # 真的資源回收筒（用 Windows 的 API）
        drives=None,
    )


def practice():
    """虛擬電腦：data/sandbox 底下模擬 C:\\ 的樣子。"""
    r = sandbox_root()
    c = os.path.join(r, "C")
    home = os.path.join(c, "Users", "示範使用者")
    lad = os.path.join(home, "AppData", "Local")
    rad = os.path.join(home, "AppData", "Roaming")
    win = os.path.join(c, "Windows")
    pd = os.path.join(c, "ProgramData")
    return dict(
        practice=True, label="練習模式（虛擬電腦）", home=home, root=r,
        temp=os.path.join(lad, "Temp"), win_temp=os.path.join(win, "Temp"),
        localappdata=lad, appdata=rad, programdata=pd, windir=win,
        downloads=os.path.join(home, "Downloads"), desktop=os.path.join(home, "Desktop"),
        documents=os.path.join(home, "Documents"), pictures=os.path.join(home, "Pictures"),
        videos=os.path.join(home, "Videos"), music=os.path.join(home, "Music"),
        program_files=[os.path.join(c, "Program Files"), os.path.join(c, "Program Files (x86)")],
        start_menu=[os.path.join(rad, "Microsoft", "Windows", "Start Menu", "Programs")],
        startup_dirs=[os.path.join(rad, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")],
        hosts=os.path.join(win, "System32", "drivers", "etc", "hosts"),
        recycle=os.path.join(c, "$Recycle.Bin"),
        registry=os.path.join(r, "registry.json"),      # 虛擬登錄（開機啟動、已安裝程式、殘留）
        apps=os.path.join(r, "apps.json"),
        drives=[dict(path=c + os.sep, label="虛擬 C:（練習）", total=256 * 1024 ** 3)],
    )


def get(practice_mode):
    if practice_mode:
        if not sandbox_ready():
            from .core import BizError
            raise BizError("還沒有建立虛擬電腦：請到「系統 → 虛擬範例」按「建立／重建虛擬範例」")
        return practice()
    return real()


def is_windows():
    return os.name == "nt"


def is_mac():
    return sys.platform == "darwin"
