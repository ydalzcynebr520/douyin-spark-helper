"""发送引擎：打开会话 → 当日已发判定 → 输入发送 → 校验。

选择器与判定逻辑对齐抖音创作者聊天页真实 DOM（semi 组件）：
- 会话行：#sub-app li[role="list-item"] / li[role="listitem"] / li.semi-list-item
- 昵称节点：[class*="item-header-name-"]
- 消息区行：[class*="box-item-"]，本人消息含 is-me-，时间分隔含 time-
- 输入框：div[class*="chat-input-"][contenteditable="true"] 等
"""

import time

from .. import db
from ..config import get_setting
from ..logbus import bus
from .browser import frames as _frames, open_chat_page
from .const import CHAT_URL, ROW_NAME_JS, ROW_SELECTOR, SESSION_HEADER_JS

_SENT_TODAY_JS = r"""() => {
  const allRows = Array.from(document.querySelectorAll("[class*='box-item-']"))
    .filter(el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
  if (!allRows.length) return { known: false, detail: '未识别到消息行 box-item-' };
  // 找最新一条本人消息（DOM 旧→新，从末尾往上）
  let mine = -1;
  for (let i = allRows.length - 1; i >= 0; i--) {
    const cls = String(allRows[i].className || '');
    if (cls.includes('time-')) continue;
    if (cls.includes('is-me')) { mine = i; break; }
  }
  if (mine < 0) return { known: true, sent: false, detail: '今天尚无本人消息' };
  // 该消息上方（更早）最近的时间标签：标签标记其下（之后）的消息所属日期
  let label = '';
  for (let i = mine - 1; i >= 0; i--) {
    const cls = String(allRows[i].className || '');
    if (cls.includes('time-')) { label = String(allRows[i].innerText || '').trim(); break; }
  }
  if (/^(昨天|星期|20\d{2}-)/.test(label)) {
    return { known: true, sent: false, detail: '本人最后一条消息在昨天或更早，今天尚未发送' };
  }
  const pre = allRows[mine].querySelector('pre, [class*="text-"]');
  const text = String(pre ? (pre.innerText || '') : (allRows[mine].innerText || '')).trim();
  return { known: true, sent: true, text: (text || '今天已发送').slice(0, 40) };
}"""


def send_to_friend(account_id, friend: dict, message: str, force: bool = False):
    """返回 (status, detail)，status ∈ success|skip|fail。

    force=True（直接发送）：跳过一切业务检查与判断——不查服务到期、不查好友启用、
    不查当天是否已发，直接执行发送（仅保留登录态与打开会话等必要浏览器步骤，
    以及"输入真实生效 + 消息区回读确认"的真实发送校验，杜绝假成功）。
    """
    ab = None
    try:
        ab, page = open_chat_page(account_id, wait_after=5)
        if page is None:
            return "fail", "登录态失效，请重新登录"
        if not _open_conversation(page, friend["name"]):
            return "fail", "未能定位并打开该好友会话"
        time.sleep(2)
        if not force and get_setting("skip_if_sent_today", "1") == "1":
            sent_today, detail = _sent_today(page)
            if sent_today:
                return "skip", detail or "今天已发送"
        ok, err = _type_and_send(page, message)
        if not ok:
            return "fail", err
        time.sleep(2)
        return "success", "已发送"
    except Exception as e:
        return "fail", str(e)
    finally:
        if ab:
            try:
                ab.close()
            except Exception:
                pass


def _find_input(page, wait_s=4):
    """定位聊天输入框（带评分，避免命中搜索框等无关 contenteditable）。"""
    deadline = time.time() + wait_s
    while time.time() < deadline:
        for f in _frames(page):
            try:
                candidates = f.locator('[contenteditable="true"]')
                n = candidates.count()
                if n == 0:
                    continue
                best, best_score = None, -1
                for i in range(n):
                    try:
                        el = candidates.nth(i)
                        if not el.is_visible():
                            continue
                        if el.evaluate("(e) => !!e.closest('[class*=search]')"):
                            continue
                        score = 0
                        if el.evaluate("(e) => !!e.closest('[class*=chat-input]')"):
                            score += 3
                        if el.evaluate("(e) => { let p = e.parentElement; for (let k=0; p && k<5; k++, p=p.parentElement) { if (p.querySelector('button[class*=chat-btn]')) return true; } return false; }"):
                            score += 3
                        if el.evaluate("(e) => !!e.closest('[class*=empty-]')"):
                            score += 2
                        if el.get_attribute("placeholder"):
                            score += 1
                        if score > best_score:
                            best, best_score = el, score
                    except Exception:
                        continue
                if best is not None:
                    return best
            except Exception:
                continue
        time.sleep(0.8)
    return None


