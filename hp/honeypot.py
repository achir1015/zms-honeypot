"""內建的低互動蜜罐：假的 SSH、Telnet、網站管理頁、FTP、遠端桌面（RDP）、MySQL。

安全設計（照規格書「千萬不要直接暴露在家庭或公司的主內網」）：
* 只能聽「本機 127.0.0.1」或「虛擬機專用的隔離網路卡」（Hyper-V 內部交換器、VirtualBox 僅限主機、VMware VMnet）。
  程式碼直接拒絕 0.0.0.0、實體網路卡（Wi-Fi、乙太網路）的位址，所以就算設定錯了也不會對外開放。
* 全部是「假服務」：不會真的執行任何指令、不會下載任何檔案（wget／curl 只記下網址）、不會連到別的地方。
* 每個連線最多 5 分鐘、最多 60 個同時連線，避免被拖垮。

紀錄寫進資料表 hp_honey_event（帳號、密碼、指令、網址、用戶端版本），攻擊地圖與統計都讀這張表。
"""
import os
import queue
import re
import secrets
import socket
import struct
import threading
import time
import traceback

from . import geo
from .settings import data_dir

SERVICES = {
    "ssh": dict(name="SSH 遠端登入", port=2222, desc="假的 Linux 伺服器（Ubuntu），任何人登入都會進到假的命令列，指令全部被記下來"),
    "telnet": dict(name="Telnet", port=2323, desc="殭屍網路（Mirai）最愛掃的老舊登入服務，常見於 IoT 監視器、路由器"),
    "http": dict(name="網站管理頁", port=8088, desc="假的路由器管理頁面，記錄掃描的網址、SQL 注入、輸入的帳號密碼"),
    "ftp": dict(name="FTP 檔案傳輸", port=2121, desc="假的 FTP 伺服器，記錄登入嘗試（匿名登入會看到假檔案）"),
    "rdp": dict(name="遠端桌面 RDP", port=33890, desc="只記錄誰來敲門、用什麼帳號（mstshash），不提供真的遠端桌面"),
    "mysql": dict(name="MySQL 資料庫", port=33306, desc="假的資料庫，記錄暴力破解的帳號（密碼是雜湊，看不到明文）"),
}
WEAK = {"123456", "password", "admin", "root", "12345678", "1234", "12345", "qwerty", "toor", "raspberry", "ubuntu", "1qaz2wsx",
        "admin123", "pass", "test", "guest", "default", "xc3511", "vizxv", "888888", "666666", "000000", "abc123"}
VIRTUAL_NIC = re.compile(r"vEthernet|VirtualBox|VMware|VMnet|Hyper-V|WSL|Host-Only|Default Switch|vboxnet|bridge100|utun", re.I)
MAX_CONN = 60
SESSION_SECS = 300


# ====================================================================== 可以聽的位址
def allowed_binds():
    """只有本機與虛擬機隔離網路卡可以選。"""
    out = [dict(ip="127.0.0.1", name="只限這台電腦（本機）", kind="loopback",
                why="最安全：只有自己的電腦連得到，適合自己扮演駭客練習")]
    try:
        import psutil
        stats = psutil.net_if_stats()
        for name, addrs in psutil.net_if_addrs().items():
            if not VIRTUAL_NIC.search(name):
                continue
            for a in addrs:
                if a.family == socket.AF_INET and not a.address.startswith(("127.", "169.254.")):
                    up = stats.get(name).isup if stats.get(name) else False
                    out.append(dict(ip=a.address, name="%s（虛擬機隔離網路）" % name, kind="vm", up=up,
                                    why="只有接在這個虛擬交換器上的虛擬機連得到；請確認這張網路卡沒有橋接到實體網路"))
    except Exception:
        pass
    return out


def _check_bind(ip):
    if ip in ("0.0.0.0", "::", ""):
        raise ValueError("為了安全，蜜罐不能聽所有網路卡（0.0.0.0），請選本機或虛擬機隔離網路")
    if not any(b["ip"] == ip for b in allowed_binds()):
        raise ValueError("%s 不是本機或虛擬機隔離網路卡，為了不暴露在家庭／公司內網，不能使用" % ip)


