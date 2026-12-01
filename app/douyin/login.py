"""登录：弹出 Edge 浏览器窗口完成登录（Web 端不参与输入）。

流程：弹出可见 Edge 窗口打开创作平台 → 等待登录态（可在窗口中扫码/验证码/过人机验证）→
检测到登录态后跳转个人主页 → 处理"保存登录信息"信任开关 → 抓取昵称/抖音号入库。
"""

import threading
import time

from .. import db, runner
from ..logbus import bus
from .browser import AccountBrowser, has_login_cookies
from .const import CREATOR_HOME, LOGIN_TIMEOUT_SEC, TRUST_SELECTOR, USER_SELF


def start_login(account_id) -> bool:
    """后台线程弹出窗口登录；占用账号锁避免与其他操作冲突。"""
    if not runner.acquire(account_id):
        bus.log("warn", "账号正在执行其他操作，登录已跳过（请稍后再试）", account_id)
        return False

    def _run():
        try:
            _do_login(account_id)
        finally:
            runner.release(account_id)

    threading.Thread(target=_run, daemon=True, name=f"login-{account_id}").start()
    return True


def _do_login(account_id):
    db.update_account(account_id, status="logging_in", status_msg="登录窗口已弹出，请在窗口中完成登录")
    bus.log("info", "已弹出 Edge 登录窗口，请在窗口中扫码/验证码登录", account_id)
    ab = AccountBrowser(account_id)
    try:
        ctx = ab.launch(headless=False)
        page = ab.page()
        page.goto(CREATOR_HOME, wait_until="domcontentloaded", timeout=60000)
        deadline = time.time() + LOGIN_TIMEOUT_SEC
        logged = False
        while time.time() < deadline:
            # 先判登录态：用户可能在登录成功后立刻关闭窗口，此时 cookie 已落盘
            try:
                if has_login_cookies(ctx):
                    logged = True
                    break
            except Exception:
                pass
            if page.is_closed():
                bus.log("warn", "登录窗口已关闭", account_id)
                break
            if _detect_captcha(page):
                bus.log("info", "检测到人机验证，请在登录窗口中完成滑块/验证", account_id)
                db.update_account(account_id, status="logging_in",
                                  status_msg="检测到人机验证，请在窗口完成验证")
            time.sleep(2)
        if not logged:
            db.update_account(account_id, status="unlinked",
                              status_msg="登录未完成（窗口已关闭或超时），请重新发起登录")
            bus.log("error", "登录未完成：未检测到登录态", account_id)
            return
        db.update_account(account_id, status="logging_in", status_msg="登录成功，正在保存登录信息…")
        bus.log("info", "检测到登录成功，跳转个人主页", account_id)
        try:
            page.goto(USER_SELF, wait_until="domcontentloaded", timeout=60000)
            time.sleep(3)
        except Exception as e:
            bus.log("warn", f"跳转个人主页失败：{e}", account_id)
        trust = _handle_trust_switch(page, account_id)
        nick, douyin_id = _scrape_identity(page)
        # 抓取失败时保留库里已有的身份信息，避免重新登录后把昵称/抖音号清空
        old = db.get_account(account_id)
        old_nick = (old["douyin_name"] or "").strip() if old else ""
        old_dy = (old["douyin_id"] or "").strip() if old else ""
        nick = nick or old_nick
        douyin_id = douyin_id or old_dy
        db.update_account(
            account_id, status="logged_in",
            status_msg="已保存登录信息" if trust else "已登录（信任开关未处理）",
            login_at=db.now_iso(),
            douyin_name=nick, douyin_id=douyin_id)
        if nick or douyin_id:
            bus.log("info",
                    f"账号登录完成（昵称：{nick or '?'}，抖音号：{douyin_id or '未识别'}）", account_id)
        else:
            bus.log("warn", "登录成功，但未抓取到昵称/抖音号（页面结构可能变化），可稍后重新登录重试", account_id)
        ab.close()  # 先关闭登录窗口，释放 profile，再自动同步好友
        _auto_sync(account_id)
    except Exception as e:
        db.update_account(account_id, status="error", status_msg=f"登录流程异常：{e}")
        bus.log("error", f"登录流程异常：{e}", account_id)
    finally:
        ab.close()


