"""本機網頁伺服器：程式畫面（和線上版同一份網頁）＋ JSON API。

只聽 127.0.0.1；每次開程式產生一組金鑰（KEY），API 要帶（網址 ?k= 或標頭 X-Key），
避免電腦上其他網頁偷連。登入後另有工作階段代號（X-Session）。
"""
import datetime
import json
import mimetypes
import os
import secrets
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import APP_NAME, APP_VERSION, CREDIT, maintenance, tasks, winutil
from . import env as ENV
from . import scanner as S
from .core import Base, BizError
from .guard import GUARD
from .honeypot import POT
from .seed import FUNCS, ROLES
from .settings import data_dir, program_dir, resource_dir

KEY = os.environ.get("HP_KEY") or secrets.token_urlsafe(18)
STATE = {"db": None, "st": None, "ready": False, "error": "", "native": None, "shell": []}
SESSIONS = {}
SITE = os.path.join(resource_dir(), "site")
if not os.path.isdir(SITE):
    SITE = program_dir()
SITE_ALLOW = ("index.html", "manifest.webmanifest", "favicon.ico", "version.json", "sw.js", "css/", "js/", "vendor/", "icons/",
              "assets/", "ios/")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("image/svg+xml", ".svg")

# 各大資安廠商免費公開的即時網路威脅地圖（規格書列的網站）
THREAT_MAPS = [
    dict(id="kaspersky", name="Kaspersky Cyberthreat Real-Time Map", group="綜合視覺效果最佳",
         url="https://cybermap.kaspersky.com/", url2="https://cybermap.kaspersky.com/cn",
         desc="可以自由旋轉、縮放的 3D 地球儀，互動感最好；分類顯示網頁攻擊、電子郵件威脅、勒索軟體與按需掃描結果。"),
    dict(id="checkpoint", name="Check Point Live Cyber Threat Map", group="綜合視覺效果最佳",
         url="https://threatmap.checkpoint.com/",
         desc="介面直觀，看得到當日累計攻擊總數，標示惡意軟體、網路釣魚與漏洞利用的來源與目標；點國家可看統計與趨勢。"),
    dict(id="fortinet", name="FortiGuard Labs Outbreak Threat Map", group="駭客攻擊、DDoS 與勒索威脅",
         url="https://fortiguard.fortinet.com/threat-map",
         desc="即時呈現 FortiGuard 感測器偵測到的全球威脅活動，左下角循環顯示各類攻擊的即時統計。"),
    dict(id="radware", name="Radware Live Threat Map", group="駭客攻擊、DDoS 與勒索威脅",
         url="https://livethreatmap.radware.com/",
         desc="以全球威脅誘捕網路（蜜罐）與雲端防禦系統為基礎，接近即時展示正在發生的攻擊類型與來源。"),
    dict(id="netscout", name="NETSCOUT Cyber Threat Horizon（DDoS 攻擊地圖）", group="駭客攻擊、DDoS 與勒索威脅",
         url="https://www.netscout.com/ddos-attack-map", desc="專注呈現全球即時的分散式阻斷服務攻擊（DDoS）與流量規模。"),
    dict(id="imperva", name="Imperva Live Threat Map", group="駭客攻擊、DDoS 與勒索威脅",
         url="https://www.imperva.com/cyber-threat-attack-map/", desc="即時顯示 DDoS 攻擊、駭客入侵嘗試與惡意機器人（Bot）的攔截紀錄。"),
]


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def _sess(h, q):
    sid = h.headers.get("X-Session") or q.get("s", "")
    a = SESSIONS.get(sid)
    if not a or not a.user:
        raise ApiError("請先登入", 401)
    return a


def _need_ready():
    if not STATE["ready"]:
        raise ApiError(STATE["error"] or "資料庫啟動中，請稍候…", 503)


def _user_info(a):
    return dict(uid=a.uid, name=a.user["name"], role=a.user["role"], dept=a.user["dept"], is_admin=bool(a.user["is_admin"]),
                perms={f[0]: a.level(f[0]) for f in FUNCS})


def _new_session(a):
    sid = secrets.token_urlsafe(18)
    SESSIONS[sid] = a
    st = STATE["st"]
    if st:
        st.last_user = a.uid
        st.save()
    return sid


def _env(body):
    return ENV.get(bool((body or {}).get("practice")))


def _task(a, kind, title, fn, *args, **kw):
    return dict(task=tasks.start(kind, title, a.uid, fn, *args, **kw))