# ====================================================================== 蜜罐管理
class HoneyPot:
    def __init__(self):
        self.running = False
        self.bind = "127.0.0.1"
        self.listeners = {}          # service → socket
        self.errors = {}
        self.q = queue.Queue()
        self.stop_ev = threading.Event()
        self.conns = 0
        self.lock = threading.Lock()
        self.on_event = None         # 常駐偵測用：有人連線就通知
        self.counts = {}
        self.started_at = 0
        self.db = None
        self._writer = None

    # ------------------------------------------------------------ 啟動／停止
    def start(self, db, bind="127.0.0.1", ports=None, services=None):
        self.stop()
        _check_bind(bind)
        self.db, self.bind = db, bind
        self.stop_ev = threading.Event()
        self.errors, self.listeners, self.counts = {}, {}, {}
        ports = dict({k: v["port"] for k, v in SERVICES.items()}, **(ports or {}))
        for svc in services or list(SERVICES):
            if svc not in SERVICES:
                continue
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                if os.name == "nt":
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                s.bind((bind, int(ports[svc])))
                s.listen(32)
                s.settimeout(1.0)
                self.listeners[svc] = s
                threading.Thread(target=self._accept_loop, args=(svc, s, int(ports[svc])), daemon=True,
                                 name="honey-" + svc).start()
            except OSError as e:
                self.errors[svc] = "連接埠 %s 無法使用：%s" % (ports[svc], e)
        self.running = bool(self.listeners)
        self.started_at = time.time()
        if not self._writer or not self._writer.is_alive():
            self._writer = threading.Thread(target=self._write_loop, daemon=True, name="honey-writer")
            self._writer.start()
        return self.status()

    def stop(self):
        self.stop_ev.set()
        for s in self.listeners.values():
            try:
                s.close()
            except OSError:
                pass
        self.listeners = {}
        self.running = False

    def status(self):
        return dict(running=self.running, bind=self.bind, since=self.started_at, conns=self.conns, errors=self.errors,
                    services=[dict(id=k, name=v["name"], desc=v["desc"], port=(self.listeners[k].getsockname()[1]
                                                                                 if k in self.listeners else None),
                                   on=k in self.listeners, hits=self.counts.get(k, 0)) for k, v in SERVICES.items()])

    def port_of(self, svc):
        s = self.listeners.get(svc)
        return s.getsockname()[1] if s else None

    # ------------------------------------------------------------ 紀錄
    def emit(self, **e):
        e.setdefault("source", "sim" if str(e.get("src_ip", "")).startswith("127.0.1.") else "local")
        cc, country, lat, lon = geo.locate(e.get("src_ip", ""))
        e.update(cc=cc, country=country, lat=lat, lon=lon)
        self.q.put(e)
        svc = e.get("service")
        if e.get("kind") == "connect":
            self.counts[svc] = self.counts.get(svc, 0) + 1
        if self.on_event:
            try:
                self.on_event(e)
            except Exception:
                pass

    def _write_loop(self):
        from .core import Base
        buf = []
        while True:
            try:
                buf.append(self.q.get(timeout=1.0))
                while len(buf) < 200:
                    buf.append(self.q.get_nowait())
            except queue.Empty:
                pass
            if buf and self.db:
                try:
                    Base(self.db).honey_add(buf)
                    buf = []
                except Exception:
                    traceback.print_exc()
                    time.sleep(2)
                    if len(buf) > 5000:
                        buf = buf[-1000:]

    # ------------------------------------------------------------ 連線
    def _accept_loop(self, svc, s, port):
        while not self.stop_ev.is_set():
            try:
                c, addr = s.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with self.lock:
                if self.conns >= MAX_CONN:
                    c.close()
                    continue
                self.conns += 1
            threading.Thread(target=self._handle, args=(svc, c, addr, port), daemon=True).start()

    def _handle(self, svc, c, addr, port):
        sess = secrets.token_hex(4)
        ctx = dict(service=svc, session=sess, src_ip=addr[0], src_port=addr[1], dst_port=port)
        c.settimeout(30)
        t_end = time.time() + SESSION_SECS
        try:
            self.emit(kind="connect", **ctx)
            HANDLERS[svc](self, c, ctx, t_end)
        except (OSError, EOFError, ValueError):
            pass
        except Exception:
            traceback.print_exc()
        finally:
            try:
                c.close()
            except OSError:
                pass
            with self.lock:
                self.conns -= 1


