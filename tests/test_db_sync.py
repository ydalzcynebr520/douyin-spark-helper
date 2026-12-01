"""离线数据层测试：验证镜像同步在“抖音号抓取失败”时不会误删已启用好友。"""

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import db

tmp = Path(tempfile.mkdtemp(prefix="xuhuohua-db-test-"))
db.DB_PATH = tmp / "douyin.db"
db.init_db()

aid = db.add_account("tester")
base = [
    {"conv_key": "c1", "douyin_id": "d1", "name": "好友A", "type": "friend",
     "avatar_url": "", "last_msg_at": "12:00"},
    {"conv_key": "c2", "douyin_id": "d2", "name": "好友B", "type": "friend",
     "avatar_url": "", "last_msg_at": "11:00"},
]
print("initial:", db.replace_friends(aid, base))
friends = {f["name"]: f for f in db.list_friends(aid)}
for name in ("好友A", "好友B"):
    db.update_friend(friends[name]["id"], enabled=1, last_sent_date="2026-12-01")

# 第二次同步：好友A 的抖音号抓取失败（douyin_id 为空），但 conv_key 不变
scan = [
    {"conv_key": "c1", "douyin_id": "", "name": "好友A改", "type": "friend",
     "avatar_url": "", "last_msg_at": "12:30"},
    {"conv_key": "c2", "douyin_id": "d2", "name": "好友B", "type": "friend",
     "avatar_url": "", "last_msg_at": "11:30"},
    {"conv_key": "c3", "douyin_id": "d3", "name": "好友C", "type": "friend",
     "avatar_url": "", "last_msg_at": "10:00"},
]
print("second:", db.replace_friends(aid, scan))
rows = {f["name"]: f for f in db.list_friends(aid)}
assert "好友A改" in rows and rows["好友A改"]["enabled"] == 1, rows
assert rows["好友A改"]["last_sent_date"] == "2026-12-01"
assert rows["好友A改"]["douyin_id"] == "d1", rows  # 本次抓号失败应保留旧抖音号
assert "好友B" in rows and rows["好友B"]["enabled"] == 1
assert "好友C" in rows
print("after second:", [(r["name"], r["enabled"], r["last_sent_date"]) for r in db.list_friends(aid)])

# 第三次同步只扫到 1 个（少于旧行数 50%），应触发保护、不删除其余行
print("third:", db.replace_friends(aid, [scan[0]]))
print("after third:", [(r["name"], r["enabled"]) for r in db.list_friends(aid)])
assert len(db.list_friends(aid)) == 3

print("DB SYNC TEST OK")
shutil.rmtree(tmp, ignore_errors=True)
