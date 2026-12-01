"""REST API 路由。"""

import csv
import io
import shutil
import threading
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from .. import auth, db, mailer
from ..config import all_settings, get_secret_key, get_setting, set_setting
from ..douyin.browser import account_profile_root
from ..douyin.friends import sync_friends
from ..douyin.login import start_login
from ..logbus import bus
from ..runner import (acquire as runner_acquire, release as runner_release,
                      active_run_ids, record_send, run_account, run_all,
                      send_single_friend, _message_for)
from ..douyin.sender import send_to_friend
from ..scheduler import refresh_jobs, scheduler_info
from ..security import obfuscate

router = APIRouter()
_START_TS = time.time()


def _need_auth(request: Request):
    if not auth.current_user(request):
        return JSONResponse({"ok": False, "msg": "未登录"}, status_code=401)
    return None


# ---------- 管理员 ----------

class SetupBody(BaseModel):
    username: str
    password: str
    confirm: str


@router.post("/setup")
def setup(body: SetupBody):
    if auth.admin_exists():
        return {"ok": False, "msg": "管理员已存在"}
    if len(body.username.strip()) < 2 or len(body.password) < 6:
        return {"ok": False, "msg": "用户名至少 2 位，密码至少 6 位"}
    if body.password != body.confirm:
        return {"ok": False, "msg": "两次密码不一致"}
    auth.create_admin(body.username.strip(), body.password)
    bus.log("info", "管理员账号已创建")
    return {"ok": True}


class LoginBody(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginBody):
    if not auth.verify_login(body.username.strip(), body.password):
        return {"ok": False, "msg": "用户名或密码错误"}
    resp = JSONResponse({"ok": True})
    resp.set_cookie(auth.COOKIE_NAME, auth.make_token(body.username.strip()),
                    max_age=auth.MAX_AGE, httponly=True, samesite="lax")
    bus.log("info", f"管理员登录：{body.username.strip()}")
    return resp


@router.post("/logout")
def logout():
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(auth.COOKIE_NAME)
    return resp


# ---------- 状态 ----------

@router.get("/status")
def status(request: Request):
    e = _need_auth(request)
    if e:
        return e
    today = db.today_sent_counts()
    accounts = []
    for a in db.list_accounts():
        d = dict(a)
        d["today_sent"] = today.get(a["id"], 0)
        accounts.append(d)
    return {
        "ok": True,
        "uptime_sec": int(time.time() - _START_TS),
        "active_runs": active_run_ids(),
        "scheduler": scheduler_info(),
        "accounts": accounts,
        "recent_runs": [dict(r) for r in db.list_runs(10)],
        "globals": {k: get_setting(k) for k in
                    ("check_interval_min", "global_message_template", "scheduler_enabled", "max_concurrent_accounts")},
    }


@router.get("/logs")
def logs(request: Request, after: int = 0):
    e = _need_auth(request)
    if e:
        return e
    entries, nxt = bus.recent(after_idx=after)
    return {"ok": True, "logs": entries, "next": nxt}


# ---------- 账号 ----------

class AccountCreate(BaseModel):
    name: str = ""


@router.post("/accounts")
def add_account(body: AccountCreate, request: Request):
    e = _need_auth(request)
    if e:
        return e
    aid = db.add_account((body.name or "").strip() or "账号")
    if not (body.name or "").strip():
        db.update_account(aid, name=f"账号{aid}")
    refresh_jobs()
    bus.log("info", f"新增账号：账号{aid}", aid)
    acc = db.get_account(aid)
    return {"ok": True, "id": aid, "douyin_id": (acc["douyin_id"] if acc else "") or ""}


class BatchAccountsBody(BaseModel):
    count: int = 1


@router.post("/accounts/batch")
def add_accounts_batch(body: BatchAccountsBody, request: Request):
    """批量添加多个账号（一次创建 count 个占位账号，登录后自动填充昵称/抖音号）。"""
    e = _need_auth(request)
    if e:
        return e
    count = max(1, min(body.count or 1, 50))
    ids = []
    for _ in range(count):
        aid = db.add_account("账号")
        db.update_account(aid, name=f"账号{aid}")
        ids.append(aid)
    refresh_jobs()
    bus.log("info", f"批量添加 {len(ids)} 个账号")
    return {"ok": True, "ids": ids, "msg": f"已批量添加 {len(ids)} 个账号"}


