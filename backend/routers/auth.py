"""账号接口 — backend/routers/auth.py

    POST /api/user/login      账号密码登录，签发令牌
    POST /api/user/register   注册（注册即 approved）
    GET  /api/user/profile    当前用户信息（需令牌）
    POST /api/user/logout     注销当前令牌
"""

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from backend.auth import current_user, is_admin_role, reject_admin_remote
from services import auth_service

router = APIRouter(prefix="/api/user", tags=["auth"])


class LoginBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=32)
    password: str = Field(..., min_length=1, max_length=64)


class RegisterBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=6)
    password: str = Field(..., min_length=6, max_length=20)
    phone: Optional[str] = None


def _auth_error(e: auth_service.AuthError) -> HTTPException:
    status = 401 if e.code in {'USER_NOT_FOUND', 'BAD_PASSWORD', 'MISSING_CREDENTIALS'} else 400
    if e.code == 'ACCOUNT_DISABLED':
        status = 403
    return HTTPException(status, detail={'code': e.code, 'message': e.message})


@router.post("/login", summary="登录并获取令牌")
def login(body: LoginBody):
    """账号密码登录。

    ⚠️ **管理员账号一律拒签令牌**（403 ADMIN_LOCAL_ONLY）。
    桌面端的管理员登录是本地直连 SQLite、不经过本接口，因此不受影响；
    手机端只走本接口，所以管理员在手机上永远拿不到令牌。

    为什么先校验密码再拦角色、而不是先查角色：
      先走完 `auth_service.login()` 才能保留原有的密码自动升级（明文→PBKDF2）
      与状态校验行为，管理员账号也能借一次登录把旧明文口令洗成哈希。
      代价只是"密码正确才会收到 403"，而该账号本来就进不来，不构成额外泄露。
    """
    try:
        user = auth_service.login(body.username, body.password)
    except auth_service.AuthError as e:
        raise _auth_error(e)
    if is_admin_role(user.get('role')):
        reject_admin_remote()
    token = auth_service.issue_token(user['id'])
    return {'token': token, 'token_type': 'Bearer',
            'expires_in': auth_service.TOKEN_TTL_SECONDS, 'user': user}


@router.post("/register", summary="注册（注册即通过）")
def register(body: RegisterBody):
    """注册。`auth_service.register()` 写死 role='user'，注册不出管理员。"""
    try:
        user = auth_service.register(body.username, body.password, body.phone)
    except auth_service.AuthError as e:
        raise _auth_error(e)
    token = auth_service.issue_token(user['id'])
    return {'token': token, 'user': user}


@router.get("/profile", summary="当前用户信息")
def profile(user: dict = Depends(current_user)):
    stats = {}
    try:
        from services import history_service
        stats = history_service.stats(user['id'])
    except Exception as e:                                  # noqa: BLE001
        stats = {'error': str(e)}
    return {'user': user, 'stats': stats}


@router.post("/logout", summary="注销当前令牌")
def logout(authorization: Optional[str] = Header(default=None)):
    token = authorization.split(None, 1)[1] if authorization and ' ' in authorization else None
    return {'ok': auth_service.revoke_token(token)}
