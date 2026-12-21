"""檔案總管右鍵選單（只寫目前使用者 HKCU，不需要系統管理員權限），選單上有「蜜罐觀測」的圖示。

* 檔案：「資料助秘：蜜罐觀測」→ 病毒掃描
* 資料夾、資料夾空白處：「資料助秘：蜜罐觀測」→ 病毒掃描、分析佔用空間、找大檔案、找重複檔案
* 磁碟：「資料助秘：蜜罐觀測」→ 釋放空間、分析佔用空間、找大檔案、病毒掃描
Windows 11 的新式右鍵選單要「顯示其他選項」（或 Shift＋右鍵）才看得到傳統選單項目；這是 Windows 對未封裝程式的限制。
選多個檔案時，檔案總管會每個檔案各叫一次程式；程式會把 1.2 秒內的呼叫合併成同一個工作。
"""
import os
import sys

from . import APP_ID

ROOT = r"Software\Classes"
MENU = "資料助秘：蜜罐觀測"
FILE_ITEMS = [("01scan", "病毒掃描", "scan")]
FOLDER_ITEMS = [("01scan", "病毒掃描", "scan"), ("02space", "分析佔用空間", "space"), ("03big", "找大檔案", "big"),
                ("04dups", "找重複檔案", "dups")]
DRIVE_ITEMS = [("01clean", "釋放空間（清理暫存與快取）", "clean"), ("02space", "分析佔用空間", "space"), ("03big", "找大檔案", "big"),
               ("04scan", "病毒掃描", "scan")]
KEYS = {"File": FILE_ITEMS, "Folder": FOLDER_ITEMS, "FolderBg": FOLDER_ITEMS, "Drive": DRIVE_ITEMS}
PLACES = {"File": r"*\shell", "Folder": r"Directory\shell", "FolderBg": r"Directory\Background\shell", "Drive": r"Drive\shell"}


def command_base():
    """安裝版：程式本身；開發時：pythonw main.py。"""
    if getattr(sys, "frozen", False):
        return '"%s"' % sys.executable, sys.executable
    exe = sys.executable
    w = os.path.join(os.path.dirname(exe), "pythonw.exe")
    main = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
    icon = os.path.join(os.path.dirname(main), "packaging", "icon.ico")
    return '"%s" "%s"' % (w if os.path.isfile(w) else exe, main), icon


def _set(winreg, path, values):
    k = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_WRITE)
    for name, val in values.items():
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
    winreg.CloseKey(k)


def _delete_tree(winreg, path):
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_ALL_ACCESS)
    except OSError:
        return
    while True:
        try:
            sub = winreg.EnumKey(k, 0)
        except OSError:
            break
        _delete_tree(winreg, path + "\\" + sub)
    winreg.CloseKey(k)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
    except OSError:
        pass


def install():
    if sys.platform == "darwin":
        return mac_install()
    if os.name != "nt":
        raise RuntimeError("右鍵選單只支援 Windows 與 macOS")
    import winreg
    cmd, icon = command_base()
    for kind, items in KEYS.items():
        sub_key = "%s.%s" % (APP_ID, kind)
        _delete_tree(winreg, ROOT + "\\" + sub_key)
        arg = "%V" if kind == "FolderBg" else "%1"
        for sub, label, action in items:
            base = r"%s\%s\shell\%s" % (ROOT, sub_key, sub)
            _set(winreg, base, {"MUIVerb": label, "Icon": icon})
            _set(winreg, base + r"\command", {"": '%s --shell %s "%s"' % (cmd, action, arg)})
        _set(winreg, r"%s\%s\%s" % (ROOT, PLACES[kind], APP_ID), {"MUIVerb": MENU, "Icon": icon, "ExtendedSubCommandsKey": sub_key})
    _notify()
    return True


def uninstall():
    if sys.platform == "darwin":
        return mac_uninstall()
    if os.name != "nt":
        return False
    import winreg
    for kind in KEYS:
        _delete_tree(winreg, r"%s\%s\%s" % (ROOT, PLACES[kind], APP_ID))
        _delete_tree(winreg, r"%s\%s.%s" % (ROOT, APP_ID, kind))
    _notify()
    return True


def installed():
    if sys.platform == "darwin":
        return mac_installed()
    if os.name != "nt":
        return False
    import winreg
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"%s\%s.Folder\shell\01scan\command" % (ROOT, APP_ID))
        val = winreg.QueryValue(k, "")
        winreg.CloseKey(k)
        return command_base()[0] in val
    except OSError:
        return False


def _notify():
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)     # SHCNE_ASSOCCHANGED
    except Exception:
        pass

# ================================================================== macOS：Finder「快速動作」
# 每一項是 ~/Library/Services/蜜罐觀測：XXX.workflow（Automator 的「執行 Shell 工序指令」），
# 在 Finder 對磁碟、資料夾或檔案按右鍵 →「快速動作」就看得到。
MAC_ITEMS = [
    ("病毒掃描", "scan", "public.item"),
    ("分析佔用空間", "space", "public.folder"),
    ("找大檔案", "big", "public.folder"),
    ("找重複檔案", "dups", "public.folder"),
    ("釋放空間", "clean", "public.folder"),]
MAC_PREFIX = "蜜罐觀測："