@router.delete("/accounts/{aid}")
def del_account(aid: int, request: Request):
    e = _need_auth(request)
    if e:
        return e
    acc = db.get_account(aid)
    if not acc:
        return {"ok": False, "msg": "账号不存在"}
    prof = account_profile_root(aid) / "profile"
    if prof.exists():
        shutil.rmtree(prof, ignore_errors=True)
    db.delete_account(aid)
    refresh_jobs()
    bus.log("info", f"删除账号：{acc['douyin_name'] or acc['name']}")
    return {"ok": True}


class AccountPatch(BaseModel):
    name: str | None = None
    enabled: int | None = None
    daily_time: str | None = None
    message_template: str | None = None
    service_enabled: int | None = None
    service_days: int | None = None
    service_start: str | None = None
    service_stop: str | None = None
    email: str | None = None


@router.patch("/accounts/{aid}")
def patch_account(aid: int, body: AccountPatch, request: Request):
    e = _need_auth(request)
    if e:
        return e
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    acc_row = db.get_account(aid)
    if not acc_row:
        return {"ok": False, "msg": "账号不存在"}
    acc = dict(acc_row)  # sqlite3.Row 无 .get
    # 直接设置到期时间：自动启用、补开始日期、重算服务天数（自动更新到期时间联动）
    if upd.get("service_stop"):
        upd["service_enabled"] = 1
        if acc and not (acc.get("service_start") or ""):
            upd["service_start"] = db.today_str()
        start = upd.get("service_start") or (acc or {}).get("service_start") or db.today_str()
        try:
            d = (datetime.strptime(upd["service_stop"], "%Y-%m-%d").date()
                 - datetime.strptime(start, "%Y-%m-%d").date()).days
            if d >= 0 and "service_days" not in upd:
                upd["service_days"] = d
        except Exception:
            pass
    if "service_enabled" in upd and upd["service_enabled"]:
        if acc and not (acc.get("service_start") or ""):
            upd["service_start"] = db.today_str()
        if acc and not (acc.get("service_stop") or "") and not upd.get("service_stop"):
            days = upd.get("service_days") or acc.get("service_days") or 0
            if days > 0:
                upd["service_stop"] = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
    if "service_days" in upd and upd["service_days"]:
        if acc and (acc.get("service_start") or "") and not upd.get("service_stop"):
            upd["service_stop"] = (datetime.strptime(acc["service_start"], "%Y-%m-%d")
                                   + timedelta(days=upd["service_days"])).strftime("%Y-%m-%d")
    if upd:
        db.update_account(aid, **upd)
        refresh_jobs()
    return {"ok": True}


class RenewBody(BaseModel):
    days: int = 1


@router.post("/accounts/{aid}/renew")
def acc_renew(aid: int, body: RenewBody, request: Request):
    """续天数：在停止日期上追加 days 天；未启用自动停止则启用并从今天起算。"""
    e = _need_auth(request)
    if e:
        return e
    acc_row = db.get_account(aid)
    if not acc_row:
        return {"ok": False, "msg": "账号不存在"}
    acc = dict(acc_row)  # sqlite3.Row 无 .get
    days = max(1, body.days)
    today = db.today_str()
    if acc.get("service_enabled") and (acc.get("service_stop") or ""):
        stop = datetime.strptime(acc["service_stop"], "%Y-%m-%d").date()
        if stop < datetime.now().date():
            stop = datetime.now().date()
        new_stop = (stop + timedelta(days=days)).strftime("%Y-%m-%d")
        db.update_account(aid, service_stop=new_stop, service_enabled=1,
                          service_start=acc.get("service_start") or today)
    else:
        new_stop = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
        db.update_account(aid, service_enabled=1, service_days=days,
                          service_start=today, service_stop=new_stop)
    refresh_jobs()
    bus.log("info", f"续天数 +{days}，停止日期更新为 {new_stop}", aid)
    return {"ok": True, "msg": f"已续 {days} 天，服务至 {new_stop}"}


