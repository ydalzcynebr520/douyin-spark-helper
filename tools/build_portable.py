"""构建“免安装便携版”发行包：内置 Python 运行时 + 全部依赖，目标电脑无需安装 Python。

用法（在项目根目录）：
    python tools\\build_portable.py
或指定运行时：
    python tools\\build_portable.py --runtime build\\py313 --out dist

运行时获取（本机执行一次即可）：
    py install -t build\\py313 3.13

产物：
    dist\\续火花助手\\            可直接双击“启动.bat”
    dist\\续火花助手-便携版.zip    发给别人解压即用
"""

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_DIRS = ("app", "templates", "static")
APP_FILES = ("main.py", "requirements.txt", "README.md", "CHANGELOG.md", "CONTRIBUTING.md", "LICENSE", "SECURITY.md")


def _ignore_runtime(_dir, names):
    ignored = set()
    for name in names:
        if name in ("Doc", "include", "libs", "tcl", "test", "tkinter", "idlelib", "turtledemo", "__pycache__"):
            ignored.add(name)
    return ignored


def _ignore_code(_dir, names):
    return {n for n in names if n == "__pycache__" or n.endswith((".pyc", ".pyo"))}


def _copytree(src: Path, dst: Path, ignore):
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=ignore)


def _write_text(path: Path, text: str):
    path.write_text(text, encoding="utf-8", newline="\n")


def build(runtime: Path, out_dir: Path, name: str, make_zip: bool):
    if not (runtime / "python.exe").exists():
        raise SystemExit(
            f"未找到 Python 运行时：{runtime}\\python.exe\n"
            f"请先执行：py install -t {runtime} 3.13"
        )
    target = out_dir / name
    if target.exists():
        print(f"[1/6] 清理旧目录：{target}")
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)

    print("[2/6] 复制 Python 运行时 ...")
    _copytree(runtime, target / "runtime", _ignore_runtime)

    print("[3/6] 复制程序代码 ...")
    for d in APP_DIRS:
        _copytree(ROOT / d, target / d, _ignore_code)
    for f in APP_FILES:
        shutil.copy2(ROOT / f, target / f)
    (target / "data").mkdir(exist_ok=True)
    (target / "data" / "logs").mkdir(exist_ok=True)

    py = target / "runtime" / "python.exe"
    print("[4/6] 安装依赖到便携运行时（需要联网，约 1~3 分钟）...")
    cmd = [str(py), "-m", "pip", "install", "--disable-pip-version-check",
           "--no-warn-script-location", "-r", str(target / "requirements.txt")]
    proc = subprocess.run(cmd, cwd=str(target), text=True)
    if proc.returncode != 0:
        raise SystemExit("依赖安装失败，请检查网络后重试")

    print("[5/6] 校验依赖导入 ...")
    check = ("import fastapi, uvicorn, jinja2, playwright, apscheduler, itsdangerous, sqlite3; "
             "print('deps ok')")
    proc = subprocess.run([str(py), "-c", check], cwd=str(target), text=True,
                          capture_output=True)
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr)
        raise SystemExit("便携包依赖校验失败")
    print("      " + (proc.stdout or "").strip())

    print("[6/6] 写入启动脚本与使用说明 ...")
    _write_text(target / "启动.bat", r"""@echo off
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist "runtime\python.exe" (
  echo [ERROR] runtime folder missing or incomplete. Please extract the full zip again.
  pause
  exit /b 1
)
echo Starting Douyin Spark Helper...
echo The browser will open automatically on first start.
echo Close this window or press Ctrl+C to stop the service.
"runtime\python.exe" main.py
echo.
echo Service stopped. Press any key to close.
pause
""")
    _write_text(target / "使用说明.txt", r"""抖音续火花助手（便携版）

一、启动
1. 将整个文件夹解压到任意位置（路径不要含特殊符号即可，不要只复制 exe/bat）。
2. 双击“启动.bat”。浏览器会自动打开 http://127.0.0.1:8010
3. 首次使用先创建管理员账号，然后登录。
4. 账号管理 → 添加账号 → 在弹出的 Edge 窗口里扫码/验证码登录。

二、环境要求
- Windows 10 / 11（64 位）
- 已安装 Microsoft Edge（系统自带即可）
- 不需要安装 Python，运行时不联网（登录抖音、发邮件时才联网）

三、数据与迁移
- data\ 目录保存数据库、管理员密码、每个账号的浏览器登录态和日志，请勿删除。
- 迁移到新电脑时，复制整个文件夹（含 data）即可保留账号登录态。
- 把软件发给别人时，请重新解压一份原始包，不要带上自己的 data 目录。

四、常见问题
- 端口被占用：程序会自动改用下一个可用端口，控制台会打印实际地址。
- 登录后一直转圈：确认已在弹出的 Edge 窗口中完成登录；登录成功后窗口会自动关闭。
- 同步不到好友：确认账号已登录且聊天页能正常显示会话；失败时 data\debug\ 会保存诊断截图。
- 邮件报告：在“系统设置”里填写 QQ 邮箱 SMTP 授权码后才能发送。

五、提醒
本工具仅用于本人账号的日常维护，请合理设置发送频率并遵守平台规则，风险自担。
""")

    total = sum(p.stat().st_size for p in target.rglob("*") if p.is_file())
    print(f"      便携目录：{target}")
    print(f"      目录大小：{total / 1024 / 1024:.1f} MB")

    # 压缩前先审计目录，避免把测试时生成的 data/、数据库或密钥打进发行包
    sys.path.insert(0, str(ROOT / "tools"))
    from audit_release import audit as audit_release

    if audit_release(target) != 0:
        raise SystemExit("发布审计未通过，已停止打包")

    if make_zip:
        zip_base = out_dir / f"{name}-便携版"
        zip_path = zip_base.with_suffix(".zip")
        if zip_path.exists():
            zip_path.unlink()
        print("      正在压缩（约 1~2 分钟）...")
        archive = shutil.make_archive(str(zip_base), "zip", root_dir=str(out_dir), base_dir=name)
        size = Path(archive).stat().st_size / 1024 / 1024
        print(f"      压缩包：{archive}（{size:.1f} MB）")
        if audit_release(Path(archive)) != 0:
            Path(archive).unlink(missing_ok=True)
            raise SystemExit("发布审计未通过，已删除不安全的 zip")
    return target


def main():
    ap = argparse.ArgumentParser(description="构建抖音续火花助手便携版")
    ap.add_argument("--runtime", default=str(ROOT / "build" / "py313"),
                    help="Python 3.13 运行时目录（默认 build/py313）")
    ap.add_argument("--out", default=str(ROOT / "dist"), help="输出目录（默认 dist）")
    ap.add_argument("--name", default="续火花助手", help="产物目录名")
    ap.add_argument("--no-zip", action="store_true", help="只生成目录，不压缩")
    args = ap.parse_args()

    started = time.time()
    build(Path(args.runtime), Path(args.out), args.name, not args.no_zip)
    print(f"完成，用时 {time.time() - started:.0f} 秒")


if __name__ == "__main__":
    main()