POT = HoneyPot()


# ====================================================================== 假的 Linux 命令列（SSH、Telnet 共用）
FAKE_FILES = {
    "/": "bin  boot  dev  etc  home  lib  lib64  media  mnt  opt  proc  root  run  sbin  srv  sys  tmp  usr  var",
    "/root": "backup.tar.gz  .bash_history  .ssh  notes.txt",
    "/etc": "hostname  hosts  issue  os-release  passwd  shadow  ssh  crontab  nginx  mysql",
    "/tmp": "", "/var": "backups  cache  lib  log  www", "/home": "ubuntu  deploy", "/var/www": "html",
}
FAKE_CAT = {
    "/etc/passwd": "root:x:0:0:root:/root:/bin/bash\ndaemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin\nwww-data:x:33:33:www-data:/var/www:/usr/sbin/nologin\nubuntu:x:1000:1000:Ubuntu:/home/ubuntu:/bin/bash\nmysql:x:112:117:MySQL Server,,,:/nonexistent:/bin/false",
    "/etc/issue": "Ubuntu 20.04.6 LTS \\n \\l",
    "/etc/hostname": "srv-web01",
    "/etc/os-release": 'NAME="Ubuntu"\nVERSION="20.04.6 LTS (Focal Fossa)"\nID=ubuntu\nPRETTY_NAME="Ubuntu 20.04.6 LTS"',
    "/proc/cpuinfo": "processor\t: 0\nvendor_id\t: GenuineIntel\nmodel name\t: Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz\ncpu cores\t: 4",
    "notes.txt": "TODO: change default password!!", "/root/notes.txt": "TODO: change default password!!",
}


