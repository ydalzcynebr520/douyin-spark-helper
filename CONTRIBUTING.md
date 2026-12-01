# 🤝 贡献指南 (CONTRIBUTING)

感谢你愿意改进这个项目！欢迎提交 Issue、修复 Bug、补充测试或改进文档。

---

## 🚀 提交前检查

1. **不要提交个人数据**：`data/`、`*.db`、`secret.key`、`*.log`、账号截图、Cookie、SMTP 授权码都不应进入仓库。
2. **不要提交生成物**：`.venv/`、`build/`、`dist/`、`.creative-design/` 已被 `.gitignore` 排除。
3. **运行语法检查与离线测试**：

   ```bat
   .venv\Scripts\python.exe -m compileall app main.py tools tests
   .venv\Scripts\python.exe tests\test_db_sync.py
   ```

4. **改动抖音页面解析时**，额外运行 DOM 夹具测试（需要 Windows + Microsoft Edge）：

   ```bat
   .venv\Scripts\python.exe tests\test_dom_fixture.py
   ```

所有测试都不访问抖音、不触发真实发送。

---

## 🧩 代码约定

- 抖音 URL、选择器和超时常量集中放在 `app/douyin/const.py`，不要散落在业务代码里。
- 新增或修改发送路径时，必须保留“文字真实写入 + 发送 + 回读消息区确认”的成功校验。
- 涉及数据库同步的改动，请补充 `tests/test_db_sync.py` 断言，尤其是：
  - 50% 保护按同步前旧行数计算；
  - 抖音号抓取失败时保留旧抖音号；
  - 已启用好友的启用状态不被覆盖。
- 新增 Web 页面或接口时，请同步更新 README 的功能/配置说明。
- 提交信息尽量说明“改了什么、为什么改”，不要只写“update”。

---

## 🐛 报告 Bug

请尽量提供：

- 操作系统与 Python / 便携版版本；
- 复现步骤；
- 控制台日志（请先删除昵称、抖音号、Cookie、邮箱和授权码）；
- 相关截图（请先打码）；
- 是否使用无头模式、账号数量、好友数量。

---

## 🛡️ 安全问题

请阅读 [SECURITY.md](SECURITY.md)，不要在公开 Issue 中粘贴授权码、Cookie 或账号数据。安全问题优先走 GitHub Security Advisories 私下报告。

---

## 📄 许可证

提交贡献即表示你同意以本项目的 MIT License 发布你的贡献。
