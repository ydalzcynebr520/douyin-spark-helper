"""Playwright 驱动系统 Edge：每账号独立持久化 profile 的浏览器/上下文管理。"""

import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from ..config import ACCOUNTS_DIR, get_setting
from .const import CHAT_URL

LOGIN_COOKIE_NAMES = ("sessionid", "sessionid_ss", "sid_tt")


def _safe_dirname(s: str) -> str:
    """目录名安全化：替换 Windows 非法字符，去首尾空格/点，限长。"""
    for ch in '\\/:*?"<>|\r\n\t':
        s = s.replace(ch, "_")
    s = s.strip().strip(".")
    return s[:80] or "unnamed"


def account_profile_root(account_id) -> Path:
    """账号 profile 根目录，与 web 端一致按「昵称（抖音号）」命名（未识别回退数字 ID）。

    兼容迁移：新命名目录不存在且旧数字 ID 目录存在时，原地重命名迁移
    （同一磁盘 rename 保留登录态，避免改名后需重新扫码登录）。
    """
    from .. import db  # 延迟导入避免循环
    acc = db.get_account(account_id)
    label = ""
    if acc:
        acc = dict(acc)
        nick = (acc.get("douyin_name") or "").strip()  # 仅用抖音昵称，与 web 端一致；未登录回退数字 ID
        dy = (acc.get("douyin_id") or "").strip()
        if nick:
            label = _safe_dirname(f"{nick}（{dy}）" if dy else nick)
    name = label or str(account_id)
    target = ACCOUNTS_DIR / name
    legacy = ACCOUNTS_DIR / str(account_id)
    if target != legacy and not target.exists() and legacy.exists():
        try:
            legacy.rename(target)
        except Exception:
            pass  # 目录可能正被使用；下次启动时再迁移
    return target


def profile_dir(account_id) -> str:
    d = account_profile_root(account_id) / "profile"
    d.mkdir(parents=True, exist_ok=True)
    return str(d)


def has_login_cookies(context) -> bool:
    """通过抖音登录态 cookie 判断是否已登录。"""
    try:
        for c in context.cookies():
            if c["name"] in LOGIN_COOKIE_NAMES and c.get("value"):
                return True
    except Exception:
        return False
    return False


def _is_profile_lock_error(e) -> bool:
    s = str(e)
    return ("has been closed" in s or "Target page" in s
            or "SingletonLock" in s or "profile" in s.lower() and "lock" in s.lower()
            or "process did not exit" in s)


def frames(page):
    """主页面 + 所有子 frame（创作者页消息区常驻 iframe，需跨 frame 操作）。"""
    out = [page]
    for f in page.frames:
        if f != page.main_frame:
            out.append(f)
    return out


def open_chat_page(account_id, wait_after=5):
    """统一的"打开聊天页"入口：启动浏览器 → 登录态检查 → 打开聊天页并等待首屏。

    返回 (AccountBrowser, page)；登录态失效返回 (None, None)。
    调用方负责 finally 中 close；本函数内部失败时已自行 close。
    """
    ab = AccountBrowser(account_id)
    try:
        ctx = ab.launch(headless=True)
        if not has_login_cookies(ctx):
            ab.close()
            return None, None
        page = ab.page()
        page.goto(CHAT_URL, wait_until="domcontentloaded", timeout=60000)
        time.sleep(wait_after)
        return ab, page
    except Exception:
        ab.close()
        raise


class AccountBrowser:
    """每个账号一个实例，只在所属线程内使用（Playwright 实例不可跨线程共享）。"""

    def __init__(self, account_id):
        self.account_id = account_id
        self._pw = None
        self._context = None

    def launch(self, headless=None):
        if headless is None:
            headless = get_setting("headless", "1") == "1"
        self._pw = sync_playwright().start()
        opts = {
            "channel": "msedge",
            "user_data_dir": profile_dir(self.account_id),
            "headless": headless,
            "viewport": {"width": 1440, "height": 900},
            "args": ["--disable-blink-features=AutomationControlled", "--no-first-run", "--no-default-browser-check"],
        }
        ua = get_setting("user_agent", "").strip()
        if ua:
            opts["user_agent"] = ua
        proxy = get_setting("proxy", "").strip()
        if proxy:
            opts["proxy"] = {"server": proxy}
        last_err = None
        for attempt in range(2):
            try:
                self._context = self._pw.chromium.launch_persistent_context(**opts)
                return self._context
            except Exception as e:
                last_err = e
                self.close()
                self._pw = sync_playwright().start()
                if attempt == 0 and _is_profile_lock_error(e):
                    # 同一 profile 被其他 Edge 进程占用（如上次崩溃残留锁）：
                    # 等待后重试一次，避免把可恢复冲突报成启动失败。
                    import time
                    time.sleep(4)
                    continue
                break
        self.close()
        raise RuntimeError(f"Edge 启动失败（请确认已安装 Microsoft Edge）：{last_err}")

    def page(self):
        """获取当前第一个页面，必要时新建。"""
        if not self._context:
            raise RuntimeError("浏览器上下文未启动")
        if self._context.pages:
            return self._context.pages[0]
        return self._context.new_page()

    def close(self):
        try:
            if self._context:
                self._context.close()
        except Exception:
            pass
        try:
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        self._context = None
        self._pw = None