# ==================================================================== 登入與帳號
def api_state(h, q, body):
    a = SESSIONS.get(h.headers.get("X-Session") or "")
    out = dict(ready=STATE["ready"], error=STATE["error"], app=APP_NAME, version=APP_VERSION, credit=CREDIT,
               os=winutil.platform_name(), native=bool(STATE["native"]), admin=winutil.is_admin(),
               funcs=[dict(id=f[0], name=f[1], desc=f[2]) for f in FUNCS], roles=ROLES,
               last_user=STATE["st"].last_user if STATE["st"] else "", sandbox=ENV.sandbox_ready(),
               sandbox_root=ENV.sandbox_root())
    if STATE["ready"]:
        b = Base(STATE["db"])
        out["has_users"] = b.has_users()
        out["company"] = dict(name=b.company().get("name", ""))
        out["remember_user"] = _remember_read()[0]
    if a and a.user:
        out["user"] = _user_info(a)
    return out


def _remember_file():
    return os.path.join(data_dir(), "remember.json")


def _remember_read():
    try:
        with open(_remember_file(), encoding="utf-8") as f:
            o = json.load(f)
        return o.get("uid", ""), o.get("token", "")
    except Exception:
        return "", ""


def api_setup(h, q, body):
    _need_ready()
    Base(STATE["db"]).create_first_admin(body.get("uid"), body.get("name"), body.get("pw"))
    return api_login(h, q, body)


def api_login(h, q, body):
    _need_ready()
    a = Base(STATE["db"])
    a.login(body.get("uid"), body.get("pw"))
    if body.get("remember"):
        with open(_remember_file(), "w", encoding="utf-8") as f:
            json.dump(dict(uid=a.uid, token=a.remember_token()), f)
    return dict(session=_new_session(a), user=_user_info(a))


def api_login_auto(h, q, body):
    _need_ready()
    uid, tok = _remember_read()
    if not uid:
        raise BizError("沒有記住的帳號")
    a = Base(STATE["db"])
    try:
        a.login_token(uid, tok)
    except BizError:
        try:
            os.remove(_remember_file())
        except OSError:
            pass
        raise
    return dict(session=_new_session(a), user=_user_info(a))


def api_logout(h, q, body):
    a = SESSIONS.pop(h.headers.get("X-Session") or "", None)
    if a:
        if body.get("forget"):
            a.forget_token()
            try:
                os.remove(_remember_file())
            except OSError:
                pass
        a.logout()
    return {}


def api_password(h, q, body):
    _sess(h, q).change_password(body.get("old"), body.get("new"))
    return {}


def api_users(h, q, body):
    a = _sess(h, q)
    a.need("SYS", 1)
    rows = a.users()
    for r in rows:
        r["last_login"] = r["last_login"].strftime("%Y-%m-%d %H:%M") if r["last_login"] else ""
    return rows


def api_user_save(h, q, body):
    _sess(h, q).save_user(body.get("uid"), body.get("name"), body.get("role", ""), body.get("is_admin"),
                          body.get("active", 1), body.get("perms") or {}, pw=body.get("pw") or None,
                          is_new=body.get("is_new"), dept=body.get("dept", ""))
    return {}


def api_user_delete(h, q, body):
    _sess(h, q).delete_user(body.get("uid"))
    return {}


def api_audit(h, q, body):
    a = _sess(h, q)
    a.need("SYS", 1)
    rows = a.audit(400)
    for r in rows:
        r["at"] = r["at"].strftime("%Y-%m-%d %H:%M:%S")
    return rows


def api_company(h, q, body):
    a = _sess(h, q)
    if body:
        a.save_company(body.get("name"), body.get("out_dir"), body.get("options"))
        _apply_options(a.options())
    c = a.company()
    return dict(name=c.get("name", ""), out_dir=c.get("out_dir", ""), default_out=a.out_dir(), options=a.options())


def api_pref(h, q, body):
    return _sess(h, q).pref(body or None)


def api_stats(h, q, body):
    a = _sess(h, q)
    return dict(a.stats(), guard=GUARD.running, guard_msg=GUARD.status_msg, honey=POT.status(), tasks=tasks.running(a.uid),
                sandbox=ENV.sandbox_ready(), admin=winutil.is_admin())


# ==================================================================== 背景工作
def api_task(h, q, body):
    _sess(h, q)
    t = tasks.get(q.get("id") or body.get("id"))
    if not t:
        raise BizError("找不到這個工作（可能已經結束很久了）")
    return t


def api_task_cancel(h, q, body):
    _sess(h, q)
    return dict(ok=tasks.cancel(body.get("id")))


# ==================================================================== 釋放空間
def api_drives(h, q, body):
    from . import cleaner
    a = _sess(h, q)
    a.need("CLEAN", 1)
    e = _env(dict(q, **body))
    return dict(drives=cleaner.drives(e), sysfiles=cleaner.system_big_files(e), practice=e["practice"], label=e["label"],
                home=e["home"], folders=dict(downloads=e["downloads"], desktop=e["desktop"], documents=e["documents"],
                                             pictures=e["pictures"], videos=e["videos"], home=e["home"]))


