"""好友/群聊抓取：基于创作者聊天页真实 DOM 结构（semi 组件 + 虚拟列表）。

好友唯一标识使用抖音号：悬停会话行的"查看Ta的主页"会弹出
"抖音号：xxx" 组件，抓取后作为稳定键，好友改名后仍能匹配原行。

2026-12 修复要点：
- 会话行昵称解析改为「多选择器 + 文本兜底」，前端 class 哈希变化后不再整页解析为空；
- 首屏由固定等待改为轮询等待（最多 40 秒），覆盖 headless 冷加载较慢的情况；
- 去重键优先使用行上的 data-* 会话 ID，重名好友不会互相覆盖；
- 解析失败自动保存截图/HTML 到 data/debug，方便远程排查页面改版。
"""

import re
import time

from .. import db
from ..config import get_int
from ..logbus import bus
from .browser import frames as _frames, open_chat_page
from .const import CHAT_URL, ROW_NAME_JS, ROW_SELECTOR, SESSION_HEADER_JS

_DY_PAT = re.compile(r"抖音号\s*[：:]\s*([0-9A-Za-z_\-\.]+)")

_COLLECTOR_JS = r"""() => {
  const nameOf = """ + ROW_NAME_JS + r""";
  const rows = Array.from(document.querySelectorAll(
    '#sub-app li[role="list-item"], #sub-app li[role="listitem"], #sub-app li.semi-list-item'));
  const out = [];
  for (const li of rows) {
    const name = nameOf(li);
    if (!name) continue;
    const timeEl = li.querySelector('[class*="item-header-time-"]') ||
                   li.querySelector('[class*="time-"]');
    const previewEl = li.querySelector('[class*="item-content-"]');
    const avatar = li.querySelector('.semi-avatar img, [class*="avatar"] img');
    const hasGroup = !!(li.querySelector('[class*="avatar-group"], [class*="semi-avatar-group"], [class*="group-avatar"]'));
    const dataKeys = {};
    for (const attr of li.attributes || []) {
      if (attr.name.startsWith('data-')) dataKeys[attr.name] = (attr.value || '').slice(0, 200);
    }
    let convKey = '';
    for (const k of ['data-conversation-id', 'data-conv-id', 'data-session-id',
                     'data-secid', 'data-secuid', 'data-id', 'data-eid', 'data-target-id']) {
      if (dataKeys[k]) { convKey = String(dataKeys[k]); break; }
    }
    out.push({
      name: name,
      time: (timeEl ? timeEl.innerText : '').trim(),
      preview: (previewEl ? previewEl.innerText : '').trim(),
      avatar: (avatar ? (avatar.getAttribute('src') || '') : ''),
      hasGroup: hasGroup,
      dataKeys: dataKeys,
      convKey: convKey,
      cls: (typeof li.className === 'string' ? li.className : '').slice(0, 80)
    });
  }
  return out;
}"""

_ROW_RECT_JS = r"""(nm) => {
  const nameOf = """ + ROW_NAME_JS + r""";
  const rows = document.querySelectorAll(
    '#sub-app li[role="list-item"], #sub-app li[role="listitem"], #sub-app li.semi-list-item');
  for (const el of rows) {
    if (nameOf(el) !== nm) continue;
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0) return {top: r.top, left: r.left, w: r.width, h: r.height};
  }
  return null;
}"""


