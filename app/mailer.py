"""SMTP 邮件报告（QQ 邮箱 smtp.qq.com:465 SSL，授权码登录）。"""

import json
import smtplib
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr

from . import db
from .config import get_secret_key, get_setting
from .logbus import bus
from .security import deobfuscate


def _smtp_cfg():
    return {
        "host": get_setting("smtp_host", "smtp.qq.com") or "smtp.qq.com",
        "port": int(get_setting("smtp_port", "465") or 465),
        "ssl": get_setting("smtp_ssl", "1") == "1",
        "user": get_setting("smtp_user", ""),
        "password": deobfuscate(get_setting("smtp_password", ""), get_secret_key()),
        "from_name": get_setting("smtp_from_name", "抖音续火花助手"),
        "recipients": [x.strip() for x in
                       get_setting("report_recipients", "").replace("；", ";").split(";") if x.strip()],
    }


def smtp_ready() -> bool:
    """发件账号是否已配置；未配置时调用方应静默跳过报告，避免每轮都刷错误日志。"""
    cfg = _smtp_cfg()
    return bool(cfg["user"] and cfg["password"])


def has_global_recipients() -> bool:
    return bool(_smtp_cfg()["recipients"])


def _send_mail(subject: str, html: str, text: str, recipients: list | None = None):
    cfg = _smtp_cfg()
    to = recipients if recipients else cfg["recipients"]
    if not cfg["user"] or not cfg["password"] or not to:
        raise RuntimeError("SMTP 配置不完整（发件邮箱/授权码/收件人）")
    msg = MIMEMultipart("alternative")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = formataddr((str(Header(cfg["from_name"], "utf-8")), cfg["user"]))
    msg["To"] = ", ".join(to)
    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))
    if cfg["ssl"]:
        s = smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=30)
    else:
        s = smtplib.SMTP(cfg["host"], cfg["port"], timeout=30)
        s.starttls()
    try:
        s.login(cfg["user"], cfg["password"])
        s.sendmail(cfg["user"], to, msg.as_string())
    finally:
        try:
            s.quit()
        except Exception:
            pass


def _acc_name(account_id):
    acc = db.get_account(account_id) if account_id else None
    return db.account_label(acc) if acc else "未知账号"


def _status_cn(st):
    return {"success": "成功", "skip": "跳过", "fail": "失败", "partial": "部分完成",
            "skipped": "未执行", "failed": "错误", "friend": "好友", "group": "群聊"}.get(st, st)


def _status_color(st):
    return {"success": "#16a34a", "skip": "#9ca3af", "fail": "#dc2626",
            "partial": "#d97706", "skipped": "#6b7280", "failed": "#dc2626",
            "friend": "#1a73e8", "group": "#7c3aed"}.get(st, "#374151")


def _badge(text, color):
    return (f"<span style='display:inline-block;padding:1px 10px;border-radius:10px;"
            f"font-size:12px;line-height:18px;color:#fff;background:{color}'>{text}</span>")


def _stat_card(label, value, color):
    return (f"<td style='width:25%;padding:12px 8px;text-align:center'>"
            f"<div style='font-size:26px;font-weight:700;color:{color}'>{value}</div>"
            f"<div style='font-size:12px;color:#6b7280;margin-top:2px'>{label}</div></td>")


def _log_rows(logs):
    """好友发送明细表行（带类型/状态徽章、错误红字、斑马纹）。"""
    if not logs:
        return "<tr><td colspan='6' style='padding:8px;color:#9ca3af'>无明细</td></tr>"
    return "".join(
        "<tr style='" + ("background:#f8fafc" if i % 2 else "") + "'>"
        f"<td style='padding:6px 8px'>{l['friend_name']}</td>"
        f"<td style='padding:6px 8px'>{_badge(_status_cn(l['type']), _status_color(l['type']))}</td>"
        f"<td style='padding:6px 8px'>{_badge(_status_cn(l['status']), _status_color(l['status']))}</td>"
        f"<td style='padding:6px 8px'>{l['message']}</td>"
        f"<td style='padding:6px 8px;color:#dc2626'>{l['error'] or ''}</td>"
        f"<td style='padding:6px 8px;color:#6b7280'>{l['sent_at']}</td></tr>"
        for i, l in enumerate(logs))


