"""背景工作：分析空間、找重複檔、掃毒、解除安裝…這些要花時間的事放到背景執行緒，畫面每秒來問進度。

關閉程式時全部停止（使用者要求：關閉後停止所有執行）。
"""
import secrets
import threading
import time
import traceback

TASKS = {}
_lock = threading.Lock()


class Cancelled(Exception):
    pass


class Task:
    def __init__(self, kind, title, uid):
        self.id = secrets.token_hex(6)
        self.kind, self.title, self.uid = kind, title, uid
        self.status = "running"            # running、done、failed、cancelled
        self.progress = 0.0
        self.msg = ""
        self.result = None
        self.error = ""
        self.cancel = threading.Event()
        self.t0 = time.time()
        self.t1 = 0

    def step(self, progress=None, msg=None):
        """工作裡定期呼叫：更新進度，順便檢查是否按了取消。"""
        if self.cancel.is_set():
            raise Cancelled()
        if progress is not None:
            self.progress = max(0.0, min(1.0, float(progress)))
        if msg is not None:
            self.msg = str(msg)[:300]

    def out(self):
        return dict(id=self.id, kind=self.kind, title=self.title, status=self.status, progress=round(self.progress, 3),
                    msg=self.msg, result=self.result if self.status == "done" else None, error=self.error,
                    secs=round((self.t1 or time.time()) - self.t0, 1))


def start(kind, title, uid, fn, *args, **kw):
    """fn(task, *args) 的回傳值就是結果。"""
    t = Task(kind, title, uid)
    with _lock:
        # 只留最近 60 個
        old = sorted(TASKS.values(), key=lambda x: x.t0)[:-60]
        for o in old:
            if o.status != "running":
                TASKS.pop(o.id, None)
        TASKS[t.id] = t

    def run():
        try:
            t.result = fn(t, *args, **kw)
            t.status, t.progress = "done", 1.0
        except Cancelled:
            t.status = "cancelled"
        except Exception as e:
            from .core import BizError
            if not isinstance(e, (BizError, PermissionError, OSError, RuntimeError)):
                traceback.print_exc()
            t.status, t.error = "failed", str(e)
        finally:
            t.t1 = time.time()
    threading.Thread(target=run, daemon=True, name="task-" + kind).start()
    return t.id


def get(tid):
    t = TASKS.get(tid)
    return t.out() if t else None


def cancel(tid):
    t = TASKS.get(tid)
    if t:
        t.cancel.set()
    return bool(t)


def running(uid=None):
    return [t.out() for t in TASKS.values() if t.status == "running" and (uid is None or t.uid == uid)]


def stop_all():
    for t in list(TASKS.values()):
        t.cancel.set()