def _wait_for_list(page, timeout=40):
    """轮询等待会话列表首屏渲染（实测 headless 冷加载约 11 秒）。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        for f in _frames(page):
            try:
                if f.locator(ROW_SELECTOR).count() > 0:
                    return True
            except Exception:
                continue
        time.sleep(1.2)
    return False


def _dump_debug(page, account_id, tag):
    """解析失败时保存现场（截图 + HTML），便于拿到日志后定位页面改版。"""
    try:
        from ..config import DATA_DIR
        stamp = time.strftime("%Y%m%d-%H%M%S")
        folder = DATA_DIR / "debug"
        folder.mkdir(parents=True, exist_ok=True)
        base = folder / f"{tag}-{account_id}-{stamp}"
        page.screenshot(path=str(base) + ".png")
        html = page.content() or ""
        (folder / f"{base.name}.html").write_text(html[:3_000_000], encoding="utf-8")
        bus.log("warn", f"已保存诊断文件：{base}.png / {base.name}.html", account_id)
    except Exception as e:
        bus.log("warn", f"保存诊断文件失败：{e}", account_id)


def sync_friends(account_id):
    """headless 抓取会话列表（镜像式同步：保留仍存在好友的启用状态）。登录失效返回 None。"""
    ab, page = open_chat_page(account_id, wait_after=2)
    if page is None:
        db.update_account(account_id, status="error", status_msg="登录态失效，请先重新登录")
        bus.log("error", "登录态失效，请先重新登录该账号", account_id)
        return None
    try:
        _try_click_friends_tab(page)
        if not _wait_for_list(page, timeout=40):
            _dump_debug(page, account_id, "sync-empty")
            bus.log("warn", "40 秒内未等到会话行：请确认账号已登录、聊天页能正常显示会话列表", account_id)
            return {"added": 0, "updated": 0, "total": 0, "diag": []}
        rows = _collect_all(page)
        if not rows:
            _dump_debug(page, account_id, "sync-parse-empty")
            bus.log("warn", "已加载会话行但未解析出昵称：页面结构可能变化，已保存诊断文件", account_id)
            return {"added": 0, "updated": 0, "total": 0, "diag": []}
        # 已有抖音号且昵称未变的好友不再逐行点开抓号，减少同步耗时和风控风险
        known_ids = {f["name"]: (f["douyin_id"] or "").strip()
                     for f in db.list_friends(account_id)}
        row_names = {r["name"] for r in rows}
        dy_map = {n: d for n, d in known_ids.items() if d and n in row_names}
        dy_map.update(_hover_collect_douyin(page, rows, skip_names=set(dy_map)))
        items = _rows_to_items(rows, dy_map)
        added, updated = db.replace_friends(account_id, items, min_keep_ratio=0.5)
        total = db.count_friends(account_id)
        acc = db.get_account(account_id)
        db.update_account(account_id,
                          status=(acc["status"] if acc else "logged_in"),
                          status_msg=f"好友已同步：共 {total} 个（新增 {added}）")
        bus.log("info",
                f"好友同步完成：扫描 {len(rows)}，新增 {added}，更新 {updated}，"
                f"识别抖音号 {len(dy_map)}，当前共 {total}", account_id)
        return {"added": added, "updated": updated, "total": total, "diag": []}
    finally:
        ab.close()


_MIN_TOP_JS = """() => {
  const qs = '#sub-app li[role="list-item"], #sub-app li[role="listitem"], #sub-app li.semi-list-item';
  let m = 1e9;
  for (const el of document.querySelectorAll(qs)) {
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0 && r.top < m) m = r.top;
  }
  return m === 1e9 ? 0 : Math.round(m);
}"""


def _collect_all(page):
    """真实滚轮逐屏滚动，收集全部会话行（按会话 ID / 昵称去重），滚到底即止。

    实测该页为虚拟列表：scrollTop 赋值不生效，必须用真实滚轮事件
    （wheel 作用于列表区，会话打开后 wheel 会落到右侧会话窗，故坐标固定列表区 x=300）。
    每轮先读可见行 min-top 判断上一轮滚动是否生效：未生效则加大滚轮量。
    """
    seen = {}
    stall = 0
    last_min = None
    max_screens = max(5, get_int("load_more_rounds", 30))
    for _ in range(max_screens):
        rows = _collect(page)
        changed = False
        for r in rows:
            key = r.get("convKey") or f"name:{r['name']}"
            if key not in seen:
                seen[key] = r
                changed = True
        if changed:
            stall = 0
        else:
            stall += 1
            if stall >= 4:
                break
        try:
            page.mouse.move(300, 400)
            cur_min = page.evaluate(_MIN_TOP_JS)
            delta = 450 if (last_min is None or cur_min != last_min) else 1600
            last_min = cur_min
            page.mouse.wheel(0, delta)
        except Exception:
            pass
        time.sleep(0.7)
    return list(seen.values())


def _try_click_friends_tab(page):
    """聊天页可能有"朋友私信"等标签，尽力点击（不存在则跳过）。"""
    for text in ("朋友私信", "私信", "好友"):
        try:
            tab = page.get_by_text(text, exact=True).first
            if tab.count() > 0 and tab.is_visible():
                tab.click(timeout=3000)
                time.sleep(2)
                return
        except Exception:
            continue


def _collect(page):
    """跨 frame 收集会话行，按会话 ID（优先）或昵称去重。"""
    raw = []
    for f in _frames(page):
        try:
            raw.extend(f.evaluate(_COLLECTOR_JS))
        except Exception:
            continue
    best = {}
    for r in raw:
        key = r.get("convKey") or f"name:{r['name']}"
        cur = best.get(key)
        score = len(r.get("dataKeys") or {})
        if cur is None or score > cur["_score"]:
            r["_score"] = score
            best[key] = r
    return list(best.values())


def _rows_to_items(rows, dy_map=None):
    dy_map = dy_map or {}
    items = []
    for r in rows:
        conv_key = (r.get("convKey") or "").strip()
        if not conv_key:
            for k, v in (r.get("dataKeys") or {}).items():
                if v and k in ("data-eid", "data-id", "data-secuid", "data-conversation-id", "data-target-id"):
                    conv_key = str(v)
                    break
        if not conv_key:
            conv_key = f"name:{r['name']}"
        items.append({
            "conv_key": conv_key,
            "douyin_id": (dy_map.get(r["name"]) or "").strip(),
            "name": r["name"],
            "type": "group" if r.get("hasGroup") else "friend",
            "avatar_url": r.get("avatar", ""),
            "last_msg_at": r.get("time", ""),
        })
    return items


def _read_douyin_tooltip(page, tries=5, gap=0.25):
    """从所有 frame 的可见 <p> 中读取最新"抖音号：xxx"文本。"""
    for _ in range(tries):
        for f in _frames(page):
            try:
                for t in f.locator("p:visible:has-text('抖音号')").all_inner_texts():
                    m = _DY_PAT.search(t)
                    if m:
                        return m.group(1)
            except Exception:
                continue
        time.sleep(gap)
    return ""


def _row_rect(page, name):
    """定位聊天列表中昵称=name 的行，返回 viewport 坐标（宽高>0 才算渲染）。

    虚拟列表回收的行宽高为 0，返回 None；由调用方判断行是否在视口内。
    """
    try:
        return page.evaluate(_ROW_RECT_JS, name)
    except Exception:
        return None


def _wait_hp_span(page, timeout=6.0, gap=0.4):
    """等待打开会话后出现"查看Ta的主页" span，返回其 viewport 坐标。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = page.evaluate(
                "() => { const els = document.querySelectorAll('span'); "
                "for (const el of els) { if ((el.innerText || '').trim() === '查看Ta的主页') { "
                "const r = el.getBoundingClientRect(); if (r.width > 0 && r.height > 0) "
                "return {top: r.top, left: r.left, w: r.width, h: r.height}; } } return null; }")
            if r:
                return r
        except Exception:
            pass
        time.sleep(gap)
    return None


