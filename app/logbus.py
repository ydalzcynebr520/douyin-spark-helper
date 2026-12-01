"""运行日志总线：内存环形缓冲 + 分日文件 + WebSocket 轮询取数。"""

import threading
from datetime import datetime

from .config import LOGS_DIR


class LogBus:
    def __init__(self, max_entries: int = 3000):
        self._lock = threading.Lock()
        self._entries = []
        self._next_idx = 0
        self._max = max_entries
        self._file_handles = {}

    def log(self, level: str, msg: str, account=None):
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        entry = {"idx": self._next_idx, "ts": ts, "level": level, "account": account, "msg": msg}
        with self._lock:
            self._entries.append(entry)
            self._next_idx += 1
            if len(self._entries) > self._max:
                self._entries = self._entries[-self._max:]
        try:
            day = ts[:10]
            fh = self._file_handles.get(day)
            if fh is None:
                LOGS_DIR.mkdir(parents=True, exist_ok=True)
                fh = (LOGS_DIR / f"app-{day}.log").open("a", encoding="utf-8")
                self._file_handles[day] = fh
            tag = str(account) if account else "-"
            fh.write(f"[{ts}] [{level}] [{tag}] {msg}\n")
            fh.flush()
        except Exception:
            pass

    def recent(self, after_idx: int = 0, limit: int = 800):
        with self._lock:
            entries = [e for e in self._entries if e["idx"] > after_idx][-limit:]
            return entries, self._next_idx


bus = LogBus()
