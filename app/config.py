"""路径常量与配置读写（settings 表 + 默认值 + 首次初始化）。"""

import os
import threading
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
# 可用 XH_DATA_DIR 指定数据目录（便携包/测试/多实例场景），默认项目内 data/
_env_data_dir = (os.environ.get("XH_DATA_DIR") or "").strip()
DATA_DIR = Path(_env_data_dir).expanduser().resolve() if _env_data_dir else BASE_DIR / "data"
ACCOUNTS_DIR = DATA_DIR / "accounts"
LOGS_DIR = DATA_DIR / "logs"
DB_PATH = DATA_DIR / "douyin.db"
SECRET_FILE = DATA_DIR / "secret.key"

# 默认配置（页面可修改；smtp_password 默认值在 ensure_default_settings 中写入）
DEFAULT_SETTINGS = {
    "web_port": "8010",
    "scheduler_enabled": "1",
    "check_interval_min": "60",
    "global_message_template": "🔥",
    "friend_interval_min": "5",
    "friend_interval_max": "10",
    "max_concurrent_accounts": "3",
    "retry_times": "2",
    "load_more_rounds": "30",
    "headless": "1",
    "skip_if_sent_today": "1",
    "smtp_host": "smtp.qq.com",
    "smtp_port": "465",
    "smtp_ssl": "1",
    "smtp_user": "",
    "smtp_password": "",
    "smtp_from_name": "抖音续火花助手",
    "report_enabled": "1",
    "report_recipients": "",
    "user_agent": "",
    "proxy": "",
}

_lock = threading.Lock()


def ensure_dirs():
    for d in (DATA_DIR, ACCOUNTS_DIR, LOGS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def get_secret_key() -> bytes:
    """本地签名/混淆密钥（首次生成并保存）。"""
    ensure_dirs()
    if not SECRET_FILE.exists():
        SECRET_FILE.write_text(os.urandom(32).hex(), encoding="utf-8")
    return SECRET_FILE.read_text(encoding="utf-8").strip().encode("utf-8")


def _db():
    from . import db  # 延迟导入避免循环
    return db


def get_setting(key: str, default=None):
    v = _db().get_setting(key)
    if v is None:
        v = DEFAULT_SETTINGS.get(key, default)
    return v


def set_setting(key: str, value):
    _db().set_setting(key, value)


def get_int(key: str, default: int = 0) -> int:
    try:
        return int(get_setting(key, default))
    except Exception:
        return default


def all_settings() -> dict:
    merged = dict(DEFAULT_SETTINGS)
    merged.update(_db().all_settings())
    return merged


def ensure_default_settings():
    """首次启动写入默认值。

    注意：SMTP 发件邮箱/授权码/收件人默认留空，由使用者在“系统设置”页自行填写。
    部署到别人电脑时不会带出本机邮箱凭据（打包脚本也会排除 data/ 目录）。
    """
    get_secret_key()  # 确保首次启动生成本机密钥
    stored = _db().all_settings()
    for k, v in DEFAULT_SETTINGS.items():
        if k not in stored:
            _db().set_setting(k, v)
