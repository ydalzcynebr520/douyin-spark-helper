# 贡献指南

感谢你愿意改进这个项目。

## 提交前

1. 不要提交 `data/`、`.venv/`、`build/`、`dist/`、`.creative-design/` 或个人账号截图。
2. 运行语法检查和数据层测试：

   ```bat
   .venv\Scripts\python.exe -m compileall app main.py tools tests
   .venv\Scripts\python.exe tests\test_db_sync.py
   ```

3. 改动抖音页面解析逻辑时，额外运行 DOM 夹具测试（需要 Windows + Microsoft Edge）：

   ```bat
   .venv\Scripts\python.exe tests\test_dom_fixture.py
   ```

## 代码约定

- 抖音页面选择器集中放在 `app/douyin/const.py`，不要散落在业务代码里。
- 新增或修改发送路径时，必须保留“真实写入 + 发送后回读消息区”的成功校验。
- 涉及数据库同步的改动，请补充 `tests/test_db_sync.py` 的断言，尤其是 50% 保护、旧抖音号保留、启用状态保留。
- 提交信息尽量说明“改了什么、为什么改”。

## 安全问题

请阅读 [SECURITY.md](SECURITY.md)，不要在公开 Issue 中粘贴授权码、Cookie 或账号数据。