_LOG_TH = ("<th style='padding:8px;text-align:left;background:#f1f3f4'>好友</th>"
           "<th style='padding:8px;text-align:left;background:#f1f3f4'>类型</th>"
           "<th style='padding:8px;text-align:left;background:#f1f3f4'>状态</th>"
           "<th style='padding:8px;text-align:left;background:#f1f3f4'>内容</th>"
           "<th style='padding:8px;text-align:left;background:#f1f3f4'>错误</th>"
           "<th style='padding:8px;text-align:left;background:#f1f3f4'>时间</th>")

_MAIL_SHELL_HEAD = (
    "<html><body style='margin:0;padding:0;background:#f5f7fa;"
    "font-family:微软雅黑,Arial,sans-serif'>"
    "<div style='max-width:780px;margin:20px auto;background:#fff;"
    "border-radius:12px;overflow:hidden;box-shadow:0 2px 12px rgba(0,0,0,.08)'>")

_MAIL_SHELL_FOOT = ("<p style='margin:18px 0 0;font-size:12px;color:#9ca3af;"
                    "text-align:right'>— 抖音续火花助手</p>"
                    "</div></div></body></html>")


def _mail_header(title: str, sub: str = "") -> str:
    return ("<div style='background:#1a73e8;padding:18px 24px;color:#fff'>"
            f"<h2 style='margin:0;font-size:20px'>{title}</h2>"
            f"<p style='margin:6px 0 0;font-size:13px;opacity:.9'>{sub}</p></div>")


def _counts(run_id):
    """统一统计一次运行的发送结果（成功/跳过/失败/总数）。"""
    logs, _ = db.list_send_logs(run_id=run_id, limit=5000)
    succ = sum(1 for l in logs if l["status"] == "success")
    skip = sum(1 for l in logs if l["status"] == "skip")
    fail = sum(1 for l in logs if l["status"] == "fail")
    return logs, succ, skip, fail


def send_test():
    _send_mail(
        "【续火花助手】测试邮件",
        "<p>这是一封测试邮件，SMTP 配置正常。</p>",
        "测试邮件：SMTP 配置正常。",
    )


def send_run_report(run_id: str, recipients: list | None = None):
    """发送单个账号运行报告到指定收件人（run_account 按账号推送邮箱调用）。

    recipients 缺省时使用全局收件人（report_recipients）；注意当前调用方
    只在账号配置了推送邮箱时调用本函数，未配置的账号不会发送单账号报告。
    """
    run = db.get_run(run_id)
    if not run:
        return
    logs, succ, skip, fail = _counts(run_id)
    acc_name = _acc_name(run["account_id"])
    subject = f"【续火花助手】{acc_name} 运行报告 {run['started_at']}"
    html = (
        _MAIL_SHELL_HEAD + _mail_header("续火花运行报告", f"{acc_name}")
        + "<div style='padding:20px 24px'>"
        f"<p style='margin:0 0 14px;font-size:13px;color:#374151'>"
        f"开始：{run['started_at']} · 结束：{run['finished_at'] or '执行中'} · "
        f"状态：{_badge(_status_cn(run['status']), _status_color(run['status']))}</p>"
        "<table width='100%' cellpadding='0' cellspacing='0' style='border-collapse:collapse;margin-bottom:16px'>"
        "<tr>"
        f"{_stat_card('成功', succ, '#16a34a')}{_stat_card('跳过', skip, '#9ca3af')}"
        f"{_stat_card('失败', fail, '#dc2626')}{_stat_card('共发送', len(logs), '#1a73e8')}"
        "</tr></table>"
        "<table width='100%' cellpadding='0' cellspacing='0' style='border-collapse:collapse;font-size:13px'>"
        f"<tr>{_LOG_TH}</tr>{_log_rows(logs)}</table>"
        + _MAIL_SHELL_FOOT
    )
    text = (f"续火花运行报告\n账号：{acc_name} 开始：{run['started_at']} 状态：{run['status']}\n"
            f"成功 {succ} / 跳过 {skip} / 失败 {fail} / 共 {len(logs)}")
    _send_mail(subject, html, text, recipients=recipients)
    bus.log("info", f"运行报告邮件已发送（run={run_id}）", run["account_id"])


