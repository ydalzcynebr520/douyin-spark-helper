"""离线 DOM 夹具测试：验证会话行昵称解析/采集 JS 语法与兜底逻辑（不访问抖音）。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright

from app.douyin.const import ROW_NAME_JS, ROW_SELECTOR, SESSION_HEADER_JS
from app.douyin.friends import _COLLECTOR_JS, _ROW_RECT_JS

FIXTURE = (ROOT / "tests" / "fixtures" / "chat_list.html").as_uri()

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page()
    page.goto(FIXTURE)
    rows = page.evaluate(_COLLECTOR_JS)
    print("collector rows:", json.dumps(rows, ensure_ascii=False, indent=1))
    names = [r["name"] for r in rows]
    assert names == ["好友A", "好友B", "改版好友C", "兜底好友D"], names
    assert [r["convKey"] for r in rows][:2] == ["c1", "c2"]
    assert rows[2]["convKey"] == ""
    rect = page.evaluate(_ROW_RECT_JS, "兜底好友D")
    print("rect D:", rect)
    assert rect and rect["w"] > 0 and rect["h"] > 0
    header = page.evaluate(SESSION_HEADER_JS)
    print("header:", header)
    assert header == "好友A"
    loc = page.locator(ROW_SELECTOR)
    assert loc.count() == 4
    assert loc.nth(2).evaluate(ROW_NAME_JS) == "改版好友C"
    browser.close()

print("DOM FIXTURE TEST OK")