class FakeShell:
    def __init__(self, pot, ctx, user, write):
        self.pot, self.ctx, self.user, self.write = pot, ctx, user or "root", write
        self.cwd = "/root" if self.user == "root" else "/home/" + self.user
        self.host = "srv-web01"

    def prompt(self):
        p = "~" if self.cwd in ("/root", "/home/" + self.user) else self.cwd
        return "%s@%s:%s%s " % (self.user, self.host, p, "#" if self.user == "root" else "$")

    def banner(self):
        return ("Welcome to Ubuntu 20.04.6 LTS (GNU/Linux 5.4.0-169-generic x86_64)\r\n\r\n"
                " * Documentation:  https://help.ubuntu.com\r\n\r\n"
                "Last login: %s from 10.0.0.12\r\n" % time.strftime("%a %b %d %H:%M:%S %Y", time.localtime(time.time() - 86400 * 3)))

    def run(self, line):
        """執行一行（可能用 ; && | 串好幾個指令）：回傳要顯示的文字；回傳 None 表示離線。"""
        line = line.strip()
        if not line:
            return ""
        self.pot.emit(kind="command", command=line[:1000], tactic=geo.tactic_cmd(line), username=self.user, **self.ctx)
        out = []
        for part in re.split(r"\s*(?:;|&&|\|\|)\s*", line):
            part = part.split("|")[0].strip()
            if not part:
                continue
            r = self._one(part)
            if r is None:
                return None
            if r:
                out.append(r)
        return "\r\n".join(out)

    def _one(self, cmd):
        args = cmd.split()
        c = args[0].split("/")[-1]
        a1 = args[1] if len(args) > 1 else ""
        if c in ("exit", "logout", "quit"):
            return None
        if c in ("wget", "curl", "tftp", "ftpget"):
            url = next((x for x in args[1:] if re.match(r"^(https?|ftp|tftp)://|^\d+\.\d+\.\d+\.\d+", x)), a1)
            self.pot.emit(kind="download", command=url[:1000], tactic="下載惡意程式", username=self.user, **self.ctx)
            name = url.rstrip("/").split("/")[-1] or "index.html"
            return ("--%s--  %s\r\nResolving... connected.\r\nHTTP request sent, awaiting response... 200 OK\r\n"
                    "Length: 1043560 (1019K) [application/octet-stream]\r\nSaving to: '%s'\r\n\r\n%s  100%%[===================>]   1019K  --.-KB/s    in 0.3s\r\n"
                    % (time.strftime("%Y-%m-%d %H:%M:%S"), url, name, name))
        simple = {
            "whoami": self.user, "id": "uid=0(root) gid=0(root) groups=0(root)" if self.user == "root" else
            "uid=1000(%s) gid=1000(%s) groups=1000(%s),27(sudo)" % ((self.user,) * 3),
            "hostname": self.host, "pwd": self.cwd, "nproc": "4", "w": " 10:14:02 up 47 days,  3:12,  1 user,  load average: 0.08, 0.03, 0.01",
            "uptime": " 10:14:02 up 47 days,  3:12,  1 user,  load average: 0.08, 0.03, 0.01",
            "free": "              total        used        free      shared  buff/cache   available\r\nMem:        8152236     1203344     5120988       10468     1827904     6650240\r\nSwap:       2097148           0     2097148",
            "df": "Filesystem     1K-blocks    Used Available Use% Mounted on\r\n/dev/sda1       81120924 9183352  71921188  12% /",
            "ps": "  PID TTY          TIME CMD\r\n 1621 pts/0    00:00:00 bash\r\n 1702 pts/0    00:00:00 ps",
            "ifconfig": "eth0: flags=4163<UP,BROADCAST,RUNNING,MULTICAST>  mtu 1500\r\n        inet 10.0.0.25  netmask 255.255.255.0  broadcast 10.0.0.255",
            "history": "    1  apt update\r\n    2  systemctl restart nginx\r\n    3  mysql -u root -p", "lscpu": "Architecture: x86_64\r\nCPU(s): 4\r\nModel name: Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz",
            "echo": " ".join(args[1:]).strip("'\""), "clear": "\x1b[2J\x1b[H", "sudo": "", "su": "", "export": "", "unset": "",
            "cd": None, "ls": None, "cat": None, "uname": None,
        }
        if c in simple and simple[c] is not None:
            return simple[c]
        if c == "uname":
            return "Linux %s 5.4.0-169-generic #187-Ubuntu SMP Thu Nov 23 14:52:28 UTC 2023 x86_64 x86_64 x86_64 GNU/Linux" % self.host \
                if "-a" in args else "Linux"
        if c == "cd":
            t = a1 or ("/root" if self.user == "root" else "/home/" + self.user)
            t = t if t.startswith("/") else (self.cwd.rstrip("/") + "/" + t)
            t = os.path.normpath(t).replace("\\", "/")
            if t in FAKE_FILES or t in ("/usr", "/opt", "/srv"):
                self.cwd = t
                return ""
            return "-bash: cd: %s: No such file or directory" % a1
        if c == "ls":
            t = next((x for x in args[1:] if not x.startswith("-")), self.cwd)
            t = t if t.startswith("/") else (self.cwd.rstrip("/") + "/" + t)
            t = os.path.normpath(t).replace("\\", "/")
            v = FAKE_FILES.get(t)
            if v is None:
                return "ls: cannot access '%s': No such file or directory" % t
            return v if "-l" not in cmd else "\r\n".join("drwxr-xr-x 2 root root 4096 Mar 14 09:21 " + n for n in v.split())
        if c == "cat":
            t = a1 if a1.startswith("/") else (self.cwd.rstrip("/") + "/" + a1)
            if a1 in ("/etc/shadow",) and self.user != "root":
                return "cat: /etc/shadow: Permission denied"
            if a1 == "/etc/shadow":
                return "root:$6$Vw5d1u7T$Q0qX3a8yF2.example.hash:19000:0:99999:7:::"
            return FAKE_CAT.get(a1) or FAKE_CAT.get(t) or "cat: %s: No such file or directory" % a1
        if c in ("chmod", "mkdir", "touch", "rm", "mv", "cp", "crontab", "useradd", "passwd", "kill", "pkill", "nohup", "systemctl",
                 "service", "apt", "apt-get", "yum", "history", "unset", "export"):
            return ""
        if c in ("python", "python3", "perl", "sh", "bash", "./" + c):
            return ""
        if c.startswith("./"):
            return "-bash: %s: Permission denied" % c
        if c == "busybox" or "busybox" in cmd:
            return "%s: applet not found" % (a1 or "busybox")
        return "-bash: %s: command not found" % c


