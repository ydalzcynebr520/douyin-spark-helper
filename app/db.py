"""SQLite 数据访问层。"""

import json
import sqlite3
from contextlib import closing
from datetime import datetime

from .config import DB_PATH, ensure_dirs

_SCHEMA = """
CREATE TABLE IF NOT EXISTS admin (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    douyin_name TEXT DEFAULT '',
    douyin_id TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'unlinked',
    status_msg TEXT DEFAULT '',
    login_at TEXT,
    last_run_at TEXT,
    last_run_status TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    daily_time TEXT DEFAULT '',
    message_template TEXT DEFAULT '',
    service_enabled INTEGER NOT NULL DEFAULT 0,
    service_days INTEGER NOT NULL DEFAULT 0,
    service_start TEXT DEFAULT '',
    service_stop TEXT DEFAULT '',
    email TEXT DEFAULT '',
    streak_days INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS friends (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL,
    conv_key TEXT NOT NULL,
    douyin_id TEXT DEFAULT '',
    name TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'friend',
    avatar_url TEXT DEFAULT '',
    last_msg_at TEXT DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 0,
    last_sent_date TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(account_id, conv_key)
);
CREATE TABLE IF NOT EXISTS send_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    account_id INTEGER,
    friend_id INTEGER,
    friend_name TEXT,
    type TEXT,
    message TEXT,
    status TEXT,
    error TEXT,
    sent_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    account_id INTEGER,
    reason TEXT,
    started_at TEXT,
    finished_at TEXT,
    status TEXT,
    summary TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def _connect():
    ensure_dirs()
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    with closing(_connect()) as conn:
        conn.executescript(_SCHEMA)
        # 旧库迁移：accounts 增加抖音昵称/抖音号、服务天数等列
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(accounts)")}
        for col, ddl in (("douyin_name", "TEXT DEFAULT ''"),
                         ("douyin_id", "TEXT DEFAULT ''"),
                         ("service_enabled", "INTEGER NOT NULL DEFAULT 0"),
                         ("service_days", "INTEGER NOT NULL DEFAULT 0"),
                         ("service_start", "TEXT DEFAULT ''"),
                         ("service_stop", "TEXT DEFAULT ''"),
                         ("email", "TEXT DEFAULT ''"),
                         ("streak_days", "INTEGER NOT NULL DEFAULT 0")):
            if col not in cols:
                conn.execute(f"ALTER TABLE accounts ADD COLUMN {col} {ddl}")
        # 旧库迁移：friends 增加抖音号列（好友改名的稳定标识）
        fcols = {r["name"] for r in conn.execute("PRAGMA table_info(friends)")}
        if "douyin_id" not in fcols:
            conn.execute("ALTER TABLE friends ADD COLUMN douyin_id TEXT DEFAULT ''")
        conn.commit()


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def service_days_left(acc) -> int | None:
    """剩余服务天数：不限返回 None；已到期返回 0；否则返回剩余天数。"""
    if not acc:
        return None
    acc = dict(acc)  # 兼容 sqlite3.Row（无 .get 方法）
    if not acc.get("service_enabled"):
        return None
    stop = (acc.get("service_stop") or "").strip()
    if not stop:
        return None
    try:
        d = (datetime.strptime(stop, "%Y-%m-%d").date()
             - datetime.now().date()).days
    except Exception:
        return None
    return max(0, d)


def service_stopped(acc) -> bool:
    """服务是否已到期（启用自动停止且停止日期早于今天）。"""
    left = service_days_left(acc)
    return left is not None and left <= 0


def account_label(acc) -> str:
    """账号展示名：登录后显示"昵称（抖音号）"；未登录不显示账号 ID。"""
    if not acc:
        return "未知账号"
    acc = dict(acc)
    if acc.get("douyin_name") or acc.get("douyin_id"):
        return f"{acc.get('douyin_name') or '?'}（{acc.get('douyin_id') or '未识别'}）"
    return "未登录"


def query(sql: str, params=()):
    with closing(_connect()) as conn:
        return conn.execute(sql, params).fetchall()


def query_one(sql: str, params=()):
    with closing(_connect()) as conn:
        return conn.execute(sql, params).fetchone()


def execute(sql: str, params=()):
    with closing(_connect()) as conn:
        conn.execute(sql, params)
        conn.commit()


# ---------------- admin ----------------

def admin_exists() -> bool:
    row = query_one("SELECT 1 FROM admin LIMIT 1")
    return row is not None


def create_admin(username: str, password_hash: str):
    execute("INSERT INTO admin(username, password_hash, created_at) VALUES(?,?,?)",
            (username, password_hash, now_iso()))


def get_admin(username: str):
    return query_one("SELECT * FROM admin WHERE username=?", (username,))


# ---------------- accounts ----------------

_ACCOUNT_FIELDS = {"name", "douyin_name", "douyin_id", "status", "status_msg", "login_at",
                   "last_run_at", "last_run_status", "enabled", "daily_time", "message_template",
                   "service_enabled", "service_days", "service_start", "service_stop",
                   "email", "streak_days"}


def add_account(name: str) -> int:
    with closing(_connect()) as conn:
        cur = conn.execute("INSERT INTO accounts(name, created_at) VALUES(?,?)", (name, now_iso()))
        conn.commit()
        return cur.lastrowid


def list_accounts(enabled_only: bool = False):
    sql = "SELECT * FROM accounts"
    if enabled_only:
        sql += " WHERE enabled=1"
    sql += " ORDER BY id"
    return query(sql)


def get_account(account_id: int):
    return query_one("SELECT * FROM accounts WHERE id=?", (account_id,))


def get_account_by_douyin_id(douyin_id: str):
    """按抖音号查账号（账号详情页 URL 用抖音号）。"""
    douyin_id = (douyin_id or "").strip()
    if not douyin_id:
        return None
    return query_one("SELECT * FROM accounts WHERE douyin_id=?", (douyin_id,))


def update_account(account_id: int, **fields):
    sets, vals = [], []
    for k, v in fields.items():
        if k in _ACCOUNT_FIELDS:
            sets.append(f"{k}=?")
            vals.append(v)
    if not sets:
        return
    vals.append(account_id)
    execute(f"UPDATE accounts SET {', '.join(sets)} WHERE id=?", vals)


def delete_account(account_id: int):
    with closing(_connect()) as conn:
        conn.execute("DELETE FROM accounts WHERE id=?", (account_id,))
        conn.execute("DELETE FROM friends WHERE account_id=?", (account_id,))
        conn.commit()


# ---------------- friends ----------------

def upsert_friends(account_id: int, items: list) -> tuple:
    """items: list[dict] 含 conv_key/name/type/avatar_url/last_msg_at/douyin_id。返回 (新增, 更新)。

    匹配键：优先抖音号 douyin_id（好友改名后昵称变化、抖音号不变，仍能匹配原行），
    未抓到抖音号时回退 conv_key；命中行同步更新 conv_key，保证改名后旧行键一致。
    """
    added = updated = 0
    with closing(_connect()) as conn:
        for it in items:
            dy = (it.get("douyin_id") or "").strip()
            ck = it["conv_key"]
            row = None
            if dy:
                row = conn.execute(
                    "SELECT id, douyin_id FROM friends WHERE account_id=? AND douyin_id=?",
                    (account_id, dy)).fetchone()
            if row is None:
                row = conn.execute(
                    "SELECT id, douyin_id FROM friends WHERE account_id=? AND conv_key=?",
                    (account_id, ck)).fetchone()
            if row:
                # 本次抓号失败（dy 为空）时保留旧抖音号，避免丢失稳定标识
                dy_final = dy or (row["douyin_id"] or "")
                conn.execute(
                    "UPDATE friends SET name=?, type=?, avatar_url=?, last_msg_at=?, "
                    "conv_key=?, douyin_id=? WHERE id=?",
                    (it["name"], it["type"], it.get("avatar_url", ""), it.get("last_msg_at", ""),
                     ck, dy_final, row["id"]))
                updated += 1
            else:
                conn.execute(
                    "INSERT INTO friends(account_id, conv_key, douyin_id, name, type, "
                    "avatar_url, last_msg_at, created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (account_id, ck, dy, it["name"], it["type"],
                     it.get("avatar_url", ""), it.get("last_msg_at", ""), now_iso()))
                added += 1
        conn.commit()
    return added, updated


def replace_friends(account_id: int, items: list, min_keep_ratio: float = 0.5) -> tuple:
    """镜像式同步：upsert 本次扫描的会话，并删除本账号下本次未扫到的旧行。

    保留判断：行有抖音号时按抖音号（改名后仍稳定），否则按 conv_key；
    只有本次扫描条数 >= 原条数 * min_keep_ratio 时才清理，避免页面未加载完误删。
    返回 (新增, 更新)。
    """
    added, updated = upsert_friends(account_id, items)
    if not items:
        return added, updated
    prev = count_friends(account_id) - added  # 同步前的旧行数（upsert 后需扣除本次新增）
    if len(items) < prev * min_keep_ratio:
        return added, updated
    keep_dy = {it.get("douyin_id", "").strip() for it in items if it.get("douyin_id", "").strip()}
    keep_ck = {it["conv_key"] for it in items}
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT id, douyin_id, conv_key FROM friends WHERE account_id=?",
            (account_id,)).fetchall()
        # 双重匹配：抖音号命中或会话键命中都保留。抖音号抓取部分失败时，
        # 旧行仍可凭 conv_key 保留，不会把已勾选的启用状态/最近发送日期误删。
        drop = [r["id"] for r in rows
                if not (((r["douyin_id"] or "") and r["douyin_id"] in keep_dy)
                        or (r["conv_key"] in keep_ck))]
        if drop:
            marks = ",".join("?" * len(drop))
            conn.execute(f"DELETE FROM friends WHERE id IN ({marks})", drop)
        conn.commit()
    return added, updated


def list_friends(account_id: int, only_enabled: bool = False):
    sql = "SELECT * FROM friends WHERE account_id=?"
    if only_enabled:
        sql += " AND enabled=1"
    sql += " ORDER BY id"
    return query(sql, (account_id,))


def get_friend(friend_id: int):
    return query_one("SELECT * FROM friends WHERE id=?", (friend_id,))


def update_friend(friend_id: int, **fields):
    allowed = {"name", "type", "enabled", "last_sent_date", "last_msg_at", "douyin_id"}
    sets, vals = [], []
    for k, v in fields.items():
        if k in allowed:
            sets.append(f"{k}=?")
            vals.append(v)
    if not sets:
        return
    vals.append(friend_id)
    execute(f"UPDATE friends SET {', '.join(sets)} WHERE id=?", vals)


def delete_friend(friend_id: int):
    execute("DELETE FROM friends WHERE id=?", (friend_id,))


def count_friends(account_id: int) -> int:
    row = query_one("SELECT COUNT(*) AS c FROM friends WHERE account_id=?", (account_id,))
    return row["c"] if row else 0


def has_run_today(reason_prefix: str) -> bool:
    """今天是否已存在指定原因前缀的运行记录（如"启动自动补发"）。"""
    row = query_one(
        "SELECT COUNT(*) AS c FROM runs WHERE reason LIKE ? AND started_at LIKE ?",
        (f"{reason_prefix}%", f"{today_str()}%"))
    return bool(row and row["c"] > 0)


def count_pending_friends(account_ids: list) -> int:
    """统计这些账号下今天尚未发送的启用好友数（last_sent_date 为空或非今天均算待发）。"""
    if not account_ids:
        return 0
    marks = ",".join("?" * len(account_ids))
    row = query_one(
        f"SELECT COUNT(*) AS c FROM friends WHERE account_id IN ({marks}) AND enabled=1 "
        "AND (last_sent_date IS NULL OR last_sent_date != ?)",
        [*account_ids, today_str()])
    return row["c"] if row else 0


# ---------------- send_logs ----------------

def add_send_log(run_id, account_id, friend_id, friend_name, typ, message, status, error=""):
    execute(
        "INSERT INTO send_logs(run_id, account_id, friend_id, friend_name, type, message, status, error, sent_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (run_id, account_id, friend_id, friend_name, typ, message, status, error, now_iso()))


def list_send_logs(run_id=None, account_id=None, date=None, status=None, limit=200, offset=0):
    where, vals = [], []
    if run_id:
        where.append("run_id=?"); vals.append(run_id)
    if account_id:
        where.append("account_id=?"); vals.append(account_id)
    if date:
        where.append("substr(sent_at,1,10)=?"); vals.append(date)
    if status:
        where.append("status=?"); vals.append(status)
    w = ("WHERE " + " AND ".join(where)) if where else ""
    total = query_one(f"SELECT COUNT(*) AS c FROM send_logs {w}", vals)["c"]
    rows = query(f"SELECT * FROM send_logs {w} ORDER BY id DESC LIMIT ? OFFSET ?", vals + [limit, offset])
    return rows, total


def today_sent_counts() -> dict:
    d = today_str()
    rows = query(
        "SELECT account_id, COUNT(*) AS c FROM send_logs "
        "WHERE status='success' AND substr(sent_at,1,10)=? GROUP BY account_id", (d,))
    return {r["account_id"]: r["c"] for r in rows}


def send_summary_by_account(date=None):
    if date is None:
        date = today_str()
    return query(
        "SELECT account_id, "
        "SUM(CASE WHEN status='success' THEN 1 ELSE 0 END) AS success, "
        "SUM(CASE WHEN status='skip' THEN 1 ELSE 0 END) AS skip, "
        "SUM(CASE WHEN status='fail' THEN 1 ELSE 0 END) AS fail "
        "FROM send_logs WHERE substr(sent_at,1,10)=? GROUP BY account_id", (date,))


# ---------------- runs ----------------

def create_run(run_id: str, account_id, reason: str):
    execute("INSERT INTO runs(id, account_id, reason, started_at, status) VALUES(?,?,?,?,?)",
            (run_id, account_id, reason, now_iso(), "running"))


def finish_run(run_id: str, status: str, summary=None):
    execute("UPDATE runs SET finished_at=?, status=?, summary=? WHERE id=?",
            (now_iso(), status, json.dumps(summary, ensure_ascii=False) if summary else None, run_id))


def get_run(run_id: str):
    return query_one("SELECT * FROM runs WHERE id=?", (run_id,))


def list_runs(limit: int = 20):
    return query("SELECT * FROM runs ORDER BY started_at DESC LIMIT ?", (limit,))


# ---------------- settings ----------------

def get_setting(key: str):
    row = query_one("SELECT value FROM settings WHERE key=?", (key,))
    return row["value"] if row else None


def set_setting(key: str, value):
    execute("INSERT INTO settings(key, value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


def all_settings() -> dict:
    return {r["key"]: r["value"] for r in query("SELECT key, value FROM settings")}
