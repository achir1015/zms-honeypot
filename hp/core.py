"""服務層：登入與權限、使用者、操作紀錄、公司設定、個人偏好、清理與移除程式紀錄、掃毒紀錄、警示、蜜罐事件。

所有規則都在服務層檢查（畫面只負責顯示），背景任務、工作流程排程器也共用同一套。
"""
import datetime
import json

from . import passwords
from .seed import FUNC_NAMES, FUNCS, LEVEL_NAMES, ROLES


class BizError(Exception):
    """可以直接顯示給使用者看的錯誤。"""


class Base:
    def __init__(self, db):
        self.db = db
        self.user = None
        self.perms = {}

    # ================================================================ 登入、權限、紀錄
    @property
    def uid(self):
        return self.user["uid"] if self.user else ""

    def has_users(self) -> bool:
        return bool(self.db.value("SELECT COUNT(*) FROM sys_user"))

    def login(self, uid, pw):
        u = self.db.row("SELECT * FROM sys_user WHERE uid=%s", ((uid or "").strip(),))
        if not u or not passwords.verify(pw, u["pw_hash"]):
            self.db.exec("INSERT INTO sys_audit_log (uid, action, detail) VALUES (%s, 'login_fail', '')", (uid or "",))
            raise BizError("帳號或密碼錯誤")
        if not u["active"]:
            raise BizError("此帳號已停用，請洽系統管理員")
        self.user = u
        self.perms = {r["func"]: r["lvl"] for r in self.db.rows("SELECT func, lvl FROM sys_user_perm WHERE uid=%s",
                                                                 (u["uid"],))}
        self.db.exec("UPDATE sys_user SET last_login=NOW() WHERE uid=%s", (u["uid"],))
        self.log("login", u["uid"])
        return u

    def logout(self):
        if self.user:
            self.log("logout", self.uid)
        self.user, self.perms = None, {}

    def level(self, func) -> int:
        if not self.user:
            return 0
        if self.user["is_admin"]:
            return 2
        return int(self.perms.get(func, 0))

    def can(self, func, lvl=1) -> bool:
        return self.level(func) >= lvl

    def need(self, func, lvl=2):
        if not self.can(func, lvl):
            raise BizError("您沒有「%s」的%s權限" % (FUNC_NAMES.get(func, func), LEVEL_NAMES.get(lvl, "")))

    def log(self, action, target="", detail=""):
        try:
            self.db.exec("INSERT INTO sys_audit_log (uid, action, target, detail) VALUES (%s, %s, %s, %s)",
                         (self.uid, action, str(target)[:80], str(detail)[:1000]))
        except Exception:
            pass

    # ================================================================ 使用者
    def users(self):
        rows = self.db.rows("SELECT uid, name, role, dept, is_admin, active, demo, last_login FROM sys_user ORDER BY demo, uid")
        perms = self.db.rows("SELECT uid, func, lvl FROM sys_user_perm")
        for u in rows:
            u["perms"] = {p["func"]: p["lvl"] for p in perms if p["uid"] == u["uid"]}
        return rows

    def user_options(self):
        return [(r["uid"], r["name"]) for r in
                self.db.rows("SELECT uid, name FROM sys_user WHERE active=1 ORDER BY uid")]

    def create_first_admin(self, uid, name, pw):
        if self.has_users():
            raise BizError("系統已有使用者")
        self._check_new_password(pw)
        self._insert_user(uid, name, pw, "系統管理員", True)

    def save_user(self, uid, name, role, is_admin, active, perms, pw=None, is_new=False, dept=""):
        self.need("SYS")
        uid = (uid or "").strip()
        if not uid or not (name or "").strip():
            raise BizError("帳號與姓名必填")
        if is_new:
            if self.db.value("SELECT 1 FROM sys_user WHERE uid=%s", (uid,)):
                raise BizError("帳號 %s 已存在" % uid)
            self._check_new_password(pw)
            self._insert_user(uid, name, pw, role, is_admin, perms, dept)
        else:
            if uid == self.uid and (not is_admin or not active) and self.user["is_admin"]:
                raise BizError("不能取消自己的管理員身分或停用自己")
            if (not is_admin or not active) and not self.db.value(
                    "SELECT COUNT(*) FROM sys_user WHERE is_admin=1 AND active=1 AND uid<>%s", (uid,)):
                raise BizError("至少要保留一位啟用中的系統管理員")
            self.db.exec("UPDATE sys_user SET name=%s, role=%s, dept=%s, is_admin=%s, active=%s WHERE uid=%s",
                         (name.strip(), role, dept or "", int(bool(is_admin)), int(bool(active)), uid))
            self._write_perms(uid, perms)
            if pw:
                self._check_new_password(pw)
                self.db.exec("UPDATE sys_user SET pw_hash=%s WHERE uid=%s", (passwords.make(pw), uid))
        self.log("user_save", uid, json.dumps({"role": role, "admin": bool(is_admin), "perms": perms},
                                               ensure_ascii=False))

    def _insert_user(self, uid, name, pw, role, is_admin, perms=None, dept=""):
        uid = (uid or "").strip()
        if not uid:
            raise BizError("請輸入帳號")
        self.db.exec("INSERT INTO sys_user (uid, name, pw_hash, role, dept, is_admin) VALUES (%s, %s, %s, %s, %s, %s)",
                     (uid, (name or uid).strip(), passwords.make(pw), role, dept or "", int(bool(is_admin))))
        self._write_perms(uid, perms if perms is not None else ROLES.get(role, {}))

    def _write_perms(self, uid, perms):
        self.db.exec("DELETE FROM sys_user_perm WHERE uid=%s", (uid,))
        self.db.exec_many("INSERT INTO sys_user_perm (uid, func, lvl) VALUES (%s, %s, %s)",
                          [(uid, f, int((perms or {}).get(f, 0))) for f, _, _ in FUNCS])

    @staticmethod
    def _check_new_password(pw):
        if len(pw or "") < 6:
            raise BizError("密碼至少 6 個字")

    def change_password(self, old, new):
        if not passwords.verify(old, self.db.value("SELECT pw_hash FROM sys_user WHERE uid=%s", (self.uid,))):
            raise BizError("舊密碼不正確")
        self._check_new_password(new)
        self.db.exec("UPDATE sys_user SET pw_hash=%s WHERE uid=%s", (passwords.make(new), self.uid))
        self.log("password", self.uid)

    def delete_user(self, uid):
        self.need("SYS")
        if uid == self.uid:
            raise BizError("不能刪除自己")
        if self.db.value("SELECT 1 FROM sys_audit_log WHERE uid=%s AND action NOT IN ('login','logout','login_fail') "
                         "LIMIT 1", (uid,)):
            raise BizError("此帳號已有操作紀錄，請改為「停用」以保留稽核軌跡")
        self.db.exec("DELETE FROM sys_user_perm WHERE uid=%s", (uid,))
        self.db.exec("DELETE FROM sys_user WHERE uid=%s", (uid,))
        self.log("user_delete", uid)

    def audit(self, limit=500, uid="", target=""):
        where, args = [], []
        if uid:
            where.append("uid=%s")
            args.append(uid)
        if target:
            where.append("target LIKE %s")
            args.append("%" + target + "%")
        sql = "SELECT * FROM sys_audit_log%s ORDER BY id DESC LIMIT %%s" % (
            (" WHERE " + " AND ".join(where)) if where else "")
        return self.db.rows(sql, tuple(args) + (limit,))



    # ================================================================ 公司設定、個人偏好
    def company(self):
        return self.db.row("SELECT * FROM sys_company WHERE id=1") or {}

    def options(self):
        from .seed import DEFAULT_OPTIONS
        c = self.company()
        try:
            o = json.loads(c.get("options") or "{}")
        except ValueError:
            o = {}
        return dict(DEFAULT_OPTIONS, **o)

    def save_company(self, name=None, out_dir=None, options=None):
        self.need("SYS")
        vals = {}
        if name is not None:
            vals["name"] = (name or "").strip()[:120]
        if out_dir is not None:
            vals["out_dir"] = (out_dir or "").strip()[:400]
        if options is not None:
            o = self.options()
            o.update({k: v for k, v in options.items() if k in o})
            vals["options"] = json.dumps(o, ensure_ascii=False)
        if vals:
            self.db.exec("UPDATE sys_company SET %s WHERE id=1" % ", ".join("%s=%%s" % k for k in vals),
                         tuple(vals.values()))
        self.log("company", "", json.dumps({k: v for k, v in vals.items()}, ensure_ascii=False)[:900])

    def save_options(self, func, keys, options):
        """各功能的設定：該功能「維護」等級即可修改（不必是系統管理員）。"""
        self.need(func, 2)
        o = self.options()
        o.update({k: options[k] for k in keys if k in options})
        self.db.exec("UPDATE sys_company SET options=%s WHERE id=1", (json.dumps(o, ensure_ascii=False),))
        self.log("options_" + func.lower(), "", json.dumps({k: o.get(k) for k in keys}, ensure_ascii=False)[:900])
        return o

    def out_dir(self):
        """匯出檔案（密碼庫匯出、報表）的資料夾：文件\\資料助秘蜜罐觀測。"""
        import os
        d = (self.company().get("out_dir") or "").strip()
        if not d:
            docs = os.path.join(os.path.expanduser("~"), "Documents")
            od = os.path.join(os.path.expanduser("~"), "OneDrive", "Documents")
            if os.path.isdir(od) and not os.path.isdir(docs):
                docs = od
            d = os.path.join(docs, "資料助秘蜜罐觀測")
        os.makedirs(d, exist_ok=True)
        return d

    def pref(self, patch=None):
        r = self.db.row("SELECT data FROM hp_pref WHERE uid=%s", (self.uid,))
        cur = json.loads(r["data"]) if r and r["data"] else {}
        if patch:
            cur.update(patch)
            self.db.exec("REPLACE INTO hp_pref (uid, data) VALUES (%s, %s)", (self.uid, json.dumps(cur, ensure_ascii=False)))
        return cur

    # ================================================================ 這台電腦記住我
    def remember_token(self):
        import hashlib
        import secrets
        tok = secrets.token_urlsafe(24)
        self.db.exec("UPDATE sys_user SET remember=%s WHERE uid=%s", (hashlib.sha256(tok.encode()).hexdigest(), self.uid))
        return tok

    def login_token(self, uid, tok):
        import hashlib
        u = self.db.row("SELECT * FROM sys_user WHERE uid=%s", (uid or "",))
        if not u or not tok or not u["active"] or u["remember"] != hashlib.sha256(tok.encode()).hexdigest():
            raise BizError("自動登入已失效，請重新登入")
        self.user = u
        self.perms = {r["func"]: r["lvl"] for r in self.db.rows("SELECT func, lvl FROM sys_user_perm WHERE uid=%s",
                                                                 (u["uid"],))}
        self.db.exec("UPDATE sys_user SET last_login=NOW() WHERE uid=%s", (u["uid"],))
        self.log("login_auto", u["uid"])
        return u

    def forget_token(self):
        self.db.exec("UPDATE sys_user SET remember='' WHERE uid=%s", (self.uid,))



    # ================================================================ 釋放空間、移除程式紀錄
    def clean_log(self, practice, category, files, nbytes, how, failed=0, detail=""):
        return self.db.exec("INSERT INTO hp_clean_log (uid, practice, category, files, bytes, how, failed, detail) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                            (self.uid, int(bool(practice)), category[:40], files, nbytes, how, failed, str(detail)[:4000]))

    def clean_logs(self, limit=200):
        rows = self.db.rows("SELECT * FROM hp_clean_log ORDER BY id DESC LIMIT %s", (limit,))
        for r in rows:
            r["at"] = r["at"].strftime("%Y-%m-%d %H:%M")
        return rows

    def app_log(self, practice, app, action, result, items=0, nbytes=0, detail="", publisher="", version=""):
        return self.db.exec("INSERT INTO hp_app_log (uid, practice, app, publisher, version, action, result, items, bytes, "
                            "detail) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                            (self.uid, int(bool(practice)), app[:200], (publisher or "")[:120], (version or "")[:60],
                             action, result, items, nbytes, str(detail)[:4000]))

    def app_logs(self, limit=200):
        rows = self.db.rows("SELECT * FROM hp_app_log ORDER BY id DESC LIMIT %s", (limit,))
        for r in rows:
            r["at"] = r["at"].strftime("%Y-%m-%d %H:%M")
        return rows

    # ================================================================ 掃毒紀錄
    def scan_log(self, phase, target, res, action="", demo=0):
        return self.db.exec("INSERT INTO hp_scan_log (uid, phase, target, status, threats, detail, action, demo) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                            (self.uid or "guard", phase, str(target)[:500], res["status"], len(res.get("threats", [])),
                             json.dumps(res, ensure_ascii=False, default=str)[:200000], action, demo))

    def scan_action(self, log_id, action):
        self.db.exec("UPDATE hp_scan_log SET action=%s WHERE id=%s", (action, log_id))

    def scan_logs(self, limit=200, status=""):
        where, args = [], []
        if status:
            where.append("status=%s")
            args.append(status)
        rows = self.db.rows("SELECT * FROM hp_scan_log%s ORDER BY id DESC LIMIT %%s" % (
            (" WHERE " + " AND ".join(where)) if where else ""), tuple(args) + (limit,))
        for r in rows:
            r["at"] = r["at"].strftime("%Y-%m-%d %H:%M:%S")
            try:
                r["detail"] = json.loads(r["detail"] or "{}")
            except ValueError:
                r["detail"] = {}
        return rows

    # ================================================================ 常駐偵測警示
    def alert(self, kind, level, title, detail="", ref="", practice=0):
        return self.db.exec("INSERT INTO hp_alert (kind, level, title, detail, ref, practice) VALUES (%s, %s, %s, %s, %s, %s)",
                            (kind, level, title[:200], str(detail)[:4000], str(ref)[:500], int(bool(practice))))

    def alerts(self, limit=300, only_open=False, since_id=0):
        where, args = [], []
        if only_open:
            where.append("ack=0")
        if since_id:
            where.append("id>%s")
            args.append(int(since_id))
        rows = self.db.rows("SELECT * FROM hp_alert%s ORDER BY id DESC LIMIT %%s" % (
            (" WHERE " + " AND ".join(where)) if where else ""), tuple(args) + (limit,))
        for r in rows:
            r["at"] = r["at"].strftime("%Y-%m-%d %H:%M:%S")
        return rows

    def alert_ack(self, ids, note=""):
        self.need("GUARD", 2)
        ids = [int(i) for i in ids or []]
        if not ids:
            return 0
        n = self.db.exec("UPDATE hp_alert SET ack=1, ack_by=%%s, note=%%s WHERE id IN (%s)" % ",".join(map(str, ids)),
                         (self.uid, (note or "")[:300]))
        self.log("alert_ack", "", "%d 筆 %s" % (len(ids), note))
        return n

    def baseline(self, k, v=None):
        if v is None:
            r = self.db.row("SELECT v FROM hp_baseline WHERE k=%s", (k,))
            return json.loads(r["v"]) if r and r["v"] else None
        self.db.exec("REPLACE INTO hp_baseline (k, v) VALUES (%s, %s)", (k, json.dumps(v, ensure_ascii=False)))
        return v

    # ================================================================ 蜜罐事件
    HONEY_COLS = ("source", "service", "kind", "session", "src_ip", "src_port", "dst_port", "username", "password", "ok",
                  "command", "client", "tactic", "cc", "country", "lat", "lon", "at")

    def honey_add(self, events):
        rows = []
        for e in events:
            e = dict(e)
            if not e.get("at"):
                e["at"] = datetime.datetime.now()
            rows.append(tuple(e.get(c, 0 if c in ("src_port", "dst_port", "ok", "lat", "lon") else "") for c in self.HONEY_COLS))
        if rows:
            self.db.exec_many("INSERT INTO hp_honey_event (%s) VALUES (%s)" % (", ".join(self.HONEY_COLS),
                                                                               ", ".join(["%s"] * len(self.HONEY_COLS))), rows)
        return len(rows)

    def _honey_where(self, source="", hours=0, q=""):
        where, args = [], []
        if source:
            where.append("source IN (%s)" % ",".join(["%s"] * len(source.split(","))))
            args += source.split(",")
        if hours:
            where.append("at>=NOW()-INTERVAL %s HOUR")
            args.append(int(hours))
        if q:
            where.append("(src_ip LIKE %s OR username LIKE %s OR password LIKE %s OR command LIKE %s)")
            args += ["%" + q + "%"] * 4
        return (" WHERE " + " AND ".join(where)) if where else "", args

    def honey_events(self, limit=300, source="", hours=0, q="", since_id=0):
        w, a = self._honey_where(source, hours, q)
        if since_id:
            w = (w + " AND " if w else " WHERE ") + "id>%s"
            a.append(int(since_id))
        rows = self.db.rows("SELECT * FROM hp_honey_event%s ORDER BY id DESC LIMIT %%s" % w, tuple(a) + (int(limit),))
        for r in rows:
            r["at"] = r["at"].strftime("%Y-%m-%d %H:%M:%S")
        return rows

    def honey_stats(self, source="", hours=0):
        w, a = self._honey_where(source, hours)
        a = tuple(a)
        and_ = (w + " AND ") if w else " WHERE "
        q = lambda sql: self.db.rows(sql, a)  # noqa: E731
        tot = self.db.row("SELECT COUNT(*) n, COUNT(DISTINCT src_ip) ips, SUM(kind='login') logins, SUM(kind='command') cmds, "
                          "SUM(kind='download') dls, SUM(ok=1 AND kind='login') ok FROM hp_honey_event" + w, a) or {}
        return dict(
            total={k: int(v or 0) for k, v in tot.items()},
            services=q("SELECT service k, COUNT(*) n FROM hp_honey_event%s GROUP BY service ORDER BY n DESC" % w),
            countries=q("SELECT cc, country, COUNT(*) n, AVG(lat) lat, AVG(lon) lon FROM hp_honey_event%s cc<>'' GROUP BY cc, "
                        "country ORDER BY n DESC LIMIT 30" % and_),
            users=q("SELECT username k, COUNT(*) n FROM hp_honey_event%s kind='login' AND username<>'' GROUP BY username "
                    "ORDER BY n DESC LIMIT 15" % and_),
            passwords=q("SELECT password k, COUNT(*) n FROM hp_honey_event%s kind='login' AND password<>'' GROUP BY password "
                        "ORDER BY n DESC LIMIT 15" % and_),
            commands=q("SELECT command k, COUNT(*) n FROM hp_honey_event%s kind='command' AND command<>'' GROUP BY command "
                       "ORDER BY n DESC LIMIT 15" % and_),
            paths=q("SELECT command k, COUNT(*) n FROM hp_honey_event%s kind='request' GROUP BY command ORDER BY n DESC LIMIT 15"
                    % and_),
            tactics=q("SELECT tactic k, COUNT(*) n FROM hp_honey_event%s tactic<>'' GROUP BY tactic ORDER BY n DESC" % and_),
            ips=q("SELECT src_ip k, MAX(country) country, COUNT(*) n, MAX(at) last FROM hp_honey_event%s src_ip<>'' GROUP BY "
                  "src_ip ORDER BY n DESC LIMIT 15" % and_),
            hours=q("SELECT DATE_FORMAT(at, '%%%%m-%%%%d %%%%H:00') k, COUNT(*) n FROM hp_honey_event%s GROUP BY k ORDER BY k "
                    "DESC LIMIT 48" % w),
        )

    def honey_clear(self, source):
        self.need("HONEY", 2)
        n = self.db.exec("DELETE FROM hp_honey_event WHERE source=%s", (source,)) if source else \
            self.db.exec("DELETE FROM hp_honey_event")
        self.log("honey_clear", source or "全部", "%d 筆" % n)
        return n

    # ================================================================ 首頁統計
    def stats(self):
        q = lambda sql, *a: self.db.value(sql, a) or 0  # noqa: E731
        return dict(freed=int(q("SELECT COALESCE(SUM(bytes),0) FROM hp_clean_log WHERE practice=0")),
                    freed_practice=int(q("SELECT COALESCE(SUM(bytes),0) FROM hp_clean_log WHERE practice=1")),
                    cleans=q("SELECT COUNT(*) FROM hp_clean_log"),
                    apps_removed=q("SELECT COUNT(*) FROM hp_app_log WHERE action='uninstall' AND result='ok'"),
                    scans=q("SELECT COUNT(*) FROM hp_scan_log"),
                    threats=q("SELECT COUNT(*) FROM hp_scan_log WHERE status='infected'"),
                    alerts_open=q("SELECT COUNT(*) FROM hp_alert WHERE ack=0"),
                    alerts_danger=q("SELECT COUNT(*) FROM hp_alert WHERE ack=0 AND level='danger'"),
                    honey_count=q("SELECT COUNT(*) FROM hp_honey_event"),
                    honey_today=q("SELECT COUNT(*) FROM hp_honey_event WHERE at>=CURDATE()"))