def _line_reader(recv, write, echo=True, deadline=0, mask=False):
    """一個字一個字讀，處理退格；回傳一行（不含換行）。"""
    buf = bytearray()
    while True:
        if deadline and time.time() > deadline:
            raise EOFError()
        b = recv(1)
        if not b:
            raise EOFError()
        ch = b[0]
        if ch == 255:                              # Telnet IAC：吃掉協商
            recv(2)
            continue
        if ch == 10 and not buf:                   # CR LF 的 LF：上一行已經結束了
            continue
        if ch in (13, 10):
            if echo:
                write(b"\r\n")
            return buf.decode("utf-8", "replace")
        if ch in (8, 127):
            if buf:
                buf.pop()
                if echo and not mask:
                    write(b"\b \b")
            continue
        if ch == 3:                                # Ctrl+C
            buf = bytearray()
            if echo:
                write(b"^C\r\n")
            return ""
        if ch == 4:
            raise EOFError()
        if ch < 32 and ch != 9:
            continue
        buf.append(ch)
        if len(buf) > 4000:
            return buf.decode("utf-8", "replace")
        if echo and not mask:
            write(bytes([ch]))


# ====================================================================== SSH（paramiko）
def _host_key():
    import paramiko
    p = os.path.join(data_dir(), "honey_ssh_rsa.key")
    if os.path.isfile(p):
        try:
            return paramiko.RSAKey(filename=p)
        except Exception:
            pass
    k = paramiko.RSAKey.generate(2048)
    k.write_private_key_file(p)
    return k


def _ssh(pot, c, ctx, t_end):
    import paramiko

    class Server(paramiko.ServerInterface):
        def __init__(self):
            self.tries = 0
            self.user = ""
            self.exec_cmd = None
            self.ev = threading.Event()

        def get_allowed_auths(self, username):
            return "password"

        def check_auth_password(self, username, password):
            self.tries += 1
            ok = password in WEAK or self.tries >= 3
            pot.emit(kind="login", username=username[:80], password=password[:120], ok=int(ok), tactic="暴力破解密碼",
                     client=str(getattr(t, "remote_version", ""))[:200], **ctx)
            if ok:
                self.user = username
                return paramiko.AUTH_SUCCESSFUL
            return paramiko.AUTH_FAILED

        def check_channel_request(self, kind, chanid):
            return paramiko.OPEN_SUCCEEDED if kind == "session" else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

        def check_channel_shell_request(self, channel):
            self.ev.set()
            return True

        def check_channel_pty_request(self, *a):
            return True

        def check_channel_exec_request(self, channel, command):
            self.exec_cmd = command.decode("utf-8", "replace")
            self.ev.set()
            return True

    t = paramiko.Transport(c)
    t.local_version = "SSH-2.0-OpenSSH_8.2p1 Ubuntu-4ubuntu0.9"
    t.add_server_key(_host_key())
    srv = Server()
    try:
        t.start_server(server=srv)
        chan = t.accept(40)
        if chan is None:
            return
        srv.ev.wait(15)
        sh = FakeShell(pot, ctx, srv.user, lambda b: chan.sendall(b))
        if srv.exec_cmd is not None:
            r = sh.run(srv.exec_cmd)
            chan.sendall(((r or "") + "\r\n").encode("utf-8"))
            chan.send_exit_status(0)
            chan.close()
            return
        chan.settimeout(60)
        chan.sendall((sh.banner() + "\r\n" + sh.prompt()).encode("utf-8"))
        while time.time() < t_end:
            line = _line_reader(chan.recv, chan.sendall, True, t_end)
            r = sh.run(line)
            if r is None:
                chan.sendall(b"logout\r\n")
                break
            chan.sendall(((r + "\r\n") if r else "").encode("utf-8") + sh.prompt().encode("utf-8"))
        chan.close()
    finally:
        t.close()