def _wait_for_rows(page, name, timeout=25):
    """等待会话行渲染出来（headless 冷加载实测约 11s 才出行），返回行 locator 或 None。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        for f in _frames(page):
            try:
                rows = f.locator(ROW_SELECTOR, has_text=name)
                if rows.count() > 0:
                    return rows
            except Exception:
                continue
        time.sleep(1.5)
    return None


def _row_name(row) -> str:
    """读取会话行昵称（与好友列表共用同一套解析规则）。"""
    try:
        return (row.evaluate(ROW_NAME_JS) or "").strip()
    except Exception:
        return ""


def _session_header_name(page) -> str:
    """会话窗口头部昵称，用于点击后校验是否切到了目标好友。"""
    try:
        return (page.evaluate(SESSION_HEADER_JS) or "").strip()
    except Exception:
        return ""


def _name_matches(expected: str, actual: str) -> bool:
    if not actual:
        return True  # 页面结构变化读不到头部昵称时，保留可用性（依赖输入框出现）
    return actual == expected or expected in actual


def _open_conversation(page, name: str) -> bool:
    """按昵称定位会话行 li 并点击，出现输入框且会话头部昵称匹配才算打开成功。"""
    rows = _wait_for_rows(page, name)
    if rows is not None:
        for f in _frames(page):
            try:
                rows = f.locator(ROW_SELECTOR, has_text=name)
                n = rows.count()
                if n == 0:
                    continue
                for i in range(min(n, 30)):
                    row = rows.nth(i)
                    # has_text 也会匹配消息预览，先校验行内昵称，避免点错会话
                    row_name = _row_name(row)
                    if row_name and (row_name != name and name not in row_name):
                        continue
                    try:
                        row.scroll_into_view_if_needed(timeout=5000)
                        row.click(timeout=5000)
                    except Exception:
                        continue
                    if not _wait_input_visible(page, wait_s=8):
                        continue
                    if not _name_matches(name, _session_header_name(page)):
                        continue
                    return True
            except Exception:
                continue
    # 兜底：直接点击昵称文本（仍需以输入框/头部昵称校验）
    for f in _frames(page):
        try:
            loc = f.get_by_text(name, exact=False).first
            if loc.count() > 0:
                loc.click(timeout=4000)
                if _wait_input_visible(page, wait_s=8):
                    if _name_matches(name, _session_header_name(page)):
                        return True
        except Exception:
            continue
    return False


def _wait_input_visible(page, wait_s=8):
    """轮询等待聊天输入框出现。"""
    deadline = time.time() + wait_s
    while time.time() < deadline:
        if _find_input(page, wait_s=1) is not None:
            return True
        time.sleep(0.6)
    return False


def _sent_today(page):
    """会话内最后一条本人消息是否在今天（复刻参考项目时间边界判定）。

    会话刚打开时消息区可能尚未渲染，重试最多 6 秒；仍无法读取则按"未发送"处理。
    """
    deadline = time.time() + 6
    last_unknown = "无法读取消息区（结构未知，按未发送处理）"
    while time.time() < deadline:
        for f in _frames(page):
            try:
                r = f.evaluate(_SENT_TODAY_JS)
                if r and r.get("known"):
                    return r.get("sent", False), r.get("detail") or r.get("text") or "今天已发送"
                if r and r.get("detail"):
                    last_unknown = r.get("detail")
            except Exception:
                continue
        time.sleep(0.8)
    return False, last_unknown


def _input_text(el):
    try:
        return (el.evaluate("e => (e.textContent || '').trim()") or "").strip()
    except Exception:
        try:
            return (el.inner_text() or "").strip()
        except Exception:
            return ""


def _fill_chat_input(page, el, message: str) -> bool:
    """把文字真正写入输入框并被 React 认可（输入框有内容、发送按钮变为可用）。
    先键盘输入；若未生效则用原生 setter + InputEvent 触发 React onChange。
    """
    el.click(timeout=5000)
    time.sleep(0.3)
    page.keyboard.type(message, delay=40)
    time.sleep(0.5)
    if message in _input_text(el):
        return True
    # 兜底：原生 setter + input 事件（contenteditable 的 React 受控更新）
    try:
        el.evaluate(
            """(e, text) => {
              const setter = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'textContent').set;
              setter.call(e, text);
              e.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: text }));
            }""",
            message,
        )
        time.sleep(0.5)
        return message in _input_text(el)
    except Exception:
        return False


def _wait_send_button(page, wait_s=6):
    """等待发送按钮变为可用（非 disabled）。返回按钮 locator 或 None。"""
    deadline = time.time() + wait_s
    while time.time() < deadline:
        for f in _frames(page):
            try:
                btn = f.locator('button[class*="chat-btn"]:not([disabled])').first
                if btn.count() > 0 and btn.is_visible():
                    return btn
            except Exception:
                continue
        time.sleep(0.6)
    return None


def _input_cleared(inp) -> bool:
    return inp is not None and not _input_text(inp)


def _confirm_sent(page, message: str, wait_s=8):
    """发送后回读消息区：今天本人（is-me）消息里必须出现本次内容才算成功。
    输入框清空不代表真的发出；消息区出现该消息才是铁证。
    """
    deadline = time.time() + wait_s
    last_unknown = "发送后消息区未出现该消息（未发送成功）"
    while time.time() < deadline:
        for f in _frames(page):
            try:
                r = f.evaluate(_SENT_TODAY_JS)
                if r and r.get("known"):
                    if r.get("sent"):
                        text = r.get("text") or ""
                        if message in text or text in message:
                            return True, ""
                        last_unknown = f"消息区最后一条本人消息为 {text!r}，与本次内容不符"
                    else:
                        last_unknown = "发送后消息区未出现该消息（未发送成功）"
            except Exception:
                continue
        time.sleep(0.8)
    return False, last_unknown


def _type_and_send(page, message: str):
    """输入消息 → 校验输入真实生效 → 回车/点击发送 → 回读消息区确认消息真实出现。
    只有"输入框确实有文字 → 发送后消息区确实出现该消息"才算 success，杜绝假成功。
    """
    inp = _find_input(page, wait_s=4)
    if inp is None:
        return False, "未找到消息输入框"
    if not _fill_chat_input(page, inp, message):
        return False, "消息未能写入输入框（发送按钮保持禁用，未发送）"
    # 发送：优先回车，回退点击已可用的发送按钮
    page.keyboard.press("Enter")
    time.sleep(1.2)
    if not _input_cleared(inp):
        btn = _wait_send_button(page, wait_s=4)
        if btn is not None:
            try:
                btn.click(timeout=5000)
                time.sleep(1.2)
            except Exception:
                pass
    ok, err = _confirm_sent(page, message)
    return (True, "已发送") if ok else (False, err)