def _auto_sync(account_id):
    """登录成功后自动同步好友/群聊（沿用当前线程持有的账号锁）。"""
    try:
        from .friends import sync_friends
        bus.log("info", "登录成功，自动同步好友/群聊…", account_id)
        res = sync_friends(account_id)
        if res:
            bus.log("info",
                    f"自动同步完成：共 {res['total']} 个好友（新增 {res['added']}，更新 {res['updated']}）",
                    account_id)
    except Exception as e:
        bus.log("warn", f"自动同步好友异常：{e}（可在详情页手动同步）", account_id)


def _detect_captcha(page) -> bool:
    try:
        return bool(page.evaluate(
            """() => {
              const sels = ['[class*="captcha"]', '[class*="verify"]', '[class*="slider"]', '#captcha_container'];
              for (const s of sels) {
                const el = document.querySelector(s);
                if (el) { const r = el.getBoundingClientRect(); if (r.width > 50 && r.height > 50) return true; }
              }
              const text = (document.body ? document.body.innerText : '') || '';
              return /拖动|滑块|安全验证|请完成验证|验证失败/.test(text.slice(0, 3000));
            }"""))
    except Exception:
        return False


def _scrape_identity(page):
    """从个人主页抓取昵称与抖音号（多重选择器 + 文本兜底，适配页面改版）。"""
    try:
        r = page.evaluate(
            """() => {
              let nick = '';
              const h1 = document.querySelector('[data-e2e="user-info"] h1')
                || document.querySelector('[class*="user-info"] h1')
                || document.querySelector('h1');
              if (h1) nick = (h1.innerText || '').trim();
              if (!nick) {
                const t = (document.title || '').split('-')[0].trim();
                if (t && t !== '抖音') nick = t;
              }
              let douyinId = '';
              const sp = document.querySelector('[class*="enTGrzPh"], [class*="douyin-id"]');
              if (sp) douyinId = (sp.innerText || '').trim().replace(/^抖音号[:：]\\s*/, '');
              if (!douyinId) {
                const text = (document.body ? document.body.innerText : '') || '';
                const m = text.match(/抖音号[:：]\\s*([A-Za-z0-9_\\-.]{2,})/);
                if (m) douyinId = m[1];
              }
              return [nick, douyinId];
            }""")
        if r:
            return (str(r[0] or ""), str(r[1] or ""))
        return ("", "")
    except Exception:
        return ("", "")


def _handle_trust_switch(page, account_id) -> bool:
    """将 .trust-login-switch-button.uncheck 变为 check（保存登录信息）。"""
    for i in range(3):
        try:
            el = page.locator(TRUST_SELECTOR).first
            if el.count() == 0:
                bus.log("info", "未发现信任登录开关（可能已保存），跳过", account_id)
                return True
            cls = (el.get_attribute("class") or "")
            if "check" in cls.split():
                bus.log("info", "信任登录开关已为 check", account_id)
                return True
            if "uncheck" in cls.split():
                try:
                    el.click(timeout=5000)
                except Exception:
                    try:
                        page.evaluate("(e) => e.click()", el.element_handle())
                    except Exception:
                        pass
                time.sleep(1.5)
                cls2 = (el.get_attribute("class") or "")
                if "check" in cls2.split():
                    bus.log("info", "信任登录开关已从 uncheck 变为 check（保存登录信息）", account_id)
                    return True
                bus.log("warn", f"点击后仍为 uncheck（第{i + 1}次）", account_id)
        except Exception as e:
            bus.log("warn", f"处理信任开关异常：{e}", account_id)
        time.sleep(2)
    return False