# ====================================================================== Telnet
def _telnet(pot, c, ctx, t_end):
    send = c.sendall
    send(b"\r\nUbuntu 20.04.6 LTS\r\nsrv-web01 login: ")
    tries = 0
    while time.time() < t_end:
        user = _line_reader(c.recv, send, False, t_end).strip()
        send(b"Password: ")
        pw = _line_reader(c.recv, send, False, t_end, mask=True).strip()
        send(b"\r\n")
        tries += 1
        ok = pw in WEAK or tries >= 3
        pot.emit(kind="login", username=user[:80], password=pw[:120], ok=int(ok), tactic="暴力破解密碼", **ctx)
        if ok:
            break
        time.sleep(0.8)
        send(b"\r\nLogin incorrect\r\nsrv-web01 login: ")
    else:
        return
    sh = FakeShell(pot, ctx, user or "root", send)
    send((sh.banner() + "\r\n" + sh.prompt()).encode("utf-8"))
    while time.time() < t_end:
        line = _line_reader(c.recv, send, False, t_end)
        r = sh.run(line)
        if r is None:
            break
        send(((r + "\r\n") if r else "").encode("utf-8") + sh.prompt().encode("utf-8"))


# ====================================================================== 網站管理頁
LOGIN_PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>Router Admin</title>
<style>body{font-family:Arial;background:#eef1f5;display:flex;justify-content:center;padding-top:80px}
form{background:#fff;padding:30px 36px;border-radius:8px;box-shadow:0 2px 10px #0002;width:300px}
h2{margin:0 0 16px;color:#234}input{width:100%%;padding:8px;margin:6px 0 12px;box-sizing:border-box}
button{width:100%%;padding:9px;background:#2b6cb0;color:#fff;border:0;border-radius:4px}.e{color:#c00;font-size:13px}</style>
</head><body><form method="post" action="/login"><h2>Router Admin</h2>%s
<label>Username</label><input name="username"><label>Password</label><input name="password" type="password">
<button>Login</button><p style="font-size:11px;color:#999">Firmware V2.1.8</p></form></body></html>"""


def _http(pot, c, ctx, t_end):
    from urllib.parse import parse_qs, unquote_plus
    c.settimeout(15)
    for _ in range(20):                                   # keep-alive 最多 20 個請求
        data = b""
        while b"\r\n\r\n" not in data and len(data) < 65536:
            b = c.recv(4096)
            if not b:
                return
            data += b
        head, _, body = data.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        try:
            method, path, _ver = lines[0].split(" ", 2)
        except ValueError:
            pot.emit(kind="scan", command=lines[0][:200], tactic="非 HTTP 的掃描", **ctx)
            return
        hdr = {}
        for ln in lines[1:]:
            if ":" in ln:
                k, v = ln.split(":", 1)
                hdr[k.strip().lower()] = v.strip()
        n = min(int(hdr.get("content-length") or 0), 16384)
        while len(body) < n:
            b = c.recv(4096)
            if not b:
                break
            body += b
        text = body[:n].decode("utf-8", "replace")
        ua = hdr.get("user-agent", "")[:200]
        upath = unquote_plus(path)
        pot.emit(kind="request", command=("%s %s" % (method, upath))[:1000], client=ua, tactic=geo.tactic_http(upath, text), **ctx)
        if method == "POST" and path.split("?")[0] in ("/login", "/cgi-bin/login", "/admin/login"):
            f = parse_qs(text)
            user = (f.get("username") or f.get("user") or f.get("log") or [""])[0]
            pw = (f.get("password") or f.get("pass") or f.get("pwd") or [""])[0]
            pot.emit(kind="login", username=user[:80], password=pw[:120], client=ua, tactic="管理頁面暴力破解", **ctx)
            page = (LOGIN_PAGE % '<p class="e">Invalid username or password.</p>').encode("utf-8")
            code = "200 OK"
        elif path.split("?")[0] in ("/", "/login", "/index.html", "/admin", "/admin/"):
            page, code = (LOGIN_PAGE % "").encode("utf-8"), "200 OK"
        else:
            page = (b"<!DOCTYPE HTML PUBLIC \"-//IETF//DTD HTML 2.0//EN\"><html><head><title>404 Not Found</title></head>"
                    b"<body><h1>Not Found</h1><p>The requested URL was not found on this server.</p><hr>"
                    b"<address>Apache/2.4.41 (Ubuntu) Server</address></body></html>")
            code = "404 Not Found"
        c.sendall(("HTTP/1.1 %s\r\nServer: Apache/2.4.41 (Ubuntu)\r\nContent-Type: text/html; charset=utf-8\r\n"
                   "Content-Length: %d\r\nConnection: keep-alive\r\n\r\n" % (code, len(page))).encode("latin-1") + page)
        if hdr.get("connection", "").lower() == "close":
            return


# ====================================================================== FTP
def _ftp(pot, c, ctx, t_end):
    send = lambda s: c.sendall((s + "\r\n").encode("utf-8"))  # noqa: E731
    send("220 (vsFTPd 3.0.3)")
    user, logged = "", False
    tries = 0
    while time.time() < t_end:
        line = _line_reader(c.recv, c.sendall, False, t_end).strip()
        if not line:
            continue
        cmd, _, arg = line.partition(" ")
        cmd = cmd.upper()
        if cmd == "USER":
            user = arg
            send("331 Please specify the password.")
        elif cmd == "PASS":
            tries += 1
            anon = user.lower() in ("anonymous", "ftp")
            pot.emit(kind="login", username=user[:80], password=arg[:120], ok=int(anon), tactic="暴力破解密碼", **ctx)
            if anon:
                logged = True
                send("230 Login successful.")
            else:
                time.sleep(1)
                send("530 Login incorrect.")
                if tries >= 6:
                    return
        elif cmd == "QUIT":
            send("221 Goodbye.")
            return
        elif cmd == "SYST":
            send("215 UNIX Type: L8")
        elif not logged:
            send("530 Please login with USER and PASS.")
        else:
            pot.emit(kind="command", command=line[:1000], username=user, tactic="FTP 指令", **ctx)
            if cmd == "PWD":
                send('257 "/" is the current directory')
            elif cmd in ("LIST", "NLST", "RETR", "STOR"):
                send("425 Use PORT or PASV first.")
            elif cmd in ("PASV", "EPSV", "PORT"):
                send("500 Illegal PORT command.")
            else:
                send("502 Command not implemented.")


# ====================================================================== RDP
def _rdp(pot, c, ctx, t_end):
    c.settimeout(8)
    data = c.recv(2048)
    m = re.search(rb"Cookie: mstshash=([^\r\n]+)", data or b"")
    user = m.group(1).decode("utf-8", "replace")[:80] if m else ""
    pot.emit(kind="login" if user else "scan", username=user, command="RDP 連線要求（%d bytes）" % len(data or b""),
             tactic="遠端桌面暴力破解" if user else "掃描遠端桌面", **ctx)


# ====================================================================== MySQL
def _mysql(pot, c, ctx, t_end):
    tid = int.from_bytes(os.urandom(2), "little") + 100
    salt = bytes((x % 94) + 33 for x in os.urandom(20))
    p = (b"\x0a" + b"5.7.42-0ubuntu0.18.04.1-log\x00" + struct.pack("<I", tid) + salt[:8] + b"\x00" + struct.pack("<H", 0xF7FF)
         + bytes([33]) + struct.pack("<H", 2) + struct.pack("<H", 0x81FF) + bytes([21]) + b"\x00" * 10 + salt[8:] + b"\x00"
         + b"mysql_native_password\x00")
    c.sendall(len(p).to_bytes(3, "little") + b"\x00" + p)
    c.settimeout(10)
    h = c.recv(4)
    if len(h) < 4:
        return
    n, seq = int.from_bytes(h[:3], "little"), h[3]
    body = b""
    while len(body) < min(n, 8192):
        b = c.recv(n - len(body))
        if not b:
            break
        body += b
    user = body[32:].split(b"\x00", 1)[0].decode("utf-8", "replace")[:80] if len(body) > 32 else ""
    pot.emit(kind="login", username=user, password="（雜湊，看不到明文）", tactic="資料庫暴力破解",
             client="MySQL client", **ctx)
    msg = ("Access denied for user '%s'@'%s' (using password: YES)" % (user, ctx["src_ip"])).encode("utf-8")
    e = b"\xff" + struct.pack("<H", 1045) + b"#28000" + msg
    c.sendall(len(e).to_bytes(3, "little") + bytes([(seq + 1) & 255]) + e)


HANDLERS = dict(ssh=_ssh, telnet=_telnet, http=_http, ftp=_ftp, rdp=_rdp, mysql=_mysql)
