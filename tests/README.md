# 离线测试

这些测试不访问抖音、不触发真实发送。

## 数据层回归

```bat
.venv\Scripts\python.exe tests\test_db_sync.py
```

验证镜像同步的 50% 保护、旧抖音号保留、启用状态保留。

## DOM 夹具回归

需要 Windows + Microsoft Edge + 已安装 Playwright：

```bat
.venv\Scripts\python.exe tests\test_dom_fixture.py
```

用 `tests\fixtures\chat_list.html` 模拟抖音聊天会话列表，校验会话行昵称解析、会话 ID 提取、行定位和会话头部昵称读取。