def api_clean_analyze(h, q, body):
    from . import cleaner
    a = _sess(h, q)
    a.need("CLEAN", 1)
    e = _env(body)
    return _task(a, "analyze", "分析可以清理的空間", cleaner.analyze, e, a.options())


def api_clean_run(h, q, body):
    from . import cleaner
    a = _sess(h, q)
    a.need("CLEAN", 1)
    e = _env(body)
    ids = body.get("ids") or []
    if not ids:
        raise BizError("請勾選要清理的項目")
    return _task(a, "clean", "清理暫存與快取", cleaner.clean, a, e, ids, a.options())


def api_folder_sizes(h, q, body):
    from . import cleaner
    a = _sess(h, q)
    a.need("CLEAN", 1)
    e = _env(body)
    path = body.get("path") or e["home"]
    _inside(e, path)
    return _task(a, "folders", "計算資料夾大小", cleaner.folder_sizes, path)


def api_big_files(h, q, body):
    from . import cleaner
    a = _sess(h, q)
    a.need("CLEAN", 1)
    e = _env(body)
    roots = body.get("roots") or [e["home"]]
    for r in roots:
        _inside(e, r)
    return _task(a, "big", "搜尋大檔案", cleaner.big_files, e, roots, body.get("min_mb") or a.options().get("big_file_mb", 500))


def api_duplicates(h, q, body):
    from . import cleaner
    a = _sess(h, q)
    a.need("CLEAN", 1)
    e = _env(body)
    roots = body.get("roots") or [e["home"]]
    for r in roots:
        _inside(e, r)
    return _task(a, "dups", "尋找重複檔案", cleaner.duplicates, e, roots, body.get("min_kb") or 100)


def api_recycle_files(h, q, body):
    from . import cleaner
    a = _sess(h, q)
    a.need("CLEAN", 1)
    return cleaner.recycle_files(a, _env(body), body.get("paths") or [], body.get("category") or "手動刪除")


def api_clean_logs(h, q, body):
    a = _sess(h, q)
    a.need("CLEAN", 1)
    return a.clean_logs()


def _inside(e, path):
    if not os.path.isdir(path):
        raise BizError("找不到資料夾：%s" % path)
    if e["practice"] and not os.path.normcase(os.path.abspath(path)).startswith(os.path.normcase(os.path.abspath(e["root"]))):
        raise BizError("練習模式只能分析虛擬電腦裡的資料夾")


def api_win_tool(h, q, body):
    _sess(h, q)
    name = body.get("name") or ""
    if name.startswith("ms-settings:"):
        return dict(ok=winutil.open_settings(name))
    return dict(ok=winutil.start_tool(name))


# ==================================================================== 移除程式
def api_apps(h, q, body):
    from . import apps
    a = _sess(h, q)
    a.need("APPS", 1)
    e = _env(body)
    return _task(a, "apps", "讀取已安裝的程式", apps.list_apps, e, body.get("store", True), bool(body.get("measure")))


def api_app_uninstall(h, q, body):
    from . import apps
    a = _sess(h, q)
    a.need("APPS", 2)
    e = _env(body)
    return _task(a, "uninstall", "解除安裝", apps.uninstall, a, e, body.get("id") or "")


def api_app_leftovers(h, q, body):
    from . import apps
    a = _sess(h, q)
    a.need("APPS", 1)
    e = _env(body)
    return _task(a, "leftovers", "尋找殘留", apps.leftovers_for, e, body.get("name") or "", body.get("publisher") or "",
                 body.get("location") or "")


def api_app_remove_leftovers(h, q, body):
    from . import apps
    a = _sess(h, q)
    return apps.remove_leftovers(a, _env(body), body.get("items") or [], body.get("app") or "")


def api_app_logs(h, q, body):
    a = _sess(h, q)
    a.need("APPS", 1)
    return a.app_logs()


# ==================================================================== 掃毒中心
def api_scan_status(h, q, body):
    a = _sess(h, q)
    o = a.options()
    return dict(S.status(), policy=dict(engines=o["engines"], block_suspicious=o["block_suspicious"]), can_edit=a.can("SCAN", 2))


def api_scan_policy(h, q, body):
    a = _sess(h, q)
    return a.save_options("SCAN", ("engines", "block_suspicious"), body or {})


def _do_scan(task, a, paths, engines, phase):
    task.step(0.05, "掃描中…（%d 個位置）" % len(paths))
    res = S.scan(paths, engines, phase=phase)
    lid = a.scan_log(phase, "；".join(paths)[:500], res)
    res["log_id"] = lid
    res["infected_files"] = S.infected_files(res)
    sus = []
    for w in res.get("warnings", []):
        f = (w.get("file") or "").split("->")[0].strip()
        if f and os.path.isfile(f):
            sus.append(f)
    res["suspicious_files"] = sorted(set(sus))
    return res