@router.post("/accounts/{aid}/login")
def acc_login(aid: int, request: Request):
    e = _need_auth(request)
    if e:
        return e
    if not db.get_account(aid):
        return {"ok": False, "msg": "账号不存在"}
    ok = start_login(aid)
    return {"ok": ok,
            "msg": "已弹出登录窗口，请在窗口完成扫码/验证码登录" if ok else "账号正忙，请稍后再试"}


@router.post("/accounts/{aid}/logout")
def acc_logout(aid: int, request: Request):
    e = _need_auth(request)
    if e:
        return e
    prof = account_profile_root(aid) / "profile"
    if prof.exists():
        shutil.rmtree(prof, ignore_errors=True)
    db.update_account(aid, status="unlinked", status_msg="已退出登录", login_at=None)
    bus.log("info", f"已清除账号登录态：{aid}", aid)
    return {"ok": True}


@router.post("/accounts/{aid}/sync-friends")
def acc_sync(aid: int, request: Request):
    e = _need_auth(request)
    if e:
        return e
    if not db.get_account(aid):
        return {"ok": False, "msg": "账号不存在"}
    threading.Thread(target=_sync_worker, args=(aid,), daemon=True).start()
    return {"ok": True, "msg": "开始同步好友列表，请稍后在账号详情页刷新"}


def _sync_worker(aid):
    if not runner_acquire(aid):
        bus.log("warn", "账号正在执行其他操作，同步已跳过", aid)
        return
    try:
        res = sync_friends(aid)
        if res:
            bus.log("info",
                    f"同步结果：新增 {res['added']}，更新 {res['updated']}，共 {res['total']}", aid)
    except Exception as ex:
        bus.log("error", f"同步好友异常：{ex}", aid)
    finally:
        runner_release(aid)


@router.post("/accounts/{aid}/run")
def acc_run(aid: int, request: Request):
    e = _need_auth(request)
    if e:
        return e
    threading.Thread(target=run_account, args=(aid, "手动-单账号"), daemon=True).start()
    return {"ok": True, "msg": "已开始执行"}


@router.post("/accounts/{aid}/run-friend/{fid}")
def acc_run_friend(aid: int, fid: int, request: Request, force: int = 0):
    e = _need_auth(request)
    if e:
        return e
    threading.Thread(target=send_single_friend, args=(aid, fid, bool(force)), daemon=True).start()
    return {"ok": True, "msg": "已开始为该好友发送"}


class BatchFriendsBody(BaseModel):
    action: str  # enable | disable | send | force
    ids: list = []


def _batch_send_worker(aid, ids, force):
    """批量发送：整批持有账号锁，顺序发送选中的好友。"""
    if not runner_acquire(aid):
        bus.log("warn", "账号正忙，批量发送已跳过", aid)
        return
    try:
        for fid in ids:
            fr = db.get_friend(fid)
            if not fr or fr["account_id"] != aid:
                continue
            tpl = _message_for(aid)
            bus.log("info",
                    f"批量发送：{fr['name']}{'（直接发送，跳过全部检查：服务/启用/当日已发）' if force else ''}",
                    aid)
            status, detail = send_to_friend(aid, dict(fr), tpl, force=force)
            record_send(f"b{int(time.time())}", aid, dict(fr), tpl, status, detail)
            bus.log("info" if status != "fail" else "error",
                    f"批量[{fr['name']}] {status}：{detail or tpl}", aid)
    finally:
        runner_release(aid)


@router.post("/accounts/{aid}/friends/batch")
def acc_friends_batch(aid: int, body: BatchFriendsBody, request: Request):
    e = _need_auth(request)
    if e:
        return e
    ids = []
    for fid in body.ids or []:
        fr = db.get_friend(fid)
        if fr and fr["account_id"] == aid:
            ids.append(fid)
    if body.action in ("enable", "disable"):
        val = 1 if body.action == "enable" else 0
        for fid in ids:
            db.update_friend(fid, enabled=val)
        return {"ok": True, "msg": f"已{'启用' if val else '禁用'} {len(ids)} 个好友"}
    if body.action in ("send", "force"):
        force = body.action == "force"
        threading.Thread(target=_batch_send_worker, args=(aid, ids, force), daemon=True).start()
        return {"ok": True, "msg": f"已开始批量{'直接' if force else ''}发送 {len(ids)} 个好友"}
    return {"ok": False, "msg": "未知操作"}


