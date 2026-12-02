"""后端鉴权依赖 — backend/auth.py

用法：
    from backend.auth import current_user, CurrentUser

    @router.get("/api/xxx")
    def xxx(user: CurrentUser = Depends(current_user)):
        ...

设计要点（不要偷懒只校验 token）：
  · 令牌只回答"你是谁"
  · "你能看哪条记录"必须由**归属校验**回答 —— 见 history_service.get_assessment_owned
"""

from typing import Optional

from fastapi import Header, HTTPException

from services import auth_service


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
    return dict(row)


def optional_user(authorization: Optional[str] = Header(default=None)) -> Optional[dict]:
    """可选登录（用于公开接口，登录了就带出用户信息）。"""
    token = _bearer(authorization)
    user_id = auth_service.resolve_token(token)
    if user_id is None:
        return None
    row = auth_service.db.query_one('SELECT id, username, role FROM users WHERE id = ?',
                                    (user_id,))
    return dict(row) if row else None
