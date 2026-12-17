"""管理接口 — backend/routers/admin.py

    POST   /api/admin/login                 管理员登录（仅本机回环，签发管理员令牌）
    POST   /api/admin/logout                注销当前管理员令牌

    GET    /api/admin/users                 账号列表（分页 / 搜索 / 角色状态筛选）+ 统计
    POST   /api/admin/users                 建账号（不给密码就生成随机强口令）
    GET    /api/admin/users/{id}            账号详情（资料 + 计数 + 最近日志）
    PATCH  /api/admin/users/{id}            改别人的资料 / 角色 / 状态
    POST   /api/admin/users/{id}/password   重置密码（旧会话全部作废）

    GET    /api/admin/endpoints             接口清单（方法/路径/摘要/是否需要登录）
    GET    /api/admin/system                系统状态 + 全站计数 + 算法版本分布
    GET    /api/admin/logs                  用户日志（分类：登录 / 操作 / 灯塔）
    GET    /api/admin/logs/summary          日志分类与类型计数（做筛选项用）

## 为什么单开一个 `/api/admin` 前缀，而不是给 `/api/user` 加个 `?admin=1`

管理能力读写的**是别人的数据**，它的边界必须一眼看得出来。`tests/test_layering.py`
之外再加一条：`/api/user/*` 里任何接口都拿不到管理员令牌（`current_user` 会 403），
`/api/admin/*` 则只认管理员 + 只认本机（`current_admin`）。混在一个前缀里迟早会漏。

## 为什么这里只有表皮

规则、校验、审计全在 `services/admin_service.py`；本文件只做「HTTP ↔ service」的翻译：
把 `AdminError` / `UserError` 映射成状态码（映射表在下面两个 `_error` 函数里）。
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from backend.auth import current_admin, is_admin_role, require_local
from backend import config as backend_config
from services import admin_service, auth_service, user_service
from services.admin_service import AdminError

router = APIRouter(prefix='/api/admin', tags=['admin'])


# ══════════════════════════════ 错误映射 ══════════════════════════════

def _admin_error(e: AdminError) -> HTTPException:
    """管理端错误 → 状态码。

    404 只给「对象不存在」；其余一律 400（客户端请求本身有问题），
    和 `/api/user` 的口径保持一致（那边 `USERNAME_TAKEN` 也是 400 而不是 409）。
    """
    status = 404 if e.code == 'USER_NOT_FOUND' else 400
    if e.code in {'SELF_LOCKOUT', 'LAST_ADMIN', 'ADMIN_ONLY'}:
        status = 403
    return HTTPException(status, detail={'code': e.code, 'message': e.message})


def _user_error(e: user_service.UserError) -> HTTPException:
    status = 404 if e.code == 'USER_NOT_FOUND' else 400
    return HTTPException(status, detail={'code': e.code, 'message': e.message})


def _auth_error(e: auth_service.AuthError) -> HTTPException:
    status = 401 if e.code in {'USER_NOT_FOUND', 'BAD_PASSWORD', 'MISSING_CREDENTIALS'} else 400
    if e.code == 'ACCOUNT_DISABLED':
        status = 403
    return HTTPException(status, detail={'code': e.code, 'message': e.message})


def _hints(request: Request) -> dict:
    """会话排查线索（UA / IP）。只用于记录，不参与鉴权判断。"""
    return {
        'ua': (request.headers.get('user-agent') or '')[:200] or None,
        'ip': request.client.host if request.client else None,
    }


# ══════════════════════════════ 请求体 ══════════════════════════════

class AdminLoginBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=32)
    password: str = Field(..., min_length=1, max_length=64)


class CreateUserBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: Optional[str] = Field(default=None, max_length=64)
    role: str = Field(default='user', max_length=16)
    status: str = Field(default='approved', max_length=16)
    phone: Optional[str] = Field(default=None, max_length=32)


class UpdateUserBody(BaseModel):
    """四个字段都可选；至少给一个。`phone` 传空串表示解绑。"""

    username: Optional[str] = Field(default=None, max_length=64)
    phone: Optional[str] = Field(default=None, max_length=32)
    role: Optional[str] = Field(default=None, max_length=16)
    status: Optional[str] = Field(default=None, max_length=16)


class ResetPasswordBody(BaseModel):
    password: Optional[str] = Field(default=None, max_length=64)


# ══════════════════════════════ 登录 ══════════════════════════════

@router.post('/login', summary='管理员登录（仅本机回环）')
def admin_login(body: AdminLoginBody, request: Request):
    """管理员登录。**只接受本机回环请求**，非本机一律 403 `ADMIN_LOCAL_ONLY`。

    仍然走 `auth_service.login()`：密码自动升级（明文→PBKDF2）、状态校验、
    登录留痕都与普通登录同一套；随后才判角色 —— 普通账号在这里是 403 `ADMIN_ONLY`。
    """
    require_local(request)
    try:
        user = auth_service.login(body.username, body.password, ua=_hints(request)['ua'])
    except auth_service.AuthError as e:
        auth_service._log('admin_login_failed', None, f'管理员登录失败: {body.username}')
        raise _auth_error(e)
    if not is_admin_role(user.get('role')):
        auth_service._log('admin_login_failed', user['id'], f'{body.username} 不是管理员')
        raise HTTPException(403, detail={
            'code': 'ADMIN_ONLY', 'message': '该接口仅管理员可用'})

    token = auth_service.issue_token(user['id'], **_hints(request))
    auth_service._log('admin_login', user['id'], '管理员登录（本机）')
    return {'token': token, 'token_type': 'Bearer',
            'expires_in': auth_service.TOKEN_TTL_SECONDS, 'user': user}


@router.post('/logout', summary='注销当前管理员令牌')
def admin_logout(request: Request, authorization: Optional[str] = Header(default=None)):
    require_local(request)
    token = authorization.split(None, 1)[1] if authorization and ' ' in authorization else None
    uid = auth_service.resolve_token(token)
    revoked = auth_service.revoke_token(token)
    if uid and revoked:
        auth_service._log('logout', uid, '管理员退出登录')
    return {'ok': revoked}


# ══════════════════════════════ 用户管理 ══════════════════════════════

@router.get('/users', summary='账号列表（分页 / 搜索 / 筛选）')
def list_users(
    q: Optional[str] = Query(default=None, description='匹配用户名或手机号'),
    role: Optional[str] = Query(default=None, description='user | admin'),
    status: Optional[str] = Query(default=None, description='approved | pending | banned'),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=admin_service.DEFAULT_SIZE, ge=1, le=admin_service.MAX_SIZE),
    admin: dict = Depends(current_admin),
):
    """账号列表。**不返回密码**，只给 `password_state`（hashed / plaintext / missing）。"""
    result = admin_service.list_users(q=q, role=role, status=status, page=page, size=size)
    return {'items': result['items'], 'total': result['total'], 'page': result['page'],
            'size': result['size'], 'summary': result['summary']}


@router.post('/users', summary='建账号（不给密码就生成随机强口令）')
def create_user(body: CreateUserBody, admin: dict = Depends(current_admin)):
    try:
        return admin_service.create_user(
            admin['id'], body.username, password=body.password,
            role=body.role, status=body.status, phone=body.phone)
    except AdminError as e:
        raise _admin_error(e)


@router.get('/users/{user_id}', summary='账号详情')
def get_user(user_id: int, admin: dict = Depends(current_admin)):
    try:
        return admin_service.get_user(user_id)
    except AdminError as e:
        raise _admin_error(e)


@router.patch('/users/{user_id}', summary='改资料 / 角色 / 状态')
def update_user(user_id: int, body: UpdateUserBody, admin: dict = Depends(current_admin)):
    """改别人的账号。至少给一个字段。

    - `username` / `phone`：走 `user_service`（与用户自助改资料同一套校验与审计）
    - `role`：`user` ↔ `admin`（不能改自己、不能撤掉最后一个管理员）
    - `status`：`approved` / `pending` / `banned`（不能改自己、不能禁掉最后一个管理员）
    """
    if body.username is None and body.phone is None and body.role is None and body.status is None:
        raise HTTPException(400, detail={
            'code': 'NOTHING_TO_UPDATE',
            'message': '请至少提供一个要修改的字段（username / phone / role / status）'})
    try:
        if body.username is not None or body.phone is not None:
            admin_service.update_user_info(admin['id'], user_id,
                                           username=body.username, phone=body.phone)
        if body.role is not None:
            admin_service.set_user_role(admin['id'], user_id, body.role)
        if body.status is not None:
            admin_service.set_user_status(admin['id'], user_id, body.status)
        return {'ok': True, 'user': admin_service.get_user(user_id)}
    except AdminError as e:
        raise _admin_error(e)
    except user_service.UserError as e:
        raise _user_error(e)


@router.post('/users/{user_id}/password', summary='重置密码（旧会话全部作废）')
def reset_password(user_id: int, body: Optional[ResetPasswordBody] = Body(default=None),
                   admin: dict = Depends(current_admin)):
    """重置某个账号的密码。不给 `password` 就生成随机强口令，**只在返回值里出现这一次**。

    会递增 `token_version` —— 目标用户所有已签发的令牌立刻失效（包括正在电话那头的人）。
    """
    try:
        return admin_service.reset_password(admin['id'], user_id,
                                            new_password=(body.password if body else None))
    except AdminError as e:
        raise _admin_error(e)


# ══════════════════════════════ 接口查看 ══════════════════════════════

def _auth_requirement(route) -> str:
    """读出这条路由的鉴权要求：admin / local / user / optional / public。

    靠遍历 FastAPI 的 `dependant.dependencies`（依赖注入树），不看函数名 ——
    这样 `Depends(current_user)` 写在子依赖里也能认出来。

    `local` 是管理接口里的两个例外（`/api/admin/login` / `logout`）：它们拿不到
    管理员令牌（还没登录 / 刚退出），所以只有「仅本机回环」这一道，不标成 public。
    """
    seen = set()

    def walk(dependant) -> None:
        for sub in getattr(dependant, 'dependencies', []) or []:
            seen.add(getattr(sub.call, '__name__', str(sub.call)))
            walk(sub)

    root = getattr(route, 'dependant', None)
    if root is not None:
        walk(root)
    if 'current_admin' in seen:
        return 'admin'
    if 'current_user' in seen:
        return 'user'
    if 'optional_user' in seen:
        return 'optional'
    if (getattr(route, 'path', '') or '').startswith('/api/admin/'):
        return 'local'          # 仅本机回环（管理员登录 / 退出）
    return 'public'


@router.get('/endpoints', summary='接口清单（方法 / 路径 / 摘要 / 鉴权要求）')
def list_endpoints(admin: dict = Depends(current_admin)):
    """当前进程里**已挂载**的全部 HTTP 接口。

    这是「接口检测」的静态部分：不需要人工维护一份清单 —— 直接读 FastAPI 路由表，
    新增接口自动出现在这里（漏不掉）。`auth` 字段说明客户端要带什么：

        admin     管理接口：仅管理员令牌 + 仅本机回环
        local     仅本机回环（管理员登录 / 退出，此时还没有令牌）
        user      需要登录（Bearer 令牌）
        optional  可带可不带，带了就带出用户信息
        public    完全公开（ping / 二维码 / 连接信息 / 探测接口等）
    """
    from backend.main import app     # 延迟导入：避免 main ↔ router 循环导入

    rows = []
    for route in app.routes:
        methods = sorted(getattr(route, 'methods', []) or [])
        if not methods:                       # Mount / WebSocket 等没有 methods，跳过
            continue
        if methods == ['HEAD']:
            continue
        path = getattr(route, 'path', '')
        rows.append({
            'path': path,
            'methods': [m for m in methods if m in {'GET', 'POST', 'PUT', 'PATCH', 'DELETE'}],
            'name': getattr(route, 'name', ''),
            'summary': (getattr(route, 'summary', '') or '').strip(),
            'tags': list(getattr(route, 'tags', []) or []),
            'auth': _auth_requirement(route),
        })
    rows = [r for r in rows if r['methods']]
    rows.sort(key=lambda r: (r['path'], r['methods']))
    by_auth = {'admin': 0, 'local': 0, 'user': 0, 'optional': 0, 'public': 0}
    for r in rows:
        by_auth[r['auth']] += 1
    return {'total': len(rows), 'by_auth': by_auth, 'items': rows}


@router.get('/system', summary='系统状态（数据库体检 + 计数 + 算法口径）')
def system_status(admin: dict = Depends(current_admin)):
    """给管理员看的运行状态。

    ⚠️ 这是**本机管理接口**，所以比公开的 `/api/ping` 详细：带库路径、表清单、
    计数、AI 配置。公开探测接口不该有这些（那等于给局域网发一份内部清单）。
    """
    info = admin_service.db_status()
    info['errors'] = list(info.get('errors') or [])
    try:
        from features.skin_analysis import config as face_config
        info['algorithm_version'] = face_config.ALGORITHM_VERSION
    except Exception as e:                                    # noqa: BLE001
        info['errors'].append(f'算法配置: {e}')
    try:
        from features.skin_analysis import calibration
        info['calibration'] = calibration.describe()
    except Exception as e:                                    # noqa: BLE001
        info['errors'].append(f'标定信息: {e}')
    try:
        settings = backend_config.ai_settings()
        info['ai'] = {
            'provider': settings.get('provider'),
            'model': settings.get('model'),
            'enabled': backend_config.ai_enabled(),
        }
    except Exception as e:                                    # noqa: BLE001
        info['errors'].append(f'AI 配置: {e}')
    try:
        info['algorithm_versions'] = admin_service.algorithm_versions()
    except Exception as e:                                    # noqa: BLE001
        info['errors'].append(f'算法版本分布: {e}')
    try:
        import sys
        info['python'] = sys.version.split()[0]
    except Exception:                                         # noqa: BLE001
        pass
    return info


# ══════════════════════════════ 用户日志 ══════════════════════════════

@router.get('/logs', summary='用户日志（登录 / 操作 / 灯塔，可筛选分页）')
def list_logs(
    category: Optional[str] = Query(default=None, description='login | action | lighthouse'),
    log_type: Optional[str] = Query(default=None, description='精确匹配 log_type'),
    user_id: Optional[int] = Query(default=None, ge=1, description='只看某个账号'),
    since: Optional[str] = Query(default=None, description='YYYY-MM-DD（含当天）'),
    until: Optional[str] = Query(default=None, description='YYYY-MM-DD（含当天）'),
    q: Optional[str] = Query(default=None, description='匹配 details / 用户名'),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=admin_service.DEFAULT_SIZE, ge=1, le=admin_service.MAX_SIZE),
    admin: dict = Depends(current_admin),
):
    """用户日志列表（按 id 倒序）。三个分类与前端「用户日志」三个页签对应。

    - `category=login`      登录 / 登录失败 / 退出 / 注册 / 管理员登录
    - `category=lighthouse` 灯塔（防窥）设置、口令解锁、离席保护与多人入镜遮罩事件
    - `category=action`     其余操作（改密、改资料、护理计划、导出、游园、管理端操作）
    - 未知 `log_type` 归 `action`，以后新增日志种类不用改这里也不会漏
    """
    try:
        return admin_service.list_logs(
            category=category, log_type=log_type, user_id=user_id,
            since=since, until=until, q=q, page=page, size=size)
    except AdminError as e:
        raise _admin_error(e)


@router.get('/logs/summary', summary='日志分类与类型计数')
def log_summary(admin: dict = Depends(current_admin)):
    """分类计数（三个页签上的数字）+ 每种 `log_type` 的条数（做筛选项）。"""
    return admin_service.log_summary()
