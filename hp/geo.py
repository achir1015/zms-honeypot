"""來源位置與攻擊手法分類。

* 模擬攻擊：攻擊程式從 127.0.1.N 這些「本機迴路」位址連到蜜罐（還是在自己電腦裡，不會出網路），
  每個 N 對應一個「虛擬攻擊者國家」，讓攻擊地圖有東西看。畫面上會清楚標示「模擬」。
* 虛擬範例資料用文件專用的 IP（192.0.2.x、198.51.100.x、203.0.113.x，RFC 5737，網路上不存在）。
* 真的外部 IP（匯入 Cowrie／T-Pot 紀錄）要查國家時，由使用者按按鈕才用 ip-api.com 免費服務查詢。
"""
import ipaddress
import json
import re
import urllib.request

# (代碼, 中文, 緯度, 經度)：常見攻擊來源國家（教學用）
COUNTRIES = [
    ("CN", "中國", 34.7, 113.6), ("RU", "俄羅斯", 55.8, 37.6), ("US", "美國", 39.0, -77.5), ("BR", "巴西", -23.5, -46.6),
    ("IN", "印度", 19.1, 72.9), ("VN", "越南", 10.8, 106.7), ("DE", "德國", 50.1, 8.7), ("NL", "荷蘭", 52.4, 4.9),
    ("KR", "南韓", 37.6, 127.0), ("IR", "伊朗", 35.7, 51.4), ("ID", "印尼", -6.2, 106.8), ("UA", "烏克蘭", 50.5, 30.5),
    ("FR", "法國", 48.9, 2.4), ("GB", "英國", 51.5, -0.1), ("SG", "新加坡", 1.35, 103.8), ("JP", "日本", 35.7, 139.7),
    ("TR", "土耳其", 41.0, 29.0), ("RO", "羅馬尼亞", 44.4, 26.1), ("PK", "巴基斯坦", 24.9, 67.0), ("NG", "奈及利亞", 6.5, 3.4),
    ("MX", "墨西哥", 19.4, -99.1), ("TH", "泰國", 13.8, 100.5), ("AR", "阿根廷", -34.6, -58.4), ("ZA", "南非", -26.2, 28.0),
    ("CA", "加拿大", 43.7, -79.4), ("AU", "澳洲", -33.9, 151.2), ("HK", "香港", 22.3, 114.2), ("PL", "波蘭", 52.2, 21.0),
    ("EG", "埃及", 30.0, 31.2), ("BD", "孟加拉", 23.8, 90.4),
]
CC = {c[0]: c for c in COUNTRIES}
HOME = ("TW", "台灣（你的蜜罐）", 25.03, 121.56)


def sim_ip(i):
    """第 i 個模擬攻擊者的本機迴路位址。"""
    return "127.0.1.%d" % (i % len(COUNTRIES) + 1)


def locate(ip):
    """回傳 (cc, country, lat, lon)；查不到回傳空的。"""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return "", "", 0.0, 0.0
    s = str(a)
    m = re.match(r"^127\.0\.1\.(\d+)$", s)
    if m:
        c = COUNTRIES[(int(m.group(1)) - 1) % len(COUNTRIES)]
        return c[0], c[1] + "（模擬）", c[2], c[3]
    if a.is_loopback:
        return "", "本機（你自己測試）", 0.0, 0.0
    for net, idx in (("192.0.2.0/24", 0), ("198.51.100.0/24", 10), ("203.0.113.0/24", 20)):
        if a in ipaddress.ip_network(net):
            c = COUNTRIES[(idx + int(s.split(".")[-1])) % len(COUNTRIES)]
            return c[0], c[1] + "（範例）", c[2], c[3]
    if a.is_private or a.is_link_local:
        return "", "內部網路（虛擬機或區網）", 0.0, 0.0
    return "", "", 0.0, 0.0


def lookup_online(ips):
    """用 ip-api.com（免費、免金鑰）查國家；一次最多 100 個。回傳 {ip: (cc, country, lat, lon)}。"""
    out = {}
    ips = [i for i in ips if i]
    for k in range(0, len(ips), 100):
        chunk = ips[k:k + 100]
        body = json.dumps([{"query": i, "fields": "status,countryCode,country,lat,lon,query", "lang": "zh-CN"} for i in chunk]).encode()
        req = urllib.request.Request("http://ip-api.com/batch", data=body, headers={"Content-Type": "application/json",
                                                                                    "User-Agent": "zms-honeypot"})
        with urllib.request.urlopen(req, timeout=20) as r:
            for x in json.loads(r.read().decode("utf-8")):
                if x.get("status") == "success":
                    name = CC.get(x.get("countryCode"), (None, x.get("country") or ""))[1]
                    out[x["query"]] = (x.get("countryCode") or "", name, float(x.get("lat") or 0), float(x.get("lon") or 0))
    return out


# ====================================================================== 攻擊手法分類
CMD_TACTICS = [
    (r"\b(wget|curl|tftp|ftpget|scp)\b.*(http|ftp|\d+\.\d+\.\d+\.\d+)", "下載惡意程式"),
    (r"\b(xmrig|minerd|cpuminer|stratum\+tcp|nicehash|monero)\b", "挖礦程式"),
    (r"(authorized_keys|crontab|/etc/rc\.local|systemctl enable|useradd|adduser|passwd\s)", "植入後門／常駐"),
    (r"(history\s+-c|rm\s+-rf\s+/var/log|unset HISTFILE|>\s*/var/log|shred)", "清除痕跡"),
    (r"/bin/busybox|\b(chmod\s+\+?7|chmod\s+\+x|sudo|su\s)", "提升權限／執行"),
    (r"^(ls|pwd|cd)\b|\b(uname|whoami|id|cat\s+/etc/(passwd|shadow|issue)|ifconfig|ip a|w\b|nproc|lscpu|free|df|ps|top|hostname)\b", "偵察系統"),
    (r"\b(nmap|masscan|zmap|ping)\b", "掃描內網"),
]
HTTP_TACTICS = [
    (r"(\.\./|%2e%2e|/etc/passwd)", "路徑穿越"),
    (r"('|%27)\s*(or|and)\s|union\s+select|sleep\(|benchmark\(", "SQL 注入"),
    (r"<script|%3cscript|onerror=|javascript:", "XSS 跨站腳本"),
    (r"(\.env|\.git/|config\.php|wp-config|\.aws|id_rsa|backup\.(zip|sql))", "竊取設定檔"),
    (r"(wp-login|xmlrpc\.php|/administrator|/admin|/login|phpmyadmin|/manager/html)", "管理頁面暴力破解"),
    (r"(cgi-bin|shell\?|cmd=|exec=|/bin/sh|;wget|\$\(|`)", "遠端執行指令"),
    (r"(/boaform|/GponForm|/HNAP1|/setup\.cgi|luci)", "攻擊路由器／IoT"),
]


def tactic_cmd(cmd):
    for pat, name in CMD_TACTICS:
        if re.search(pat, cmd or "", re.I):
            return name
    return "其他指令"


def tactic_http(path, body=""):
    s = (path or "") + " " + (body or "")
    for pat, name in HTTP_TACTICS:
        if re.search(pat, s, re.I):
            return name
    return "一般掃描"
