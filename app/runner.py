"""执行引擎：账号级运行、并发控制、运行记录、单好友发送。"""

import json
import random
import threading
import time
import uuid

from . import db
from .config import get_int, get_setting
from .logbus import bus
from .douyin.sender import send_to_friend

_account_locks = {}
_lock_guard = threading.Lock()
_active_runs = set()
_run_ids = {}


def _lock_for(account_id):
    global _account_locks
    with _lock_guard:
        if account_id not in _account_locks:
            _account_locks[account_id] = threading.Lock()
        return _account_locks[account_id]


def acquire(account_id) -> bool:
    """非阻塞抢占账号操作锁；占用期间禁止其他操作使用同一 profile。"""
    return _lock_for(account_id).acquire(blocking=False)


def release(account_id):
    try:
        _lock_for(account_id).release()
    except RuntimeError:
        pass


def is_busy(account_id) -> bool:
    return _lock_for(account_id).locked()


def parse_templates(raw) -> list:
    """把消息模板配置解析为多条：支持 JSON 数组或每行一条；空则回退 ["🔥"]。"""
    raw = str(raw or "").strip()
    if not raw:
        return ["🔥"]
    try:
        j = json.loads(raw)
        if isinstance(j, list):
            tpls = [str(x).strip() for x in j if str(x).strip()]
            if tpls:
                return tpls
    except Exception:
        pass
    tpls = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    return tpls or ["🔥"]


def _message_for(account_id) -> str:
    """随机取一条发送消息：优先账号模板，否则全局；多条时随机选一条。

    调用方应针对每个好友分别调用本函数，保证每个好友的消息独立随机。
    """
    acc = db.get_account(account_id)
    raw = ""
    if acc and acc["message_template"].strip():
        raw = acc["message_template"].strip()
    else:
        raw = (get_setting("global_message_template", "🔥") or "🔥").strip() or "🔥"
    tpls = parse_templates(raw)
    return random.choice(tpls) if tpls else "🔥"


def record_send(run_id, account_id, fr, message, status, detail=""):
    """统一记录一次发送结果：写 send_logs；成功时更新好友最近发送日期。

    三处发送入口（定时/单发/批量）共用，保证日志与 last_sent_date 口径一致。
    """
    db.add_send_log(run_id, account_id, fr["id"], fr["name"], fr["type"], message, status,
                    "" if status == "success" else detail)
    if status == "success":
        db.update_friend(fr["id"], last_sent_date=db.today_str())


def run_account(account_id, reason="手动", send_report=True):
    """执行一个账号的续火花任务。返回 run_id；若已在执行返回 None。"""
    lock = _lock_for(account_id)
    if not lock.acquire(blocking=False):
        bus.log("warn", f"账号正在执行中，忽略本次触发（{reason}）", account_id)
        return None
    run_id = uuid.uuid4().hex[:12]
    db.create_run(run_id, account_id, reason)
    _active_runs.add(account_id)
    prev_row = db.get_account(account_id)
    prev = dict(prev_row) if prev_row else {}
    # 服务到期自动停止：不发送任何消息
    if db.service_stopped(prev):
        db.finish_run(run_id, "skipped",
                      {"total": 0, "success": 0, "skip": 0, "fail": 0,
                       "errors": [{"name": "*", "err": "服务已到期，自动停止"}]})
        db.update_account(account_id, status="logged_in",
                          status_msg=f"服务已到期（{prev.get('service_stop', '')}），自动停止",
                          last_run_at=db.now_iso(), last_run_status="stopped")
        bus.log("warn", f"服务已到期（停止日期 {prev.get('service_stop', '')}），自动停止本账号", account_id)
        _active_runs.discard(account_id)
        lock.release()
        return run_id
    db.update_account(account_id, status="running", status_msg=f"执行中：{reason}")
    bus.log("info", f"开始执行续火花（{reason}），run={run_id}", account_id)
    summary = {"total": 0, "success": 0, "skip": 0, "fail": 0, "errors": []}
    final_status = "failed"
    login_expired = False
    try:
        # 执行前自动同步一次好友/群聊列表（镜像同步，保留已有启用状态）
        try:
            from .douyin.friends import sync_friends
            bus.log("info", "执行前自动同步好友/群聊列表…", account_id)
            res = sync_friends(account_id)
            if res:
                bus.log("info",
                        f"列表同步完成：共 {res['total']} 个（新增 {res['added']}，更新 {res['updated']}）",
                        account_id)
        except Exception as e:
            bus.log("warn", f"自动同步列表异常：{e}，使用现有列表继续", account_id)
        friends = db.list_friends(account_id, only_enabled=True)
        if not friends:
            bus.log("warn", "没有启用的好友/群聊，本次跳过", account_id)
            final_status = "success"
        else:
            summary["total"] = len(friends)
            i_min = max(0, get_int("friend_interval_min", 5))
            i_max = max(i_min, get_int("friend_interval_max", 10))
            retries = max(0, get_int("retry_times", 2))
            for i, fr in enumerate(friends):
                if i > 0 and i_max > 0:
                    time.sleep(random.randint(i_min, i_max))
                tpl = _message_for(account_id)  # 每个好友独立随机选一条消息
                status, detail = "fail", "未知错误"
                for attempt in range(retries + 1):
                    status, detail = send_to_friend(account_id, dict(fr), tpl)
                    if status != "fail":
                        break
                    if attempt < retries:
                        bus.log("warn", f"发送失败（第{attempt + 1}次）：{detail}，重试中", account_id)
                        time.sleep(3)
                record_send(run_id, account_id, dict(fr), tpl, status, detail)
                if status == "success":
                    summary["success"] += 1
                elif status == "skip":
                    summary["skip"] += 1
                else:
                    summary["fail"] += 1
                    summary["errors"].append({"name": fr["name"], "err": detail})
                    if "登录态失效" in detail:
                        login_expired = True
                bus.log("info" if status != "fail" else "error",
                        f"[{fr['name']}] {status}：{detail or tpl}", account_id)
            final_status = ("success" if summary["fail"] == 0
                            else ("partial" if summary["success"] + summary["skip"] > 0 else "failed"))
    except Exception as e:
        bus.log("error", f"执行异常：{e}", account_id)
        summary["errors"].append({"name": "*", "err": str(e)})
        final_status = "failed"
    finally:
        db.finish_run(run_id, final_status, summary)
        # 累计续火花天数：当天首个成功执行的运行 +1
        try:
            if summary["success"] > 0 and (prev.get("last_run_at") or "")[:10] != db.today_str():
                db.update_account(account_id, streak_days=(prev.get("streak_days") or 0) + 1)
        except Exception:
            pass
        if login_expired:
            db.update_account(account_id, status="error", status_msg="登录态失效，请重新登录",
                              last_run_at=db.now_iso(), last_run_status=final_status)
        else:
            db.update_account(account_id, last_run_at=db.now_iso(), last_run_status=final_status,
                              status="logged_in", status_msg="")
        _active_runs.discard(account_id)
        lock.release()
    bus.log("info",
            f"执行结束：{final_status}（成功{summary['success']} 跳过{summary['skip']} 失败{summary['fail']}）",
            account_id)
    if send_report and get_setting("report_enabled", "1") == "1":
        try:
            from . import mailer
            acc = db.get_account(account_id)
            email = (acc["email"] or "").strip() if acc else ""
            # 账号未配置推送邮箱或 SMTP 未配置时静默跳过，避免每轮刷“发送失败”日志
            if email and mailer.smtp_ready():
                mailer.send_run_report(run_id, recipients=[email])
        except Exception as e:
            bus.log("error", f"报告邮件发送失败：{e}", account_id)
    return run_id


