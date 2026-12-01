# 🧪 离线测试 (tests)

这些测试**不访问抖音、不触发真实发送**，用于验证数据层和页面解析逻辑。

---

## 🗄️ 数据层回归

```bat
.venv\Scripts\python.exe tests\test_db_sync.py
```

验证：

- 镜像同步按同步前旧行数计算 50% 保护；
- 抖音号抓取失败时保留旧抖音号；
- 已启用好友的启用状态和最近发送日期不被覆盖。

---

## 🧩 DOM 夹具回归

需要 Windows + Microsoft Edge + 已安装 Playwright：

```bat
.venv\Scripts\python.exe tests\test_dom_fixture.py
```

用 `tests/fixtures/chat_list.html` 模拟抖音聊天会话列表，校验：

- 会话行昵称解析（多选择器 + 文本兜底）；
- `data-*` 会话 ID 提取；
- 会话行定位与点击区域；
- 会话头部昵称读取。

---

## ✅ 建议的提交前检查

```bat
.venv\Scripts\python.exe -m compileall app main.py tools tests
.venv\Scripts\python.exe tests\test_db_sync.py
.venv\Scripts\python.exe tests\test_dom_fixture.py
```

如果改动涉及便携包构建，再运行一次：

```bat
.venv\Scripts\python.exe tools\build_portable.py
```

构建脚本会自动执行发布审计。
