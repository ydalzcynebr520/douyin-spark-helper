"""FastAPI 应用装配：路由、静态资源、WebSocket 实时日志。"""

import asyncio
import json
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket
from fastapi.staticfiles import StaticFiles

from . import db
from .config import BASE_DIR, ensure_default_settings, get_setting
from .logbus import bus
from .routes import api as api_routes
from .routes import web as web_routes
from .scheduler import init_scheduler
from .runner import run_account


def _startup_runs():
    """启动即执行：先判断今天是否已启动过，再判断是否还有需要进行的
    账号/好友（启用+登录+服务未到期，且存在今天未发送的好友），
    有待办才自动运行一轮；当天已发送的好友由发送引擎自动跳过。
    全部结束后向全局收件人发送运行情况总结。"""
    # 1) 今天已启动过（有今天的启动补发运行记录）→ 不再重复整轮
    if db.has_run_today("启动自动补发"):
        bus.log("info", "今天已启动过，跳过本次启动自动补发")
        return
    # 2) 需要进行的账号：启用 + 已登录 + 服务未到期
    todo = [acc for acc in db.list_accounts(enabled_only=True)
            if acc["status"] == "logged_in" and not db.service_stopped(acc)]
    if not todo:
        bus.log("info", "启动检查：没有需要进行的账号，跳过")
        return
    # 3) 这些账号下是否还有今天未发送的好友
    if db.count_pending_friends([a["id"] for a in todo]) == 0:
        bus.log("info", "启动检查：所有好友今天均已发送，跳过")
        return
    run_ids = []

    def _worker(aid):
        try:
            rid = run_account(aid, "启动自动补发")
            if rid:
                run_ids.append(rid)
        except Exception as e:
            bus.log("error", f"启动自动补发异常：{e}", aid)

    threads = []
    for acc in todo:
        t = threading.Thread(target=_worker, args=(acc["id"],), daemon=True)
        t.start()
        threads.append(t)
    if threads:
        bus.log("info", f"启动自动补发已触发 {len(threads)} 个账号")

        def _finish_and_report():
            for t in threads:
                t.join()
            if run_ids and get_setting("report_enabled", "1") == "1":
                try:
                    from . import mailer
                    if mailer.smtp_ready() and mailer.has_global_recipients():
                        mailer.send_batch_report(list(run_ids))
                except Exception as e:
                    bus.log("error", f"启动总结邮件发送失败：{e}")

        threading.Thread(target=_finish_and_report, daemon=True).start()


@asynccontextmanager
async def _lifespan(app: FastAPI):
    db.init_db()
    ensure_default_settings()
    init_scheduler()
    _startup_runs()
    bus.log("info", "服务启动完成")
    yield


app = FastAPI(title="抖音续火花助手", lifespan=_lifespan)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
app.include_router(web_routes.router)
app.include_router(api_routes.router, prefix="/api")


@app.websocket("/ws/logs")
async def ws_logs(ws: WebSocket):
    await ws.accept()
    last = 0
    try:
        while True:
            await asyncio.sleep(0.6)
            entries, last = bus.recent(after_idx=last)
            if entries:
                await ws.send_text(json.dumps({"type": "logs", "logs": entries}, ensure_ascii=False))
    except Exception:
        pass