def run_all(reason="手动-全部"):
    """并发执行所有启用账号；每账号完成后按账号邮箱/全局收件人发单账号报告，
    全部结束后再向全局收件人发送运行情况总结。"""
    ids = [a["id"] for a in db.list_accounts(enabled_only=True)]
    if not ids:
        bus.log("warn", "没有启用账号，无法执行")
        return {"ok": False, "msg": "没有启用账号"}
    maxc = max(1, get_int("max_concurrent_accounts", 3))
    sem = threading.Semaphore(maxc)
    run_ids = []
    rlock = threading.Lock()

    def worker(aid):
        with sem:
            rid = run_account(aid, reason, send_report=True)
            if rid:
                with rlock:
                    run_ids.append(rid)

    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in ids]
    for t in threads:
        t.start()

    def _finish_and_report():
        for t in threads:
            t.join()
        if run_ids and get_setting("report_enabled", "1") == "1":
            try:
                from . import mailer
                if mailer.smtp_ready() and mailer.has_global_recipients():
                    mailer.send_batch_report(list(run_ids))
            except Exception as e:
                bus.log("error", f"批量报告邮件发送失败：{e}")

    threading.Thread(target=_finish_and_report, daemon=True).start()
    return {"ok": True, "msg": f"已启动 {len(ids)} 个账号执行"}


def send_single_friend(account_id, friend_id, force=False):
    """账号详情页"单发"：直接对该好友发送一次。force=True 时跳过当日已发检查直接发送。

    占用账号锁，避免并发占用同一 profile。
    """
    acc = db.get_account(account_id)
    fr = db.get_friend(friend_id)
    if not acc or not fr or fr["account_id"] != account_id:
        bus.log("warn", "单发失败：账号或好友不存在", account_id)
        return
    if not acquire(account_id):
        bus.log("warn", "账号正在执行其他操作，单发已跳过", account_id)
        return
    try:
        tpl = _message_for(account_id)
        bus.log("info",
                f"单发好友：{fr['name']}{'（直接发送，跳过全部检查：服务/启用/当日已发）' if force else ''}",
                account_id)
        status, detail = send_to_friend(account_id, dict(fr), tpl, force=force)
        record_send(f"s{int(time.time())}", account_id, dict(fr), tpl, status, detail)
        bus.log("info" if status != "fail" else "error",
                f"单发结果 [{fr['name']}]：{status} {'' if status == 'success' else detail}", account_id)
    finally:
        release(account_id)


def active_run_ids():
    return sorted(_active_runs)
