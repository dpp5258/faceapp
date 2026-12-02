"""账号接口 — backend/routers/auth.py

    POST /api/user/login      账号密码登录，签发令牌
    POST /api/user/register   注册（注册即 approved）
    GET  /api/user/profile    当前用户信息（需令牌）
    POST /api/user/logout     注销当前令牌
"""

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from backend.auth import current_user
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
    try:
        user = auth_service.login(body.username, body.password)
    except auth_service.AuthError as e:
        raise _auth_error(e)
    token = auth_service.issue_token(user['id'])
    return {'token': token, 'token_type': 'Bearer',
            'expires_in': auth_service.TOKEN_TTL_SECONDS, 'user': user}


@router.post("/register", summary="注册（注册即通过）")
def register(body: RegisterBody):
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
