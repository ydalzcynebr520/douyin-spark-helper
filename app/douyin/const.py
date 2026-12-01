"""抖音网页常量：URL 与真实 DOM 选择器（集中管理，页面改版只需改这里）。"""

CREATOR_HOME = "https://creator.douyin.com/creator-micro/home"
USER_SELF = "https://www.douyin.com/user/self"
CHAT_URL = "https://creator.douyin.com/creator-micro/data/following/chat"
TRUST_SELECTOR = ".trust-login-switch-button"
LOGIN_TIMEOUT_SEC = 15 * 60

# 会话行：li[role="list-item"]（实测 DOM）或 li[role="listitem"]/semi-list-item（历史变体）
ROW_SELECTOR = ('#sub-app li[role="list-item"], #sub-app li[role="listitem"], '
                '#sub-app li.semi-list-item')

# 会话行昵称解析：优先多个已知 class 片段，取不到时回退“行内第一行非时间文本”。
# 抖音前端 class 名带构建哈希，改版后片段会变；集中在此处便于统一修正。
ROW_NAME_JS = r"""(el) => {
  if (!el) return '';
  const norm = (t) => (t || '').replace(/\u00a0/g, ' ').replace(/\s+/g, ' ').trim();
  const nameSels = ['[class*="item-header-name-"]', '[class*="header-name"]',
                    '[class*="conversation-name"]', '[class*="nickname"]',
                    '[class*="user-name"]', '[class*="name-"]'];
  for (const s of nameSels) {
    const n = el.querySelector(s);
    if (n) {
      const t = norm(n.innerText || n.textContent);
      if (t) return t;
    }
  }
  const lines = (el.innerText || '').split('\n').map(norm).filter(Boolean);
  for (const line of lines) {
    if (/^\d{1,2}:\d{2}$/.test(line)) continue;
    if (/^(昨天|前天|今天|星期[一二三四五六日天])/.test(line)) continue;
    if (/^\d{4}[-/]\d{1,2}[-/]\d{1,2}/.test(line)) continue;
    if (line.length > 30) continue;  // 多半是消息预览
    return line;
  }
  return '';
}"""

# 会话窗口头部昵称：点击会话行后校验是否真的切换到目标好友，避免发错人。
SESSION_HEADER_JS = r"""() => {
  const norm = (t) => (t || '').replace(/\u00a0/g, ' ').replace(/\s+/g, ' ').trim();
  const sels = ['#sub-app strong[class*="box-header-name-"]',
                '[class*="box-header-name"]',
                '[class*="chat-header"] strong',
                '[class*="chat-header"] [class*="name"]',
                '[class*="conversation-header"] [class*="name"]'];
  for (const s of sels) {
    const el = document.querySelector(s);
    if (el) {
      const t = norm(el.innerText || el.textContent);
      if (t) return t;
    }
  }
  return '';
}"""
