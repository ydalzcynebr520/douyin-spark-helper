"""APScheduler：周期自动检查。启动即运行一轮由 server 触发，此后按分钟级间隔自动检查运行。

不再使用固定时间点（global_daily_time / 每账号 daily_time）调度，改为每 N 分钟
自动运行一轮；每个账号内部有当天防重，重复触发会跳过当天已发送的好友。
"""

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from .config import get_int, get_setting
from .logbus import bus
from .runner import run_all

_sched = None


def init_scheduler():
    global _sched
    if _sched:
        return _sched
    _sched = BackgroundScheduler(daemon=True)
    _sched.start()
    refresh_jobs()
    return _sched


def refresh_jobs():
    """按当前设置重建周期自动检查任务（分钟级，不再依赖固定时间点）。"""
    if not _sched:
        return
    for job in [j for j in _sched.get_jobs() if j.id == "auto_check"]:
        try:
            _sched.remove_job(job.id)
        except Exception:
            pass
    if get_setting("scheduler_enabled", "1") != "1":
        bus.log("info", "周期自动检查已关闭")
        return
    minutes = max(1, get_int("check_interval_min", 60))
    _sched.add_job(
        run_all,
        IntervalTrigger(minutes=minutes),
        args=["自动检查"],
        id="auto_check",
        replace_existing=True,
        misfire_grace_time=600,
    )
    bus.log("info", f"周期自动检查已启用：每 {minutes} 分钟自动运行一轮")


def scheduler_info():
    if not _sched:
        return {"enabled": False, "jobs": 0, "next": None}
    enabled = get_setting("scheduler_enabled", "1") == "1"
    jobs = [j for j in _sched.get_jobs() if j.id == "auto_check"]
    nxt = min((j.next_run_time for j in jobs if j.next_run_time), default=None)
    return {
        "enabled": enabled,
        "jobs": len(jobs),
        "next": nxt.strftime("%Y-%m-%d %H:%M:%S") if nxt else None,
    }
