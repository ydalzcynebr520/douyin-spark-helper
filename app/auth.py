"""管理员认证与会话（签名 cookie）。"""

from itsdangerous import URLSafeTimedSerializer

from . import db
from .config import get_secret_key
from .security import hash_password, verify_password

COOKIE_NAME = "xh_session"
MAX_AGE = 7 * 24 * 3600


def _ser():
    return URLSafeTimedSerializer(get_secret_key().decode("utf-8"), salt="admin-session")


def admin_exists() -> bool:
    return db.admin_exists()


def create_admin(username: str, password: str):
    db.create_admin(username, hash_password(password))


def verify_login(username: str, password: str) -> bool:
    user = db.get_admin(username)
    if not user:
        return False
    return verify_password(password, user["password_hash"])


def make_token(username: str) -> str:
    return _ser().dumps({"u": username})


def verify_token(token: str):
    try:
        data = _ser().loads(token, max_age=MAX_AGE)
        return data.get("u")
    except Exception:
        return None


def current_user(request):
    """从请求 cookie 解析当前登录管理员（web 与 api 共用）。"""
    token = request.cookies.get(COOKIE_NAME)
    return verify_token(token) if token else None