def api_scan(h, q, body):
    a = _sess(h, q)
    a.need("SCAN", 1)
    paths = body.get("paths") or []
    if body.get("quick"):
        e = _env(body)
        paths = [p for p in (e["downloads"], e["desktop"], e["temp"]) + tuple(e["startup_dirs"]) if os.path.isdir(p)]
    if not paths:
        raise BizError("請選擇要掃描的檔案或資料夾")
    engines = tuple(body.get("engines") or a.options().get("engines") or ("builtin",))
    if body.get("practice"):
        engines = tuple(x for x in engines if x != "defender")      # 練習用的假病毒是內建規則抓得到的
    return _task(a, "scan", "病毒掃描", _do_scan, a, paths, engines, body.get("phase") or ("quick" if body.get("quick") else "manual"))


def api_defender_scan(h, q, body):
    """Defender 快速掃描整台電腦（MpCmdRun -ScanType 1，約 3～10 分鐘）。"""
    a = _sess(h, q)
    a.need("SCAN", 1)
    exe = S.find_defender()
    if not exe:
        raise BizError("這台電腦沒有 Microsoft Defender")

    def run(task):
        task.step(0.05, "Defender 快速掃描中（約 3～10 分鐘）…")
        p = subprocess.Popen([exe, "-Scan", "-ScanType", "1"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             creationflags=winutil.NO_WINDOW)
        t0 = time.time()
        while p.poll() is None:
            try:
                task.step(min(0.95, (time.time() - t0) / 400))
            except tasks.Cancelled:
                p.kill()
                raise
            time.sleep(1)
        out = (p.stdout.read() or b"").decode("utf-8", "replace")
        res = dict(status="clean" if p.returncode == 0 else "infected" if p.returncode == 2 else "error",
                   threats=[], warnings=[], message=out[-1500:], files=0)
        a.scan_log("defender_quick", "整台電腦（Defender 快速掃描）", res)
        return res
    return _task(a, "defender", "Defender 快速掃描", run)


def api_scan_logs(h, q, body):
    a = _sess(h, q)
    a.need("SCAN", 1)
    return a.scan_logs(int(q.get("limit") or body.get("limit") or 200), q.get("status") or body.get("status") or "")


def api_kicom_update(h, q, body):
    a = _sess(h, q)
    a.need("SCAN", 2)
    try:
        r = S.kicom_update()
    except Exception as e:
        raise BizError(str(e))
    a.log("kicom_update", "", json.dumps(r, ensure_ascii=False, default=str)[:300])
    return dict(r, db=S.kicom_db_info())


def api_quarantine(h, q, body):
    a = _sess(h, q)
    a.need("SCAN", 1)
    return S.quarantine_list()


def api_quarantine_add(h, q, body):
    a = _sess(h, q)
    a.need("SCAN", 1)
    done = []
    for p in body.get("paths") or []:
        if os.path.isfile(p):
            done.append(S.quarantine(p))
    if body.get("log_id"):
        a.scan_action(body["log_id"], "quarantined")
    a.log("quarantine", "", "%d 個" % len(done))
    return dict(done=len(done))


def api_quarantine_act(h, q, body):
    a = _sess(h, q)
    a.need("SCAN", 2)
    qd = S.quarantine_dir()
    out = []
    for i in body.get("ids") or []:
        p = os.path.join(qd, os.path.basename(i))
        if not os.path.isfile(p):
            continue
        if body.get("action") == "restore":
            out.append(S.restore(p))
        else:
            os.remove(p)
            out.append(i)
    a.log("quarantine_" + (body.get("action") or "delete"), "", "%d 個" % len(out))
    return dict(done=out)


# ==================================================================== 常駐偵測
GUARD_KEYS = ("guard_on", "guard_interval", "guard_downloads", "guard_startup", "guard_network", "guard_hosts", "guard_defender",
              "guard_honeypot")


def api_guard_status(h, q, body):
    a = _sess(h, q)
    a.need("GUARD", 1)
    o = a.options()
    return dict(running=GUARD.running, msg=GUARD.status_msg, options={k: o[k] for k in GUARD_KEYS + ("autorun",)},
                can_edit=a.can("GUARD", 2), open=a.db.value("SELECT COUNT(*) FROM hp_alert WHERE ack=0") or 0,
                admin=winutil.is_admin())


def api_guard_set(h, q, body):
    a = _sess(h, q)
    o = a.save_options("GUARD", GUARD_KEYS + ("autorun",), body or {})
    _apply_options(o)
    if "autorun" in (body or {}):
        maintenance.set_autorun(bool(o["autorun"]))
    return dict(running=GUARD.running)


def api_guard_check(h, q, body):
    a = _sess(h, q)
    a.need("GUARD", 1)
    e = _env(body)

    def run(task):
        task.step(0.1, "檢查開機項目、網路、hosts、Defender、新下載的檔案…")
        if GUARD.db is None:
            GUARD.db = STATE["db"]
        return dict(new=GUARD.check(e, force=True))
    return _task(a, "guard", "立即檢查", run)


def api_guard_rebaseline(h, q, body):
    a = _sess(h, q)
    a.need("GUARD", 2)
    pre = "p:" if body.get("practice") else ""
    a.db.exec("DELETE FROM hp_baseline WHERE k LIKE %s" + ("" if pre else " AND k NOT LIKE 'p:%%'"), (pre + "%",))
    GUARD.seen_files = {k: v for k, v in GUARD.seen_files.items() if k.startswith("p:") != bool(pre)}
    a.log("guard_baseline", "練習" if pre else "這台電腦")
    return {}


def api_alerts(h, q, body):
    a = _sess(h, q)
    a.need("GUARD", 1)
    p = dict(q, **(body or {}))
    return a.alerts(int(p.get("limit") or 300), str(p.get("open")) in ("1", "true", "True"), int(p.get("since") or 0))


def api_alert_ack(h, q, body):
    return dict(n=_sess(h, q).alert_ack(body.get("ids") or [], body.get("note") or ""))


def api_alert_act(h, q, body):
    """處理警示：停用開機項目、隔離檔案。"""
    from . import guard
    a = _sess(h, q)
    r = a.db.row("SELECT * FROM hp_alert WHERE id=%s", (int(body.get("id") or 0),))
    if not r:
        raise BizError("找不到這筆警示")
    e = ENV.get(bool(r["practice"]))
    if r["kind"] == "startup":
        res = guard.disable_startup(a, e, json.loads(r["ref"] or "{}"))
    elif r["kind"] == "download":
        res = guard.quarantine_file(a, e, r["ref"])
    else:
        raise BizError("這種警示沒有自動處理，請照說明手動處理")
    if res.get("ok"):
        a.db.exec("UPDATE hp_alert SET ack=1, ack_by=%s, note=%s WHERE id=%s", (a.uid, res["how"][:300], r["id"]))
    return res


def api_health(h, q, body):
    from . import guard
    a = _sess(h, q)
    a.need("GUARD", 1)
    e = _env(body)
    return _task(a, "health", "電腦健康檢查", lambda t: (t.step(0.2, "檢查中…"), guard.health(e))[1])


def api_logons(h, q, body):
    from . import guard
    a = _sess(h, q)
    a.need("GUARD", 1)
    return guard.failed_logons()


def api_hack(h, q, body):
    """練習模式：在虛擬電腦製造駭客事件，然後立刻檢查。"""
    from . import demo
    a = _sess(h, q)
    a.need("GUARD", 1)
    ev = body.get("id") or ""
    if GUARD.db is None:
        GUARD.db = STATE["db"]
    # 同一個事件可以重複練習：先把虛擬電腦恢復原狀，並從「正常狀態」紀錄拿掉這個事件的痕跡
    demo.undo(ev)
    mark = demo.HACK_MARK.get(ev)
    for r in a.db.rows("SELECT k, v FROM hp_baseline WHERE k LIKE 'p:%%'"):
        v = json.loads(r["v"] or "null")
        if r["k"] == "p:defender" and ev == "defender_off":
            a.baseline(r["k"], dict(v or {}, rt=True))
        elif mark and isinstance(v, list) and any(mark in str(x) for x in v):
            a.baseline(r["k"], [x for x in v if mark not in str(x)])
    if mark:
        for k, s in GUARD.seen_files.items():
            if k.startswith("p:"):
                GUARD.seen_files[k] = {x for x in s if mark not in x}
    e = demo.hack(ev)
    n = GUARD.check(e, force=True)
    a.log("hack_sim", body.get("id"), "%d 筆警示" % n)
    return dict(new=n)


def api_hack_list(h, q, body):
    from . import demo
    _sess(h, q)
    return demo.HACK_EVENTS


# ==================================================================== 蜜罐實驗室
def api_honey_status(h, q, body):
    from .honeypot import allowed_binds
    a = _sess(h, q)
    a.need("HONEY", 1)
    o = a.options()
    return dict(POT.status(), binds=allowed_binds(), options=dict(bind=o["honey_bind"], autostart=o["honey_autostart"],
                                                                  ports=o["honey_services"]), can_edit=a.can("HONEY", 2))


def api_honey_start(h, q, body):
    a = _sess(h, q)
    a.need("HONEY", 2)
    o = a.options()
    bind = body.get("bind") or o["honey_bind"]
    ports = dict(o["honey_services"], **(body.get("ports") or {}))
    try:
        st = POT.start(STATE["db"], bind, ports, body.get("services"))
    except ValueError as e:
        raise BizError(str(e))
    a.save_options("HONEY", ("honey_bind", "honey_services", "honey_autostart"),
                   dict(honey_bind=bind, honey_services=ports, honey_autostart=bool(body.get("autostart", o["honey_autostart"]))))
    a.log("honey_start", bind, json.dumps(ports))
    return st


def api_honey_stop(h, q, body):
    a = _sess(h, q)
    a.need("HONEY", 2)
    POT.stop()
    a.log("honey_stop")
    return POT.status()


def api_honey_events(h, q, body):
    a = _sess(h, q)
    a.need("HONEY", 1)
    p = dict(q, **(body or {}))
    return a.honey_events(int(p.get("limit") or 300), p.get("source") or "", int(p.get("hours") or 0), p.get("q") or "",
                          int(p.get("since") or 0))


def api_honey_stats(h, q, body):
    a = _sess(h, q)
    a.need("HONEY", 1)
    p = dict(q, **(body or {}))
    return a.honey_stats(p.get("source") or "", int(p.get("hours") or 0))


def api_honey_clear(h, q, body):
    a = _sess(h, q)
    return dict(n=a.honey_clear(body.get("source") or ""))


def api_simulate(h, q, body):
    from . import simulate
    a = _sess(h, q)
    a.need("HONEY", 1)
    a.log("simulate", body.get("id"))
    return _task(a, "simulate", "模擬攻擊", simulate.run, POT, body.get("id") or "", body.get("rounds") or 3)


def api_simulate_list(h, q, body):
    from . import simulate
    _sess(h, q)
    return simulate.SCENARIOS


def api_honey_import(h, q, body):
    from . import importer
    a = _sess(h, q)
    return importer.import_file(a, body.get("path") or "", body.get("source") or "cowrie")


def api_honey_geo(h, q, body):
    from . import importer
    return importer.geolocate_unknown(_sess(h, q))


def api_honey_export(h, q, body):
    a = _sess(h, q)
    a.need("HONEY", 1)
    rows = a.honey_events(20000, body.get("source") or "", int(body.get("hours") or 0))
    cols = ["at", "source", "service", "kind", "src_ip", "country", "username", "password", "command", "tactic", "client", "session"]
    import csv
    import io
    s = io.StringIO()
    w = csv.writer(s)
    w.writerow(["時間", "來源", "服務", "類型", "來源 IP", "國家", "帳號", "密碼", "指令／網址", "手法", "用戶端", "連線代號"])
    for r in rows:
        w.writerow([r.get(c, "") for c in cols])
    path = os.path.join(a.out_dir(), "蜜罐紀錄-%s.csv" % datetime.datetime.now().strftime("%Y%m%d-%H%M"))
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write(s.getvalue())
    if STATE["native"]:
        STATE["native"].reveal(path)
    return dict(path=path, rows=len(rows))


def api_threat_maps(h, q, body):
    return THREAT_MAPS


# ==================================================================== 右鍵選單
def api_shell_status(h, q, body):
    from . import shell
    _sess(h, q)
    return dict(installed=shell.installed(), supported=os.name == "nt" or sys.platform == "darwin")


def api_shell_install(h, q, body):
    from . import shell
    a = _sess(h, q)
    a.need("SYS", 1)
    try:
        shell.install() if body.get("on", True) else shell.uninstall()
    except Exception as e:
        raise BizError(str(e))
    a.log("shell_" + ("on" if body.get("on", True) else "off"))
    return dict(installed=shell.installed())


def api_shell_cmd(h, q, body):
    """另一個程式實例（右鍵選單叫的）把動作交給已開著的視窗。"""
    STATE["shell"].append(dict(action=body.get("action"), paths=body.get("paths") or [], t=time.time()))
    if STATE["native"]:
        try:
            STATE["native"].bring_front()
        except Exception:
            pass
    return {}


def api_shell_poll(h, q, body):
    now = time.time()
    pend = STATE["shell"]
    if not pend or now - max(x["t"] for x in pend) < 1.2:
        return []
    STATE["shell"] = []
    groups = {}
    for x in pend:
        g = groups.setdefault(x["action"], [])
        for p in x["paths"]:
            if p not in g:
                g.append(p)
    return [dict(action=k, paths=v) for k, v in groups.items()]


# ==================================================================== 電腦功能
def api_native(h, q, body):
    what = body.get("what")
    if what not in ("open_url", "fullscreen", "open_window"):
        _sess(h, q)
    nat = STATE["native"]
    if not nat:
        if what in ("open_url", "open_window"):
            import webbrowser
            webbrowser.open(body.get("url") or "")
            return True
        raise BizError("這個功能只有電腦版才有")
    if what == "pick_file":
        return nat.pick_files(body.get("kind") or "any", bool(body.get("multiple", True)))
    if what == "pick_folder":
        return nat.pick_folder(body.get("start") or "")
    if what == "reveal":
        return nat.reveal(body.get("path") or "")
    if what == "open_path":
        p = body.get("path") or ""
        if os.path.isdir(p) and os.name == "nt":
            os.startfile(p)
            return True
        if os.path.isdir(p) and sys.platform == "darwin":
            subprocess.Popen(["open", p])
            return True
        return nat.reveal(p)
    if what == "open_url":
        return nat.open_url(body.get("url") or "")
    if what == "open_window":
        return nat.open_window(body.get("url") or "", body.get("title") or "")
    if what == "fullscreen":
        return nat.set_fullscreen(bool(body.get("on")))
    raise BizError("沒有這個功能")


def api_save_file(h, q, body):
    a = _sess(h, q)
    name = os.path.basename(str(body.get("name") or "匯出.txt"))
    for ch in '<>:"/\\|?*':
        name = name.replace(ch, "_")
    path = os.path.join(a.out_dir(), name[:120])
    if body.get("b64"):
        import base64
        with open(path, "wb") as f:
            f.write(base64.b64decode(body["b64"]))
    else:
        with open(path, "w", encoding="utf-8-sig" if name.lower().endswith(".csv") else "utf-8", newline="") as f:
            f.write(body.get("text") or "")
    if body.get("reveal", True) and STATE["native"]:
        STATE["native"].reveal(path)
    return dict(path=path)


def api_copy_text(h, q, body):
    """把文字放到剪貼簿（WebView 裡 navigator.clipboard 有時不能用）。"""
    _sess(h, q)
    t = body.get("text") or ""
    if os.name == "nt":
        p = subprocess.Popen(["clip"], stdin=subprocess.PIPE, creationflags=winutil.NO_WINDOW)
        p.communicate(t.encode("utf-16-le"))
    elif sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=t.encode("utf-8"))
    return {}


