"""账号接口 — backend/routers/auth.py

    POST  /api/user/login      账号密码登录，签发令牌
    POST  /api/user/register   注册（注册即 approved）
    GET   /api/user/profile    当前用户信息（需令牌）
    PATCH /api/user/profile    改用户名 / 手机号（需令牌）
    POST  /api/user/password   改密码（需令牌；改完旧令牌全部失效）
    POST  /api/user/logout     注销当前令牌

为什么这里只有"表皮"：
    校验、查重、审计都在 `services/user_service.py` 与 `services/auth_service.py`。
    桌面端（已归档到 tag `desktop-final`）当时调的也是同一份实现。
    （见 CONTRIBUTING.md 第 1 节：业务只写在 services/，宿主只做表皮。）
"""

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from backend.auth import current_user, is_admin_role, reject_admin_remote
from services import auth_service, user_service

router = APIRouter(prefix="/api/user", tags=["auth"])


def _client_hints(request: Optional[Request]) -> dict:
    """取 UA / IP 记进会话行 —— 出问题时能回答"这个会话是哪台设备开的"。

    只是**排查线索**，不参与任何鉴权判断：UA 可伪造、IP 在 NAT 后也不唯一。
    """
    if request is None:
        return {}
    ua = (request.headers.get('user-agent') or '')[:200] or None
    ip = request.client.host if request.client else None
    return {'ua': ua, 'ip': ip}


class LoginBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=32)
    password: str = Field(..., min_length=1, max_length=64)


class RegisterBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=6)
    password: str = Field(..., min_length=6, max_length=20)
    phone: Optional[str] = None


class ChangePasswordBody(BaseModel):
    old_password: str = Field(..., min_length=1, max_length=64)
    new_password: str = Field(..., min_length=6, max_length=20)


class UpdateProfileBody(BaseModel):
    """两个字段都可选，但**至少要给一个**；`phone` 传空串表示解绑。"""

    username: Optional[str] = Field(default=None, max_length=64)
    phone: Optional[str] = Field(default=None, max_length=32)


def _auth_error(e: auth_service.AuthError) -> HTTPException:
    status = 401 if e.code in {'USER_NOT_FOUND', 'BAD_PASSWORD', 'MISSING_CREDENTIALS'} else 400
    if e.code == 'ACCOUNT_DISABLED':
        status = 403
    return HTTPException(status, detail={'code': e.code, 'message': e.message})


def _user_error(e: user_service.UserError) -> HTTPException:
    """资料类错误。

    `USERNAME_TAKEN` 用 **400** 而不是 409 —— 与注册接口保持同一口径
    （注册那边也是 400 + 同一个 code），客户端不必为两处写两套分支。
    """
    status = 404 if e.code == 'USER_NOT_FOUND' else 400
    return HTTPException(status, detail={'code': e.code, 'message': e.message})


@router.post("/login", summary="登录并获取令牌")
def login(body: LoginBody, request: Request):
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
        user = auth_service.login(body.username, body.password, ua=_client_hints(request)['ua'])
    except auth_service.AuthError as e:
        raise _auth_error(e)
    if is_admin_role(user.get('role')):
        reject_admin_remote()
    token = auth_service.issue_token(user['id'], **_client_hints(request))
    return {'token': token, 'token_type': 'Bearer',
            'expires_in': auth_service.TOKEN_TTL_SECONDS, 'user': user}


@router.post("/register", summary="注册（注册即通过）")
def register(body: RegisterBody, request: Request):
    """注册。`auth_service.register()` 写死 role='user'，注册不出管理员。"""
    try:
        user = auth_service.register(body.username, body.password, body.phone)
    except auth_service.AuthError as e:
        raise _auth_error(e)
    token = auth_service.issue_token(user['id'], **_client_hints(request))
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


@router.patch("/profile", summary="修改用户名 / 手机号（需登录）")
def update_profile(body: UpdateProfileBody, user: dict = Depends(current_user)):
    """只改**自己**的资料（`user_id` 取自令牌，不接受客户端指定别人）。

    - `username`：2–20 位，重名会被拒
    - `phone`：11 位，传 `""` 表示解绑
    - 两个都不给 → 400 `NOTHING_TO_UPDATE`（避免"以为改了其实没改"）
    """
    if body.username is None and body.phone is None:
        raise HTTPException(400, detail={
            'code': 'NOTHING_TO_UPDATE',
            'message': '请至少提供一个要修改的字段（username 或 phone）',
        })

    changed = []
    try:
        if body.username is not None:
            user_service.update_username(user['id'], body.username)
            changed.append('username')
        if body.phone is not None:
            user_service.update_phone(user['id'], body.phone)
            changed.append('phone')
        fresh = user_service.get_profile(user['id'])
    except user_service.UserError as e:
        raise _user_error(e)

    return {'ok': True, 'changed': changed, 'user': fresh}


@router.post("/password", summary="修改密码（需登录）")
def change_password(body: ChangePasswordBody, request: Request,
                    user: dict = Depends(current_user)):
    """改密码。

    `auth_service.change_password()` 会 **递增 token_version 并作废该用户所有令牌**，
    所以这里改完必须**重新签发一个令牌**返回，否则客户端立刻被踢下线（体验很差）。

    语义上仍然是安全的：旧令牌（包括攻击者手里的）因为版本号对不上而全部失效，
    新签发的这个带着新版本号 —— 只有调用方拿得到。
    """
    try:
        auth_service.change_password(user['id'], body.old_password, body.new_password)
    except auth_service.AuthError as e:
        raise _auth_error(e)

    token = auth_service.issue_token(user['id'], **_client_hints(request))
    return {
        'ok': True,
        'message': '密码已修改，其它设备上的登录已失效',
        'token': token,
        'token_type': 'Bearer',
        'expires_in': auth_service.TOKEN_TTL_SECONDS,
    }


@router.post("/logout", summary="注销当前令牌")
def logout(authorization: Optional[str] = Header(default=None)):
    token = authorization.split(None, 1)[1] if authorization and ' ' in authorization else None
    uid = auth_service.resolve_token(token)
    revoked = auth_service.revoke_token(token)
    if uid and revoked:
        auth_service._log('logout', uid, '')
    return {'ok': revoked}
