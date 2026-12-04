"""账号与令牌服务 — services/auth_service.py

职责：
  · 密码哈希（PBKDF2-HMAC-SHA256），**不再明文存库**
  · 兼容历史明文密码：首次登录成功时自动升级为哈希
  · 登录状态校验（banned / rejected 一律拒绝）
  · 内存令牌：签发 / 校验 / 注销 / 过期（服务重启即失效，单机场景可接受）

安全说明（写进文档，别含糊）：
  · 局域网 + 明文 HTTP 环境下，令牌并不等于安全 —— 正式部署必须 HTTPS
  · 令牌只代表"你是谁"，**不代表"你能看哪条记录"**；
    详情/图片/导出还必须做**记录归属校验**（见 history_service.get_assessment_owned）
"""

from __future__ import annotations

import hashlib
import os
import secrets
import threading
import time

from models import db

# ── 密码哈希参数 ──
PBKDF2_ITERATIONS = 200_000
HASH_PREFIX = 'pbkdf2_sha256'

# ── 令牌参数 ──
TOKEN_TTL_SECONDS = 12 * 3600

# 单机场景没有审核流程：pending 允许登录（仅提示），banned/rejected 硬拒
ALLOW_PENDING_LOGIN = True
BLOCKED_STATUSES = {'banned', 'rejected'}
ACCEPTED_STATUSES = {'approved', 'pending'}


# ══════════════════════════════════════════════════════════
# 密码
# ══════════════════════════════════════════════════════════
def hash_password(password: str) -> str:
    """PBKDF2-HMAC-SHA256。格式：pbkdf2_sha256$迭代次数$盐hex$摘要hex"""
    if not isinstance(password, str) or not password:
        raise ValueError('密码不能为空')
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'),
                                 salt, PBKDF2_ITERATIONS)
    return f'{HASH_PREFIX}${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}'


def is_hashed(stored: str | None) -> bool:
    return bool(stored) and stored.startswith(f'{HASH_PREFIX}$')


def verify_password(password: str, stored: str | None) -> tuple:
    """校验密码。

    Returns:
        (ok, needs_upgrade) —— needs_upgrade=True 表示库里还是**历史明文**，
        应在登录成功后立即改写为哈希。
    """
    if not password or not stored:
        return False, False

    if not is_hashed(stored):
        # 历史明文：必须转成 bytes 再比 —— secrets.compare_digest 对非 ASCII 的 str
        # 会抛 TypeError（Q4 实测：中文密码输对了也 500）
        return (secrets.compare_digest(password.encode('utf-8'), stored.encode('utf-8')),
                True)

    try:
        _, iterations, salt_hex, digest_hex = stored.split('$')
        digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'),
                                     bytes.fromhex(salt_hex), int(iterations))
        return secrets.compare_digest(digest.hex(), digest_hex), False
    except (ValueError, TypeError):
        return False, False


# ══════════════════════════════════════════════════════════
# 登录 / 注册
# ══════════════════════════════════════════════════════════
class AuthError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _user_row(username: str) -> dict | None:
    return db.query_one(
        'SELECT id, username, password, phone, role, status FROM users WHERE username = ?',
        (username,))


def login(username: str, password: str) -> dict:
    """登录校验；成功返回用户信息（不含密码）。失败抛 AuthError。"""
    if not username or not password:
        raise AuthError('MISSING_CREDENTIALS', '请输入用户名和密码')

    row = _user_row(username)
    if row is None:
        _log('login_failed', None, f'用户不存在: {username}')
        raise AuthError('USER_NOT_FOUND', '用户不存在')

    ok, needs_upgrade = verify_password(password, row['password'])
    if not ok:
        _log('login_failed', row['id'], f'密码错误: {username}')
        raise AuthError('BAD_PASSWORD', '密码错误')

    status = (row['status'] or 'approved').lower()
    if status in BLOCKED_STATUSES:
        _log('login_failed', row['id'], f'账号状态 {status} 被拒登录')
        raise AuthError('ACCOUNT_DISABLED', '账号已被禁用，请联系管理员')

    if status not in ACCEPTED_STATUSES and not ALLOW_PENDING_LOGIN:
        raise AuthError('ACCOUNT_NOT_APPROVED', '账号尚未通过审核')

    # 历史明文密码 → 立刻升级为哈希
    if needs_upgrade:
        db.execute('UPDATE users SET password = ? WHERE id = ?',
                   (hash_password(password), row['id']))
        print(f'[auth] 用户 {username} 的明文密码已升级为哈希', flush=True)

    _log('login', row['id'], f'用户登录: {username}')
    return {
        'id': row['id'],
        'username': row['username'],
        'phone': row['phone'],
        'role': row['role'] or 'user',
        'status': status,
        'status_warning': ('账号状态为 pending（历史遗留，单机场景放行）'
                           if status == 'pending' else None),
    }