def api_open_terminal(h, q, body):
    """開一個終端機視窗並帶入指令（自己扮演駭客：ssh root@127.0.0.1 -p 2222）。不會自動按 Enter。"""
    _sess(h, q)
    cmd = str(body.get("cmd") or "")
    if os.name == "nt":
        subprocess.Popen(["cmd.exe", "/k", "echo 輸入或貼上：%s" % cmd.replace("&", "^&")], creationflags=0x00000010)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-a", "Terminal"])
    return {}


# ==================================================================== 系統
def api_update_check(h, q, body):
    import urllib.error
    try:
        info = maintenance.check_update()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return dict(latest=True, info=None, current=APP_VERSION, note="目前還沒有發佈到網路上的新版本，您使用的就是最新版。")
        raise ApiError("無法連到更新伺服器：%s" % e)
    except Exception as e:
        raise ApiError("無法連到更新伺服器：%s" % e)
    return dict(latest=info is None, info=info, current=APP_VERSION)


def api_update_install(h, q, body):
    a = _sess(h, q)
    a.need("SYS")
    info = maintenance.check_update()
    if not info or not info.get("name"):
        raise ApiError("找不到可以自動安裝的新版本，請到發佈頁下載")
    path = maintenance.download(info["url"])
    tasks.stop_all()
    maintenance.launch_installer(path)
    threading.Timer(1.5, lambda: STATE.get("quit") and STATE["quit"]()).start()
    return dict(ok=True)


