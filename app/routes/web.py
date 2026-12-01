"""Web 页面路由。"""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from .. import db
from ..auth import admin_exists, current_user
from ..config import BASE_DIR

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def _render(request: Request, name: str, ctx: dict, active: str):
    ctx["active"] = active
    ctx["user"] = current_user(request)
    return templates.TemplateResponse(request, name, ctx)


@router.get("/setup", response_class=HTMLResponse)
def setup_page(request: Request):
    if admin_exists():
        return RedirectResponse("/login", status_code=302)
    return _render(request, "setup.html", {}, "setup")


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if not admin_exists():
        return RedirectResponse("/setup", status_code=302)
    return _render(request, "login.html", {}, "login")


@router.get("/", response_class=HTMLResponse)
def dashboard_page(request: Request):
    if not current_user(request):
        return RedirectResponse("/login", status_code=302)
    return _render(request, "dashboard.html", {}, "dashboard")


@router.get("/accounts", response_class=HTMLResponse)
def accounts_page(request: Request):
    if not current_user(request):
        return RedirectResponse("/login", status_code=302)
    rows = []
    for a in db.list_accounts():
        r = dict(a)
        r["svc_left"] = db.service_days_left(a)
        rows.append(r)
    return _render(request, "accounts.html",
                   {"accounts": rows, "today": db.today_sent_counts()}, "accounts")


@router.get("/account/{douyin_id}", response_class=HTMLResponse)
def account_detail_page(request: Request, douyin_id: str):
    """账号详情页 URL 使用账号抖音号（如 /account/<douyin_id>）；
    纯数字时兼容旧版按账号 ID 查询。"""
    if not current_user(request):
        return RedirectResponse("/login", status_code=302)
    acc = db.get_account_by_douyin_id(douyin_id)
    if not acc and douyin_id.isdigit():
        acc = db.get_account(int(douyin_id))
    if not acc:
        return RedirectResponse("/accounts", status_code=302)
    return _render(request, "account_detail.html",
                   {"acc": acc, "svc_left": db.service_days_left(acc),
                    "friends": db.list_friends(acc["id"])}, "accounts")


@router.get("/sends", response_class=HTMLResponse)
def sends_page(request: Request):
    if not current_user(request):
        return RedirectResponse("/login", status_code=302)
    return _render(request, "sends.html", {}, "sends")


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    if not current_user(request):
        return RedirectResponse("/login", status_code=302)
    return _render(request, "settings.html", {}, "settings")
