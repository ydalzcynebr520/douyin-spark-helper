"""入口：初始化 → 启动 uvicorn → 打开浏览器。"""

import os
import socket
import sys
import threading
import webbrowser

import uvicorn

from app import db
from app.config import ensure_default_settings, ensure_dirs, get_setting, set_setting


def _pick_port(preferred: int, tries: int = 50):
    """在 preferred 起连续 tries 个端口里找可用端口；全被占用返回 None。"""
    preferred = max(1, min(65535, int(preferred)))
    for port in range(preferred, min(65536, preferred + tries)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return None


def main():
    ensure_dirs()
    db.init_db()
    ensure_default_settings()
    from app.server import app

    # 环境变量优先（便携包/测试可用 XH_PORT=18010 指定，不改数据库）
    env_port = (os.environ.get("XH_PORT") or "").strip()
    if env_port.isdigit():
        port = int(env_port)
        fixed_port = True
    else:
        port = int(get_setting("web_port", "8010") or 8010)
        fixed_port = False
    used = _pick_port(port)
    if used is None:
        print(f"[续火花助手] 端口 {port} 起连续 50 个端口均被占用，请修改系统设置中的 Web 端口")
        sys.exit(1)
    if used != port and not fixed_port:
        set_setting("web_port", str(used))
        print(f"[续火花助手] 端口 {port} 被占用，已改用 {used}", flush=True)
    url = f"http://127.0.0.1:{used}"
    if (os.environ.get("XH_NO_BROWSER") or "") != "1":
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    print(f"[续火花助手] 服务已启动：{url}", flush=True)
    print("[续火花助手] 按 Ctrl+C 停止服务", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=used, log_level="warning")


if __name__ == "__main__":
    main()