def send_batch_report(run_ids: list):
    """一轮自动/手动执行全部结束后，将运行情况总结发送给全局收件人。

    状态口径：success=完成、partial=部分完成（有成功也有失败）、failed=错误、
    skipped=未执行（服务到期/无启用好友）；每账号附错误摘要。
    """
    runs = [db.get_run(rid) for rid in run_ids if db.get_run(rid)]
    if not runs:
        return
    date = (runs[0]["started_at"] or "")[:10]
    status_cn = {"success": "完成", "partial": "部分完成", "failed": "错误", "skipped": "未执行"}
    cnt = {"完成": 0, "部分完成": 0, "错误": 0, "未执行": 0}
    rows_html = ""
    detail_html = ""
    text_lines = [f"续火花服务运行总结 {date}"]
    for r in runs:
        logs, succ, skip, fail = _counts(r["id"])
        acc_name = _acc_name(r["account_id"])
        st = status_cn.get(r["status"], r["status"])
        cnt[st] = cnt.get(st, 0) + 1
        errs = []
        try:
            errs = [f"{e.get('name', '')}:{e.get('err', '')}"
                    for e in (json.loads(r["summary"] or "{}").get("errors") or [])][:2]
        except Exception:
            pass
        err_txt = "；".join(errs)
        rows_html += (f"<tr><td style='padding:6px 8px'>{acc_name}</td>"
                      f"<td style='padding:6px 8px'>{_badge(st, _status_color(r['status']))}</td>"
                      f"<td style='padding:6px 8px;text-align:center'>{succ}</td>"
                      f"<td style='padding:6px 8px;text-align:center'>{skip}</td>"
                      f"<td style='padding:6px 8px;text-align:center'>{fail}</td>"
                      f"<td style='padding:6px 8px;color:#dc2626'>{err_txt}</td></tr>")
        detail_html += (
            f"<p style='margin:18px 0 6px;font-size:14px;font-weight:700;color:#1a73e8'>"
            f"{acc_name}（共 {len(logs)} 条）</p>"
            "<table width='100%' cellpadding='0' cellspacing='0' "
            "style='border-collapse:collapse;font-size:13px'>"
            f"<tr>{_LOG_TH}</tr>{_log_rows(logs)}</table>")
        text_lines.append(f"{acc_name}：{st} 成功{succ} 跳过{skip} 失败{fail}"
                          + (f" 错误：{err_txt}" if err_txt else ""))
    summary_line = (f"{len(runs)} 个账号：完成 {cnt['完成']}，部分完成 {cnt['部分完成']}，"
                    f"错误 {cnt['错误']}，未执行 {cnt['未执行']}")
    html = (
        _MAIL_SHELL_HEAD + _mail_header("续火花服务运行总结", date)
        + "<div style='padding:20px 24px'>"
        f"<p style='margin:0 0 14px;font-size:14px;color:#1a73e8'><b>{summary_line}</b></p>"
        "<table width='100%' cellpadding='0' cellspacing='0' style='border-collapse:collapse;font-size:13px'>"
        "<tr><th style='padding:8px;text-align:left;background:#f1f3f4'>账号</th>"
        "<th style='padding:8px;text-align:left;background:#f1f3f4'>状态</th>"
        "<th style='padding:8px;text-align:left;background:#f1f3f4'>成功</th>"
        "<th style='padding:8px;text-align:left;background:#f1f3f4'>跳过</th>"
        "<th style='padding:8px;text-align:left;background:#f1f3f4'>失败</th>"
        "<th style='padding:8px;text-align:left;background:#f1f3f4'>错误摘要</th></tr>"
        f"{rows_html}</table>"
        f"<h3 style='margin:22px 0 4px;font-size:15px;color:#374151'>好友发送详情</h3>{detail_html}"
        + _MAIL_SHELL_FOOT
    )
    _send_mail(f"【续火花助手】服务运行总结 {date}", html,
               "\n".join([summary_line, *text_lines]))
    bus.log("info", f"服务运行总结邮件已发送（{len(runs)} 个账号）")