def _services_dir():
    return os.path.join(os.path.expanduser("~"), "Library", "Services")


def _mac_exe():
    if getattr(sys, "frozen", False):
        return sys.executable                       # …/資料助秘蜜罐觀測.app/Contents/MacOS/ZMSHoneypot
    return None


def _mac_script(action):
    exe = _mac_exe()
    if exe:
        run = '"%s" --shell %s "$f"' % (exe, action)
    else:
        main = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
        run = '"%s" "%s" --shell %s "$f"' % (sys.executable, main, action)
    # 磁碟根目錄（/Volumes/名稱）補上結尾斜線
    return ('for f in "$@"; do\n'
            '  [ "$(dirname "$f")" = "/Volumes" ] && f="$f/"\n'
            '  nohup %s >/dev/null 2>&1 &\n'
            '  sleep 0.3\n'
            'done\n' % run)


def _wflow(action):
    import uuid
    u = lambda: str(uuid.uuid4()).upper()       # noqa: E731
    finder = "/System/Library/CoreServices/Finder.app"
    act = {
        "AMAccepts": {"Container": "List", "Optional": True, "Types": ["com.apple.cocoa.string"]},
        "AMActionVersion": "2.0.3", "AMApplication": ["Automator"],
        "AMParameterProperties": {k: {} for k in ("COMMAND_STRING", "CheckedForUserDefaultShell", "inputMethod", "shell", "source")},
        "AMProvides": {"Container": "List", "Types": ["com.apple.cocoa.string"]},
        "ActionBundlePath": "/System/Library/Automator/Run Shell Script.action",
        "ActionName": "Run Shell Script",
        "ActionParameters": {"COMMAND_STRING": _mac_script(action), "CheckedForUserDefaultShell": True,
                             "inputMethod": 1, "shell": "/bin/bash", "source": ""},
        "BundleIdentifier": "com.apple.RunShellScript", "CFBundleVersion": "2.0.3",
        "CanShowSelectedItemsWhenRun": False, "CanShowWhenRun": True, "Category": ["AMCategoryUtilities"],
        "Class Name": "RunShellScriptAction", "InputUUID": u(), "Keywords": ["Shell", "Script"], "OutputUUID": u(),
        "UUID": u(), "UnlocalizedApplications": ["Automator"], "arguments": {}, "isViewVisible": 1,
        "location": "309.000000:253.000000",
        "nibPath": "/System/Library/Automator/Run Shell Script.action/Contents/Resources/Base.lproj/main.nib",
    }
    return {
        "AMApplicationBuild": "523", "AMApplicationVersion": "2.10", "AMDocumentVersion": "2",
        "actions": [{"action": act, "isViewVisible": 1}], "connectors": {},
        "workflowMetaData": {
            "applicationBundleID": "com.apple.finder", "applicationBundleIDsByPath": {finder: "com.apple.finder"},
            "applicationPath": finder, "applicationPaths": [finder],
            "inputTypeIdentifier": "com.apple.Automator.fileSystemObject",
            "outputTypeIdentifier": "com.apple.Automator.nothing", "presentationMode": 15, "processesInput": 0,
            "serviceApplicationBundleID": "com.apple.finder", "serviceApplicationPath": finder,
            "serviceInputTypeIdentifier": "com.apple.Automator.fileSystemObject",
            "serviceOutputTypeIdentifier": "com.apple.Automator.nothing", "serviceProcessesInput": 0,
            "systemImageName": "NSActionTemplate", "useAutomaticInputType": 0,
            "workflowTypeIdentifier": "com.apple.Automator.servicesMenu",
        },
    }


def mac_install():
    import plistlib
    import shutil
    import subprocess
    d = _services_dir()
    os.makedirs(d, exist_ok=True)
    for title, action, uti in MAC_ITEMS:
        name = MAC_PREFIX + title
        wf = os.path.join(d, name + ".workflow")
        shutil.rmtree(wf, ignore_errors=True)
        os.makedirs(os.path.join(wf, "Contents"))
        info = {"NSServices": [{"NSMenuItem": {"default": name}, "NSMessage": "runWorkflowAsService",
                                "NSRequiredContext": {"NSApplicationIdentifier": "com.apple.finder"},
                                "NSSendFileTypes": [uti]}]}
        with open(os.path.join(wf, "Contents", "Info.plist"), "wb") as f:
            plistlib.dump(info, f)
        with open(os.path.join(wf, "Contents", "document.wflow"), "wb") as f:
            plistlib.dump(_wflow(action), f)
    subprocess.run(["/System/Library/CoreServices/pbs", "-update"], capture_output=True, timeout=30)
    return True


def mac_uninstall():
    import shutil
    import subprocess
    d = _services_dir()
    for title, _, _ in MAC_ITEMS:
        shutil.rmtree(os.path.join(d, MAC_PREFIX + title + ".workflow"), ignore_errors=True)
    subprocess.run(["/System/Library/CoreServices/pbs", "-update"], capture_output=True, timeout=30)
    return True


def mac_installed():
    wf = os.path.join(_services_dir(), MAC_PREFIX + MAC_ITEMS[0][0] + ".workflow", "Contents", "document.wflow")
    if not os.path.isfile(wf):
        return False
    exe = _mac_exe()
    return not exe or exe in open(wf, encoding="utf-8", errors="ignore").read()
