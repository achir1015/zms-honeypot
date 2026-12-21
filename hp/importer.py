"""匯入在虛擬機裡架的 Cowrie（或 T-Pot 裡的 Cowrie）紀錄：cowrie.json（每行一筆 JSON）。

T-Pot 的 Cowrie 紀錄在 ~/tpotce/data/cowrie/log/cowrie.json；單獨用 Docker 跑的 Cowrie 在容器裡
/cowrie/cowrie-git/var/log/cowrie/cowrie.json（用 docker cp 複製出來）。
"""
import datetime
import gzip
import json
import os

from . import geo
from .core import BizError

EVENTS = {
    "cowrie.session.connect": "connect", "cowrie.login.failed": "login", "cowrie.login.success": "login",
    "cowrie.command.input": "command", "cowrie.command.failed": "command", "cowrie.session.file_download": "download",
    "cowrie.session.file_upload": "download", "cowrie.direct-tcpip.request": "scan",
}


def _ts(s):
    try:
        d = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        if d.tzinfo:
            d = d.astimezone().replace(tzinfo=None)
        return d
    except ValueError:
        return datetime.datetime.now()


def parse(path, source="cowrie"):
    if not os.path.isfile(path):
        raise BizError("找不到檔案：%s" % path)
    op = gzip.open if path.lower().endswith(".gz") else open
    out, clients, bad = [], {}, 0
    with op(path, "rt", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                j = json.loads(line)
            except ValueError:
                bad += 1
                continue
            eid = j.get("eventid", "")
            if eid == "cowrie.client.version":
                clients[j.get("session", "")] = str(j.get("version", ""))[:200]
                continue
            kind = EVENTS.get(eid)
            if not kind:
                continue
            src = j.get("src_ip", "")
            cc, country, lat, lon = geo.locate(src)
            e = dict(source=source, service="telnet" if str(j.get("protocol", "")).lower() == "telnet" or j.get("dst_port") == 23
                     else "ssh", kind=kind, session=str(j.get("session", ""))[:24], src_ip=src, src_port=int(j.get("src_port") or 0),
                     dst_port=int(j.get("dst_port") or 0), username=str(j.get("username", ""))[:80],
                     password=str(j.get("password", ""))[:120], ok=int(eid == "cowrie.login.success"),
                     command=str(j.get("input") or j.get("url") or j.get("dst_ip", ""))[:1000],
                     client=clients.get(j.get("session", ""), ""), at=_ts(j.get("timestamp")),
                     cc=cc, country=country, lat=lat, lon=lon)
            if kind == "command":
                e["tactic"] = geo.tactic_cmd(e["command"])
            elif kind == "login":
                e["tactic"] = "暴力破解密碼"
            elif kind == "download":
                e["tactic"] = "下載惡意程式"
            out.append(e)
    return out, bad


def import_file(base, path, source="cowrie"):
    base.need("HONEY", 2)
    events, bad = parse(path, source)
    if not events:
        raise BizError("檔案裡沒有看得懂的 Cowrie 紀錄（要是 cowrie.json，每行一筆 JSON）")
    n = 0
    for k in range(0, len(events), 1000):
        n += base.honey_add(events[k:k + 1000])
    ips = sorted({e["src_ip"] for e in events if e["src_ip"] and not e["cc"] and not e["country"]})
    base.log("honey_import", os.path.basename(path), "%d 筆" % n)
    return dict(imported=n, bad=bad, unknown_ips=len(ips), sessions=len({e["session"] for e in events}))


def geolocate_unknown(base, limit=500):
    """把沒有國家的來源 IP 送到 ip-api.com 查詢（使用者按按鈕才會執行）。"""
    base.need("HONEY", 2)
    ips = [r["src_ip"] for r in base.db.rows("SELECT DISTINCT src_ip FROM hp_honey_event WHERE cc='' AND country='' AND src_ip<>'' "
                                              "LIMIT %s", (limit,))]
    if not ips:
        return dict(found=0, asked=0)
    try:
        res = geo.lookup_online(ips)
    except Exception as e:
        raise BizError("查詢失敗（需要網路）：%s" % e)
    for ip, (cc, country, lat, lon) in res.items():
        base.db.exec("UPDATE hp_honey_event SET cc=%s, country=%s, lat=%s, lon=%s WHERE src_ip=%s AND cc=''",
                     (cc, country, lat, lon, ip))
    base.log("honey_geo", "", "查 %d 個 IP，找到 %d 個" % (len(ips), len(res)))
    return dict(found=len(res), asked=len(ips))
