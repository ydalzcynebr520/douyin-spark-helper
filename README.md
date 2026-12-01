# 🔥 抖音自动续火花助手 (Douyin Spark Helper) 🎉

一个跑在本机的抖音续火花工具：**多账号隔离、Playwright 自动登录与发送、好友/群聊同步、定时调度、邮件报告、Web 控制台**，并提供内置 Python 的免安装便携版。

> 💡 数据只保存在本机 `data/`，便携包和 GitHub 仓库都不包含账号登录态、数据库或 SMTP 授权码。

[![Release](https://img.shields.io/badge/Release-v1.0.0-ff6b35?style=flat-square)](https://github.com/ydalzcynebr520/douyin-spark-helper/releases)
[![License](https://img.shields.io/badge/License-MIT-2ea44f?style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078d4?style=flat-square)](#-系统兼容性-)

---

## 💡 新手推荐：直接下载便携版（最省事）🚀

如果你不想折腾 Python 和依赖：

1. 打开 [Releases](https://github.com/ydalzcynebr520/douyin-spark-helper/releases)，下载 `douyin-spark-helper-v1.0.0-portable.zip`。
2. 解压到任意文件夹（路径尽量不要含特殊符号）。
3. 双击 `启动.bat`，浏览器会自动打开 `http://127.0.0.1:8010`。
4. 首次使用创建管理员账号 → 添加抖音账号 → 在弹出的 Edge 窗口里扫码/验证码登录。

便携版已内置 **Python 3.13** 和全部依赖，目标电脑**不需要安装 Python**，只需要 Windows 10/11 64 位和 Microsoft Edge。

> 🤖 也可以把仓库地址发给豆包（电脑版）、WorkBuddy 等能操作电脑的 AI，让它帮你完成下载、解压和首次启动。

---

## ✨ 功能特性 🎯

### 🔥 核心功能

- 🔥 **自动续火花**：按设定间隔自动给勾选的好友/群聊发送消息，尽量维持每日互动。
- 👥 **多账号隔离**：每个抖音账号使用独立的 Edge 登录态和浏览器 profile，互不串号。
- 🔍 **好友/群聊同步**：从创作者平台聊天页抓取会话列表，支持昵称、抖音号、群聊类型。
- 🧹 **智能去重**：优先按会话 ID 去重，同名好友不会互相覆盖；抖音号抓取失败时保留旧值。
- 🛡️ **同步保护**：一次只扫到少量会话时触发 50% 保护，避免误删全部好友。
- 📝 **随机消息模板**：全局模板 + 每账号模板，每行一条，发送时随机选择。
- ⏰ **定时调度**：启动即补发一轮，之后每 N 分钟自动检查；支持服务到期自动停止。
- 📧 **邮件报告**：QQ 邮箱 SMTP 报告，支持全局收件人和每账号单独收件人；未配置时静默跳过。

### 🎮 Web 控制台

- 🖥️ **控制台**：运行时长、调度器状态、启用账号数、最近运行、实时日志。
- 📊 **发送明细**：按日期/账号/状态筛选，支持导出 CSV。
- 🧑‍💻 **账号详情**：登录、退出登录态、同步好友、单账号执行、单好友发送、批量操作。
- 🌗 **深浅色主题**：跟随系统或手动切换。
- 🔔 **实时反馈**：WebSocket 日志、操作提示、账号状态徽章。

### 🛡️ 稳定性与安全

- ✅ **真实发送校验**：消息必须写入输入框并发送成功，再回读消息区确认，避免“假成功”。
- 🎯 **会话归属校验**：点击会话后校验顶部昵称，避免把消息发到错误好友。
- 🔐 **登录身份保护**：重新登录抓不到昵称/抖音号时，不覆盖数据库里的旧身份。
- 🧱 **账号级锁**：登录、同步、发送、单发共用同一把账号锁，避免两个 Edge 进程抢同一个 profile。
- 🧾 **本地数据**：SQLite、`secret.key`、账号 profile、日志全部在 `data/`，不上传云端。
- 🧹 **发布审计**：便携包构建前后自动扫描 `data/`、数据库、密钥、日志和硬编码邮箱凭据。

---

## 📦 快速开始 🚀

### 方式一：便携版（推荐给普通用户）⭐

1. 下载并解压 `douyin-spark-helper-v1.0.0-portable.zip`。
2. 双击 `启动.bat`。
3. 浏览器打开 `http://127.0.0.1:8010`。
4. 首次进入先创建管理员账号。
5. 账号管理 → 添加账号 → 在 Edge 窗口完成登录。
6. 账号详情 → 同步好友/群聊 → 勾选目标 → 立即执行或等待定时任务。

### 方式二：源码运行（适合开发和二次修改）🛠️

```bat
setup.bat
start.bat
```

`setup.bat` 会自动查找 Python 3.10+，在项目内创建 `.venv` 并安装依赖；`start.bat` 启动 Web 服务。

> ⚠️ `.venv` 不能直接跨电脑复制。`pyvenv.cfg` 记录的是创建时的 Python 绝对路径，换机后请在目标电脑重新运行 `setup.bat`。

### 方式三：自己构建便携包 📦

```bat
.venv\Scripts\python.exe tools\build_portable.py
```

产物：

- `dist\续火花助手\`：可直接运行的免安装目录
- `dist\续火花助手-便携版.zip`：发给别人解压即用

构建脚本会复制 Python 运行时、安装依赖、校验导入，并在压缩前后各执行一次隐私审计。

---

## 🧭 使用流程 🗺️

```text
创建管理员
   ↓
添加抖音账号 → Edge 扫码/验证码登录
   ↓
同步好友/群聊（可重复同步，保留启用状态）
   ↓
勾选要续火花的好友/群聊
   ↓
立即执行 / 定时自动执行
   ↓
发送成功回读校验 → 写入发送明细 → 邮件报告
```

### 首次使用

1. **创建管理员**：第一次打开 Web 页面时设置用户名和密码。
2. **添加账号**：账号管理页点击“添加账号并登录”。
3. **完成登录**：在弹出的 Edge 窗口中扫码或输入验证码；遇到滑块请手动完成。
4. **同步好友**：账号详情页点击“同步好友 / 群聊”，首次可能需要 1~3 分钟。
5. **勾选目标**：在好友列表勾选需要续火花的好友/群聊。
6. **执行**：控制台“立即执行全部账号”，或账号详情页“立即执行该账号”。

---

## ⚙️ 主要配置 ⚙️

| 配置 | 说明 | 默认 |
|---|---|---|
| Web 端口 | 修改后重启生效 | `8010` |
| 全局调度 | 关闭后不再自动检查 | 开启 |
| 自动检查间隔 | 启动即检查一轮，之后每 N 分钟一轮 | `60` 分钟 |
| 全局消息模板 | 每行一条，发送时随机选一条 | `🔥` |
| 好友发送间隔 | 随机秒数，降低风控风险 | `5~10` 秒 |
| 最大并发账号 | 同时执行的账号上限 | `3` |
| 失败重试 | 单好友发送失败后的重试次数 | `2` |
| 当天已发则跳过 | 检测到当天已发就跳过 | 开启 |
| SMTP 邮件 | QQ 邮箱 `smtp.qq.com:465` SSL + 授权码 | 留空，自行填写 |
| 报告收件人 | 多个用分号 `;` 分隔 | 留空，不发送 |

SMTP 授权码在 QQ 邮箱「设置 → 账号 → 开启 SMTP」获取，只保存在本机 `data/`，不会写入源码或便携包。未配置 SMTP 时，发送任务照常执行，只是不发送报告邮件。

---

## 📁 目录结构 🗂️

```text
douyin-spark-helper/
├── 🚀 main.py                  # 服务入口（支持 XH_PORT / XH_DATA_DIR / XH_NO_BROWSER）
├── 📄 setup.bat                # 创建虚拟环境并安装依赖
├── 📄 start.bat                # 启动 Web 服务
├── 📦 打包.bat                 # 构建便携版
├── 🧠 app/                     # 后端：配置、数据库、认证、调度、执行、邮件
│   ├── 🤖 douyin/              # Playwright 登录、好友同步、消息发送
│   └── 🌐 routes/              # Web 页面与 JSON API
├── 🎨 templates/               # Jinja2 页面
├── 🖼️ static/                  # 前端 JS / CSS
├── 🧪 tests/                   # 离线 DB / DOM 回归测试
├── 🛠️ tools/                   # 便携包构建、发布审计
├── 🔒 data/                   # 本地私密数据：数据库、密钥、登录态、日志（不提交）
├── 🧱 build/                  # 打包用 Python 运行时（本地生成，不提交）
├── 📦 dist/                   # 便携包产物（本地生成，不提交）
└── 🐍 .venv/                  # 本机开发虚拟环境（本地生成，不提交）
```

---

## 🖥️ 系统兼容性 🖥️

- ✅ **Windows 10/11 64 位**：已测试。
- ✅ **Microsoft Edge**：登录和自动化使用系统自带 Edge，无需额外安装 Chrome。
- ✅ **免安装便携版**：不需要 Python。
- 🛠️ **源码运行**：Python 3.10+，推荐 3.13。
- ⚠️ macOS / Linux 未做适配；Playwright 启动参数和登录窗口按 Windows Edge 设计。

---

## 🧪 测试与开发 🧪

```bat
.venv\Scripts\python.exe -m compileall app main.py tools tests
.venv\Scripts\python.exe tests\test_db_sync.py
.venv\Scripts\python.exe tests\test_dom_fixture.py
```

- `test_db_sync.py`：验证同步 50% 保护、旧抖音号保留、启用状态保留。
- `test_dom_fixture.py`：用本地 HTML 夹具验证会话行昵称解析、会话 ID 提取、行定位和会话头部昵称读取；需要 Windows + Edge。
- 所有测试都不访问抖音、不触发真实发送。

更多说明见 [tests/README.md](https://github.com/ydalzcynebr520/douyin-spark-helper/blob/main/tests/README.md) 和 [CONTRIBUTING.md](CONTRIBUTING.md)。

---

## 🛡️ 安全与隐私 🔒

- `data/douyin.db`：管理员密码哈希、账号信息、好友列表、发送记录、SMTP 配置。
- `data/secret.key`：本地加密/签名密钥。
- `data/accounts/`：每个账号的 Edge 登录态（Cookie、Local Storage、浏览器 profile）。
- `data/logs/`、`data/debug/`：运行日志、失败截图和 HTML，可能包含昵称和页面内容。

以上内容全部被 `.gitignore` 排除，禁止提交到 GitHub、网盘或聊天群。便携包只包含代码和空 `data/` 目录；构建时会自动审计，发现数据库、密钥、日志或邮箱凭据就停止打包。

安全问题请按 [SECURITY.md](SECURITY.md) 私下报告，不要在公开 Issue 粘贴授权码、Cookie 或账号截图。

---

## 📋 更新日志 📝

### 🆕 v1.0.0（2026-12-01）🚀

首个公开版本，包含：

- 虚拟环境可移植性修复：`setup.bat` 校验 `.venv`，路径失效自动重建。
- 好友同步修复：首屏轮询最长 40 秒；多选择器 + 文本兜底解析昵称；会话 ID 去重。
- 同步安全：50% 保护按同步前旧行数计算；抖音号抓取失败保留旧抖音号。
- 发送安全：发送前校验会话头部昵称；发送后回读消息区确认消息真实存在。
- 登录保护：身份抓取失败不覆盖数据库旧值。
- SMTP 清理：默认发件邮箱、授权码、收件人全部留空；未配置时静默跳过报告。
- 批处理修复：`setup.bat` / `start.bat` / `打包.bat` 改为纯 ASCII，避免 GBK 截断。
- 便携部署：新增 `tools/build_portable.py`，内置 Python 3.13 运行时和全部依赖。
- 发布审计：新增 `tools/audit_release.py`，压缩前后扫描个人数据和邮箱凭据。
- 文档与开源：README、SECURITY、CONTRIBUTING、离线测试和 MIT LICENSE。

完整历史记录见 [CHANGELOG.md](CHANGELOG.md)。

---

## ❓ 常见问题 ❓

**Q：便携版双击没反应？**  
确认解压的是完整 zip，且 `runtime\python.exe` 存在；不要只复制 `启动.bat`。Windows 可能给下载的 zip 加锁，右键压缩包 → 属性 → 解除锁定后再解压。

**Q：提示端口被占用？**  
程序会自动尝试下一个可用端口，控制台会打印实际地址；也可以用环境变量 `XH_PORT` 临时指定。

**Q：同步不到好友？**  
确认账号已登录、聊天页能正常显示会话。程序会等待最多 40 秒；仍失败时查看 `data\debug\` 下的截图和 HTML，并对照日志里的“扫描/识别”数量。

**Q：登录后一直转圈？**  
确认已经在弹出的 Edge 窗口中完成登录；登录成功后窗口会自动关闭。

**Q：邮件发不出去？**  
检查 SMTP 主机 `smtp.qq.com`、端口 `465`、SSL 开启、发件邮箱和授权码；QQ 邮箱需要先开启 SMTP 服务。未配置时不会报错，只是不发送报告。

**Q：会不会把我的数据发给别人？**  
不会。便携包只包含代码和空的 `data/`，不会打包 `douyin.db`、`secret.key`、账号登录态、日志或 SMTP 授权码；GitHub 仓库也只提交源码。

---

## 🙏 致谢 💖

- [FastAPI](https://fastapi.tiangolo.com/)：Web API 与路由。
- [Playwright](https://playwright.dev/python/)：Edge 自动化、登录态与页面操作。
- [APScheduler](https://apscheduler.readthedocs.io/)：定时调度。
- [Jinja2](https://jinja.palletsprojects.com/)：页面模板。
- 感谢 [SparkFlow](https://github.com/cosinXx/DouyinAuto-SparkFlow) 的界面与文档风格参考。

---

## ⚠️ 免责声明 📜

1. 本项目仅供**个人学习和技术研究**，请勿用于商业用途、恶意刷量或违反抖音平台规则的行为。
2. 使用本工具产生的一切风险（包括但不限于账号限流、封禁、处罚）由使用者自行承担。
3. 本项目通过 Playwright 模拟人工操作，不涉及破解、入侵抖音系统；使用者需遵守《抖音用户服务协议》及相关法律法规。
4. 请合理控制发送频率，建议只用于个人少量好友的火花维系。

---

## 📄 开源协议 📜

本项目基于 **MIT License** 开源，详见 [LICENSE](LICENSE)。你可以自由使用、修改和分发，但请保留版权声明。

---

## 🔗 相关链接 🔗

- 🏠 仓库主页：<https://github.com/ydalzcynebr520/douyin-spark-helper>
- 📦 最新便携版：[Releases](https://github.com/ydalzcynebr520/douyin-spark-helper/releases)
- 🐛 问题反馈：[Issues](https://github.com/ydalzcynebr520/douyin-spark-helper/issues)
- 🛡️ 安全报告：[SECURITY.md](SECURITY.md)