def api_backup(h, q, body):
    a = _sess(h, q)
    a.need("SYS")
    folder = body.get("folder") or a.out_dir()
    path = os.path.join(folder, "蜜罐觀測備份-%s.sql.gz" % datetime.datetime.now().strftime("%Y%m%d-%H%M"))
    maintenance.backup(STATE["st"], path)
    a.log("backup", "", path)
    if STATE["native"]:
        STATE["native"].reveal(path)
    return dict(paths=[path])


def api_restore(h, q, body):
    a = _sess(h, q)
    a.need("SYS")
    p = body.get("path") or ""
    if not os.path.isfile(p):
        raise BizError("找不到備份檔")
    maintenance.restore(STATE["st"], p)
    a.log("restore", STATE["st"].database, p)
    return dict(target="蜜罐觀測資料庫")


def api_shortcut(h, q, body):
    try:
        maintenance.create_desktop_shortcut()
    except RuntimeError as e:
        raise BizError(str(e))
    return {}


def api_demo_make(h, q, body):
    from . import demo
    a = _sess(h, q)
    a.need("SYS")
    return _task(a, "demo", "建立虛擬範例", lambda t: (t.step(0.1, "建立虛擬電腦、範例帳號與攻擊資料…"), demo.make(a))[1])


def api_demo_clear(h, q, body):
    from . import demo
    a = _sess(h, q)
    a.need("SYS")
    return demo.clear(a)


