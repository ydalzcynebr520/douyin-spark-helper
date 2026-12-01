# 🛡️ 安全策略 (SECURITY)

本项目会在本机保存抖音登录态、管理员密码哈希和可选的 SMTP 授权码。请把 `data/` 当作私密目录，不要公开、上传或发给他人。

---

## 🔒 绝对不能公开的内容

- `data/douyin.db`：管理员密码哈希、账号信息、好友列表、发送记录、SMTP 配置（授权码为混淆存储）。
- `data/secret.key`：本地加密/签名密钥。
- `data/accounts/`：每个抖音账号的 Edge 登录态（Cookie、Local Storage、浏览器 profile）。
- `data/logs/`、`data/debug/`：运行日志、失败截图与 HTML，可能包含账号昵称、好友昵称和页面内容。
- 任何 SMTP 授权码、邮箱密码、Cookie、`Authorization` 头或浏览器登录态。

这些路径已写入 `.gitignore`。提交前请再执行一次：

```bat
git status --short
```

确认暂存区没有 `data/`、`*.db`、`secret.key`、`*.log` 或账号截图。

---

## 📦 便携包发布规则

- 便携包只能包含代码、Python 运行时、依赖和空的 `data/` 目录。
- 打包前请确认 `dist/续火花助手/data/` 没有文件；构建脚本会自动审计，发现 `douyin.db`、`secret.key`、日志或硬编码邮箱凭据会停止打包。
- 发给别人时，请使用重新构建的原始 zip，不要直接压缩自己正在使用的目录。
- 如果曾经运行过便携目录，先删除其中的 `data/` 再重新打包。

---

## 🚨 报告安全问题

请不要在公开 Issue 中粘贴授权码、Cookie、数据库或账号截图。优先使用仓库的：

**Security → Advisories → Report a vulnerability**

如果无法使用 Advisories，请通过仓库维护者公开资料联系，并只提供最小必要的复现信息。

---

## 🧰 部署建议

- 不要把本机 `data/` 复制到公开仓库、网盘或聊天群。
- 在 GitHub 仓库设置中开启 **Secret Scanning** 与 **Push Protection**。
- 不要把 Web 控制台直接暴露到公网；默认只监听本机 `127.0.0.1:8010`。
- 使用强管理员密码；不要把密码、授权码写进截图或 Issue。
- 定期备份 `data/` 到本地加密位置，迁移时连同整个 `data/` 一起复制。