def register(username: str, password: str, phone: str | None = None) -> dict:
    """注册（**注册即 approved**，单机场景无审核流程）。"""
    username = (username or '').strip()
    if not (1 <= len(username) <= 6):
        raise AuthError('BAD_USERNAME', '用户名长度应为 1-6 个字符')
    if not (6 <= len(password or '') <= 20):
        raise AuthError('BAD_PASSWORD_LENGTH', '密码长度应为 6-20 位')
    if _user_row(username) is not None:
        raise AuthError('USERNAME_TAKEN', '用户名已存在')

    uid = db.execute(
        'INSERT INTO users (username, password, phone, role, status) '
        "VALUES (?, ?, ?, 'user', 'approved')",
        (username, hash_password(password), phone))
    _log('register', uid, f'用户注册: {username}')
    return {'id': uid, 'username': username, 'role': 'user', 'status': 'approved'}


def change_password(user_id: int, old: str, new: str) -> bool:
    """改密码。

    ⚠️ 2026-12-04 补上审计日志：README 一直宣称"审计覆盖改密"，但这条路径
    之前**没有写 security_logs**（桌面端与 HTTP 都没有）—— 改密码是最该留痕的
    凭据变更之一，属于真实漏洞，不是遗漏的装饰。日志只记"改过"，绝不记明文。
    """
    row = db.query_one('SELECT password FROM users WHERE id = ?', (user_id,))
    if row is None:
        raise AuthError('USER_NOT_FOUND', '用户不存在')
    ok, _ = verify_password(old, row['password'])
    if not ok:
        raise AuthError('BAD_PASSWORD', '原密码错误')
    if not (6 <= len(new or '') <= 20):
        raise AuthError('BAD_PASSWORD_LENGTH', '新密码长度应为 6-20 位')
    db.execute('UPDATE users SET password = ?, token_version = COALESCE(token_version, 0) + 1 '
               'WHERE id = ?', (hash_password(new), user_id))
    revoke_all(user_id)           # 本进程令牌立即失效
    _log('change_password', user_id, f'用户 {user_id} 修改密码（旧令牌已全部失效）')
    return True


def bump_token_version(user_id: int) -> int:
    """凭据版本 +1：让**所有进程**里的旧令牌失效（改密/禁用时调用）。"""
    db.execute('UPDATE users SET token_version = COALESCE(token_version, 0) + 1 WHERE id = ?',
               (user_id,))
    revoke_all(user_id)
    return token_version_of(user_id)


def token_version_of(user_id: int) -> int:
    row = db.query_one('SELECT COALESCE(token_version, 0) AS v FROM users WHERE id = ?',
                       (user_id,))
    return int(row['v']) if row else -1


def _log(log_type: str, user_id, details: str):
    try:
        db.execute('INSERT INTO security_logs (user_id, log_type, details) VALUES (?,?,?)',
                   (user_id, log_type, details))
    except Exception as e:                                  # noqa: BLE001
        print(f'[auth] 写日志失败: {e}', flush=True)


# ══════════════════════════════════════════════════════════
# 令牌（内存）
# ══════════════════════════════════════════════════════════
_tokens = {}                      # token -> {'user_id', 'exp'}
_lock = threading.Lock()


def issue_token(user_id: int, ttl: int = TOKEN_TTL_SECONDS) -> str:
    """签发令牌，并把**当时的凭据版本**记在令牌里。

    这样即使另一个进程把密码改了（token_version +1），本进程也只需比对一次
    数据库版本就能让旧令牌失效 —— 做不到这一点时，桌面端与 API 双进程运行时
    "改密了但旧令牌还能用"。
    """
    token = secrets.token_urlsafe(32)
    with _lock:
        _tokens[token] = {'user_id': int(user_id), 'exp': time.time() + ttl,
                          'ver': token_version_of(user_id)}
    return token


def resolve_token(token: str | None) -> int | None:
    """令牌 → user_id；过期、不存在或**凭据版本已变**时返回 None。"""
    if not token:
        return None
    now = time.time()
    with _lock:
        rec = _tokens.get(token)
        if rec is None:
            return None
        if rec['exp'] <= now:
            _tokens.pop(token, None)
            return None
        user_id = rec['user_id']
        issued_ver = rec.get('ver')

    if issued_ver is None or token_version_of(user_id) != issued_ver:
        revoke_token(token)           # 凭据已变（改密/禁用），本地也清掉
        return None
    return user_id


def revoke_token(token: str | None) -> bool:
    if not token:
        return False
    with _lock:
        return _tokens.pop(token, None) is not None


def revoke_all(user_id: int) -> int:
    with _lock:
        dead = [t for t, r in _tokens.items() if r['user_id'] == int(user_id)]
        for t in dead:
            _tokens.pop(t, None)
        return len(dead)


def reset_tokens():
    """测试用。"""
    with _lock:
        _tokens.clear()