ROUTES = {n[4:]: f for n, f in globals().items() if n.startswith("api_") and callable(f)}
GET_OK = {"state", "users", "audit", "company", "pref", "stats", "task", "drives", "clean_logs", "app_logs", "scan_status",
          "scan_logs", "quarantine", "guard_status", "alerts", "logons", "hack_list", "honey_status", "honey_events",
          "honey_stats", "simulate_list", "threat_maps", "shell_status", "shell_poll", "update_check"}


# ==================================================================== HTTP
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "ZMSHoneypot"

    def log_message(self, *a):
        pass

    def _q(self):
        u = urllib.parse.urlsplit(self.path)
        return u.path, {k: v[-1] for k, v in urllib.parse.parse_qs(u.query).items()}

    def _send(self, code, data, ctype="application/json; charset=utf-8"):
        if not isinstance(data, (bytes, bytearray)):
            data = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    def _key_ok(self, q):
        return (self.headers.get("X-Key") or q.get("k")) == KEY

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path, q = self._q()
        if path.startswith("/api/"):
            return self._api(path[5:], q, None)
        return self._static(path)

    def do_POST(self):
        path, q = self._q()
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if not path.startswith("/api/"):
            return self._send(404, {"error": "not found"})
        return self._api(path[5:], q, raw, post=True)

    def _api(self, name, q, raw, post=False):
        if not self._key_ok(q):
            return self._send(403, {"ok": False, "error": "金鑰不正確"})
        f = ROUTES.get(name)
        if not f or (not post and name not in GET_OK):
            return self._send(404, {"ok": False, "error": "沒有這個功能：" + name})
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
            res = f(self, q, body)
            return self._send(200, {"ok": True, "data": res})
        except ApiError as e:
            return self._send(e.code, {"ok": False, "error": str(e)})
        except (BizError, PermissionError) as e:
            return self._send(400, {"ok": False, "error": str(e)})
        except Exception as e:
            traceback.print_exc()
            return self._send(500, {"ok": False, "error": "程式錯誤：%s" % e})
        finally:
            if STATE["db"]:
                STATE["db"].close()

    def _static(self, path):
        rel = urllib.parse.unquote(path).lstrip("/") or "index.html"
        if rel.endswith("/"):
            rel += "index.html"
        if not (rel in SITE_ALLOW or any(rel.startswith(p) for p in SITE_ALLOW if p.endswith("/"))):
            return self._send(404, b"not found", "text/plain")
        fp = os.path.normpath(os.path.join(SITE, rel))
        if not fp.startswith(os.path.normpath(SITE)) or not os.path.isfile(fp):
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json", "image/svg+xml"):
            ctype += "; charset=utf-8"
        with open(fp, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        """畫面重新整理時瀏覽器中斷連線是正常的，不用印錯誤。"""
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


DESKTOP_PORT = 48031     # 固定連接埠：網址不變，視窗內的設定（教學看過等）才會保留


def serve(port=0):
    if port is None:
        try:
            srv = Server(("127.0.0.1", DESKTOP_PORT), Handler)
        except OSError:
            srv = Server(("127.0.0.1", 0), Handler)
    else:
        srv = Server(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _apply_options(o):
    """常駐偵測的開關、間隔：存檔後立刻生效。"""
    GUARD.opts = dict(o)
    if o.get("guard_on") and not GUARD.running and STATE["db"]:
        GUARD.start(STATE["db"], o)
    elif not o.get("guard_on") and GUARD.running:
        GUARD.stop()


def start_database(st=None):
    """啟動內建資料庫並建表、啟動常駐偵測與蜜罐（在背景執行緒呼叫）。"""
    from .database import DB
    from .dbserver import LocalDatabaseServer
    from .settings import Settings
    try:
        S._kicom_env()
        st = st or Settings.load()
        STATE["st"] = st
        if st.mode == "embedded":
            srv = LocalDatabaseServer(st)
            STATE["dbserver"] = srv
            srv.start()
            st.save()
        db = DB(st)
        db.prepare()
        db.close()
        STATE["db"], STATE["ready"] = db, True
        o = Base(db).options()
        GUARD.db = DB(st)
        POT.on_event = GUARD.on_honey
        if o.get("guard_on"):
            GUARD.start(DB(st), o)
        if o.get("honey_autostart"):
            try:
                POT.start(DB(st), o["honey_bind"], o["honey_services"])
            except Exception:
                traceback.print_exc()
    except Exception as e:
        traceback.print_exc()
        STATE["error"] = "資料庫啟動失敗：%s" % e


def stop_database():
    tasks.stop_all()
    GUARD.stop()
    POT.stop()
    srv = STATE.get("dbserver")
    if srv:
        srv.stop()
