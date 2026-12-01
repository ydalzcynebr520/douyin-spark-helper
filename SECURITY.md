# 安全策略

## 不要公开的内容

- `data/douyin.db`：管理员密码哈希、账号信息、好友列表、发送记录、SMTP 配置（授权码为混淆存储）
- `data/secret.key`：本地加密/签名密钥
- `data/accounts/`：每个抖音账号的 Edge 登录态（Cookie、Local Storage、浏览器 profile）
- `data/logs/`、`data/debug/`：运行日志、页面截图与 HTML，可能包含账号昵称、好友昵称和页面内容
- 任何 SMTP 授权码、邮箱密码、Cookie、`Authorization` 头

这些路径已经写入 `.gitignore`。提交前请用 `git status --short` 再确认一次。

## 报告安全问题

请不要在公开 Issue 中粘贴上述内容。优先使用仓库的 **Security → Advisories → Report a vulnerability** 私下报告，或联系维护者。

## 部署建议

- 不要把本机的 `data/` 目录复制到公开仓库、网盘或聊天群。
- 便携包只应包含代码和空的 `data/` 目录；分发前可解压检查是否出现 `douyin.db`、`secret.key` 或 `accounts/`。
- 在 GitHub 仓库设置中开启 **Secret Scanning** 与 **Push Protection**。