def _wheel_top(page, rounds=12):
    """真实滚轮回顶（虚拟列表响应 wheel 而非 scrollTop 赋值；坐标在列表区）。"""
    try:
        page.mouse.move(300, 400)
        for _ in range(rounds):
            page.mouse.wheel(0, -800)
            time.sleep(0.05)
    except Exception:
        pass
    time.sleep(0.8)


def _session_header_name(page):
    """读会话窗口头部昵称（与"查看Ta的主页"同一 header 行），用于校验会话归属。"""
    try:
        return (page.evaluate(SESSION_HEADER_JS) or "").strip()
    except Exception:
        return ""


def _hover_collect_douyin(page, rows, skip_names=None):
    """逐行抓取好友抖音号：点开会话 → 悬停"查看Ta的主页" → 读 popover 中"抖音号：xxx"。

    实测：会话行的"查看Ta的主页"组件位于打开会话后的会话窗口内
    （span 内含 Vector.svg 图标），悬停后弹出含"抖音号：xxx"的 semi-popover。
    列表为虚拟列表（scrollTop 赋值不生效，需真实滚轮滚动逐屏加载；wheel 必须
    落在列表区 x=300，否则会滚到右侧会话窗）。悬停读号前先把鼠标移到列表
    空白处，让上一会话残留的 popover 关闭，避免抖音号错配。
    每次点击行后以会话窗口头部昵称（box-header-name）校验会话是否切到目标
    好友：未切换则重试一次，仍失败则跳过该行（宁缺毋错）。
    群聊行没有该组件，跳过；单行抓取失败容忍跳过。
    skip_names: 已有可靠抖音号的好友昵称集合，不再重复点开抓取。
    返回 {昵称: 抖音号}。
    """
    skip_names = set(skip_names or ())
    pending = {r["name"] for r in rows if not r.get("hasGroup") and r["name"] not in skip_names}
    if not pending:
        return {}
    mapping = {}
    _wheel_top(page)
    zero, top_count = 0, 0
    max_screens = max(8, get_int("load_more_rounds", 30))
    for _screen in range(max_screens):
        grabbed = False
        for name in list(pending):
            rect = _row_rect(page, name)
            if not rect or rect["top"] < 0 or rect["top"] > 700:
                continue  # 不在列表容器可视区内，留给滚动后的批次（容器底部约 800，留余量）
            ok = False
            for _attempt in range(2):
                try:
                    page.mouse.click(rect["left"] + rect["w"] / 2, rect["top"] + rect["h"] / 2)
                    time.sleep(2.2)  # 等会话切换渲染
                    page.mouse.move(300, 150)  # 移到列表空白，关闭上一会话残留 popover
                    time.sleep(0.5)
                    if _session_header_name(page) == name:
                        ok = True
                        break
                except Exception:
                    pass
            if not ok:
                # 会话未能切到该好友：跳过，避免抖音号错配
                pending.discard(name)
                grabbed = True
                continue
            try:
                hp = _wait_hp_span(page)
                if hp:
                    page.mouse.move(hp["left"] + hp["w"] / 2, hp["top"] + hp["h"] / 2)
                    dy = _read_douyin_tooltip(page, tries=6, gap=0.35)
                    if dy:
                        mapping[name] = dy
            except Exception:
                pass
            pending.discard(name)
            grabbed = True
            try:
                # 本行悬停出的 popover 会拦截下一行点击，先移回列表空白并等其完全关闭
                page.mouse.move(300, 150)
                time.sleep(0.8)
            except Exception:
                pass
        if not pending:
            break
        if grabbed:
            zero = 0
        else:
            zero += 1
        if zero >= 3:
            top_count += 1
            if top_count >= 3:
                break
            _wheel_top(page)
            zero = 0
            continue
        try:
            page.mouse.move(300, 400)  # 列表区，避免滚到右侧会话窗
            page.mouse.wheel(0, 400)  # 小步长，避免行停在容器边缘（容器底部约 800）
        except Exception:
            pass
        time.sleep(1.0)
    return mapping