# ---------- 好友 ----------

@router.get("/accounts/{aid}/friends")
def friends_list(aid: int, request: Request):
    e = _need_auth(request)
    if e:
        return e
    return {"ok": True, "friends": [dict(f) for f in db.list_friends(aid)]}


class FriendPatch(BaseModel):
    enabled: int | None = None
    last_sent_date: str | None = None


@router.patch("/friends/{fid}")
def patch_friend(fid: int, body: FriendPatch, request: Request):
    e = _need_auth(request)
    if e:
        return e
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if upd:
        db.update_friend(fid, **upd)
    return {"ok": True}


@router.delete("/friends/{fid}")
def del_friend(fid: int, request: Request):
    e = _need_auth(request)
    if e:
        return e
    db.delete_friend(fid)
    return {"ok": True}


# ---------- 发送明细 ----------

@router.get("/sends")
def sends(request: Request, account_id: int = 0, date: str = "", status: str = "",
          page: int = 1, page_size: int = 50):
    e = _need_auth(request)
    if e:
        return e
    rows, total = db.list_send_logs(
        account_id=account_id or None, date=date or None, status=status or None,
        limit=min(page_size, 200), offset=max(0, page - 1) * min(page_size, 200))
    accts = {a["id"]: db.account_label(a) for a in db.list_accounts()}
    return {"ok": True,
            "rows": [dict(r) for r in rows],
            "total": total,
            "page": page,
            "summary": [dict(r) for r in db.send_summary_by_account(date or None)],
            "accounts": accts}


@router.get("/sends/export.csv")
def sends_csv(request: Request, account_id: int = 0, date: str = "", status: str = ""):
    e = _need_auth(request)
    if e:
        return e
    rows, _ = db.list_send_logs(
        account_id=account_id or None, date=date or None, status=status or None,
        limit=100000, offset=0)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["时间", "账号", "好友", "类型", "状态", "内容", "错误"])
    accts = {a["id"]: db.account_label(a) for a in db.list_accounts()}
    for r in rows:
        w.writerow([r["sent_at"], accts.get(r["account_id"], r["account_id"]),
                    r["friend_name"], r["type"], r["status"], r["message"], r["error"]])
    data = "\ufeff" + buf.getvalue()
    return StreamingResponse(io.BytesIO(data.encode("utf-8")), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": "attachment; filename=sends.csv"})


# ---------- 设置 ----------

@router.get("/settings")
def get_settings(request: Request):
    e = _need_auth(request)
    if e:
        return e
    s = all_settings()
    s["smtp_password"] = "******" if s.get("smtp_password") else ""
    return {"ok": True, "settings": s}


class SettingsBody(BaseModel):
    web_port: int | None = None
    scheduler_enabled: int | None = None
    check_interval_min: int | None = None
    global_message_template: str | None = None
    friend_interval_min: int | None = None
    friend_interval_max: int | None = None
    max_concurrent_accounts: int | None = None
    retry_times: int | None = None
    load_more_rounds: int | None = None
    headless: int | None = None
    skip_if_sent_today: int | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_ssl: int | None = None
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from_name: str | None = None
    report_enabled: int | None = None
    report_recipients: str | None = None
    user_agent: str | None = None
    proxy: str | None = None


@router.put("/settings")
def put_settings(body: SettingsBody, request: Request):
    e = _need_auth(request)
    if e:
        return e
    for k, v in body.model_dump().items():
        if v is None:
            continue
        if k == "smtp_password":
            if v and v != "******":
                set_setting(k, obfuscate(v, get_secret_key()))
            continue
        set_setting(k, v)
    refresh_jobs()
    return {"ok": True, "msg": "已保存（Web 端口修改需重启服务生效）"}


@router.post("/test-email")
def test_email(request: Request):
    e = _need_auth(request)
    if e:
        return e
    try:
        mailer.send_test()
        return {"ok": True, "msg": "测试邮件已发送，请查收"}
    except Exception as ex:
        return {"ok": False, "msg": f"发送失败：{ex}"}


# ---------- 全局执行 ----------

@router.post("/run-all")
def run_all_api(request: Request):
    e = _need_auth(request)
    if e:
        return e
    res = run_all("手动-全部")
    return {"ok": res["ok"], "msg": res["msg"]}
