"""后端鉴权依赖 — backend/auth.py

用法：
    from backend.auth import current_user, CurrentUser

    @router.get("/api/xxx")
    def xxx(user: CurrentUser = Depends(current_user)):
        ...

设计要点（不要偷懒只校验 token）：
  · 令牌只回答"你是谁"
  · "你能看哪条记录"必须由**归属校验**回答 —— 见 history_service.get_assessment_owned
  · **管理员不走网络**：桌面端本地直连，后端拒签管理员令牌（见下方 ADMIN_ROLE 区块）
"""

from typing import Optional

from fastapi import Header, HTTPException

from services import auth_service

# ============================ 管理员的网络边界 ============================
# 桌面端登录是 `services.auth_service.login()` **直连本地 SQLite**，不经过 HTTP；
# 手机端只能走 `/api/user/login`。所以"管理员只在电脑端"这件事不需要识别设备
# （User-Agent 可伪造，指纹不可靠），只要**后端从不签发管理员令牌**即可。
#
# 这样做的收益不只是权限分级：
#   管理能力从不进入网络 → 攻击面为零，公开过的弱口令也无法被远程利用。
ADMIN_ROLE = 'admin'
ADMIN_LOCAL_ONLY = 'ADMIN_LOCAL_ONLY'
ADMIN_LOCAL_ONLY_MESSAGE = '管理员账号仅限在电脑端本机登录，手机端请使用普通账号'


def is_admin_role(role: Optional[str]) -> bool:
    return (role or 'user').strip().lower() == ADMIN_ROLE


def reject_admin_remote() -> None:
    """管理员走网络访问时统一 403（登录签发处与每次鉴权处都会调用）。"""
    raise HTTPException(403, detail={
        'code': ADMIN_LOCAL_ONLY,
        'message': ADMIN_LOCAL_ONLY_MESSAGE,
    })


def _bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.split(None, 1)
    if len(parts) == 2 and parts[0].lower() == 'bearer':
        return parts[1].strip()
    return None


def current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    """必须登录：拿不到有效令牌就 401。"""
    token = _bearer(authorization)
    user_id = auth_service.resolve_token(token)
    if user_id is None:
        raise HTTPException(401, detail={
            'code': 'UNAUTHORIZED',
            'message': '未登录或登录已过期，请重新登录',
        })
    row = auth_service.db.query_one(
        'SELECT id, username, role, status FROM users WHERE id = ?', (user_id,))
    if row is None:
        raise HTTPException(401, detail={'code': 'UNAUTHORIZED', 'message': '账号不存在'})
    if (row['status'] or 'approved').lower() in auth_service.BLOCKED_STATUSES:
        raise HTTPException(403, detail={'code': 'ACCOUNT_DISABLED', 'message': '账号已被禁用'})
    # 纵深防御：登录处已经拒签管理员令牌，这里再拦一次。
    # 目的是让**之前已经签发出去**的管理员令牌立刻失效，而不是等它自然过期。
    if is_admin_role(row['role']):
        reject_admin_remote()
    return dict(row)


def optional_user(authorization: Optional[str] = Header(default=None)) -> Optional[dict]:
    """可选登录（用于公开接口，登录了就带出用户信息）。"""
    token = _bearer(authorization)
    user_id = auth_service.resolve_token(token)
    if user_id is None:
        return None
    row = auth_service.db.query_one('SELECT id, username, role FROM users WHERE id = ?',
                                    (user_id,))
    if row is None or is_admin_role(row['role']):
        # 管理员不走网络：当作"未登录"处理，避免将来有人用本函数把管理员身份漏出去
        return None
    return dict(row)
