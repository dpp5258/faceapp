"""账号与令牌服务 — services/auth_service.py

职责：
  · 密码哈希（PBKDF2-HMAC-SHA256），**不再明文存库**
  · 兼容历史明文密码：首次登录成功时自动升级为哈希
  · 登录状态校验（banned / rejected 一律拒绝）
  · 令牌落库（`sessions` 表）：签发 / 校验 / 注销 / 过期 / 滑动续期
    **后端重启不会让已登录用户掉线**（原来存内存，一重启全员掉线）

安全说明（写进文档，别含糊）：
  · 局域网 + 明文 HTTP 环境下，令牌并不等于安全 —— 正式部署必须 HTTPS
  · 令牌只代表"你是谁"，**不代表"你能看哪条记录"**；
    详情/图片/导出还必须做**记录归属校验**（见 history_service.get_assessment_owned）
"""

from __future__ import annotations

import hashlib
import os
import secrets
import time

from models import db

# ── 密码哈希参数 ──
PBKDF2_ITERATIONS = 200_000
HASH_PREFIX = 'pbkdf2_sha256'

# ── 令牌参数 ──
# TOKEN_TTL_SECONDS 是**空闲窗口**：每次访问会滑动续期，
# 所以活跃用户不会"登录满 12 小时"被踢；闲置超过 12 小时才失效。
TOKEN_TTL_SECONDS = 12 * 3600

# 续期的节流间隔：剩余时间少于 TTL-该值时才写库，约等于"每 5 分钟最多写一次"。
# 不节流的话每个请求都会 UPDATE 一次 sessions，白白制造写锁。
TOKEN_RENEW_INTERVAL = 300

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


def device_label(ua):
    agent = ua or ''
    system = next((name for name in ('Android', 'iPhone', 'iPad', 'Windows', 'Mac', 'Linux')
                   if name in agent), '未知设备')
    browser = next((label for key, label in [('Edg/', 'Edge'), ('Firefox/', 'Firefox'),
                    ('Chrome/', 'Chrome'), ('Safari/', 'Safari')] if key in agent), '')
    return (system + ' ' + browser).strip()


def login(username: str, password: str, ua: str | None = None) -> dict:
    """登录校验；成功返回用户信息（不含密码）。失败抛 AuthError。"""
    if not username or not password:
        raise AuthError('MISSING_CREDENTIALS', '请输入用户名和密码')

    row = _user_row(username)
    if row is None:
        _log('login_failed', None, f'用户不存在: {username}')
        raise AuthError('USER_NOT_FOUND', '用户不存在')

    ok, needs_upgrade = verify_password(password, row['password'])
    if not ok:
        _log('login_failed', row['id'], 'device:' + device_label(ua))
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

    _log('login', row['id'], 'device:' + device_label(ua))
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
# 令牌（落库：sessions 表）
# ══════════════════════════════════════════════════════════
# 历史：原来是 `_tokens = {}` 一个内存字典，**后端一重启所有人都掉线**
# （改代码、重新部署、断电重开都会触发）。这不符合任何真实系统的行为——
# 教务系统重启服务时，正在填表的学生不会被跳回登录页。
#
# 现在令牌落 SQLite 的 sessions 表：
#   · 库里只存 `sha256(token)`，**不存明文** —— 库泄露 ≠ 所有会话被接管
#   · 滑动过期：每次访问续期，活跃用户不会"登录满 12 小时"突然掉线
#   · 续期按 TOKEN_RENEW_INTERVAL 节流，避免每个请求都写库
#   · 改密 / 禁用仍走 `token_version`，跨进程立即失效
def _token_hash(token: str) -> str:
    """令牌在库里只存哈希。用 SHA-256 而不是 PBKDF2：
    令牌本身是 32 字节随机串，不存在"弱口令被彩虹表"的问题，不需要慢哈希，
    而认证是每个请求都要走的路径，慢哈希会直接压垮吞吐。
    """
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def issue_token(user_id: int, ttl: int = TOKEN_TTL_SECONDS,
                ua: str | None = None, ip: str | None = None) -> str:
    """签发令牌并落库，同时记下**当时的凭据版本**。

    记版本是为了让"另一个进程改了密码"也能立即失效本进程签出的令牌
    —— 做不到这一点时，桌面端与 API 双进程会出现"改密了但旧令牌还能用"。
    """
    db.ensure_sessions_table()
    token = secrets.token_urlsafe(32)
    now = time.time()
    db.execute(
        'INSERT INTO sessions (token_hash, user_id, last_seen, expires_at, token_version, ua, ip) '
        'VALUES (?, ?, ?, ?, ?, ?, ?)',
        (_token_hash(token), int(user_id), now, now + ttl,
         token_version_of(user_id), ua, ip))
    return token


def resolve_token(token: str | None) -> int | None:
    """令牌 → user_id；不存在、已过期、或**凭据版本已变**时返回 None。

    一次查询同时拿到"会话记录"和"用户当前的凭据版本"，顺带判断用户是否还存在
    （LEFT JOIN 出的 uid 为 NULL 说明账号已被删除）。
    """
    if not token:
        return None
    db.ensure_sessions_table()
    h = _token_hash(token)
    row = db.query_one(
        'SELECT s.user_id, s.expires_at, s.token_version AS issued_ver, '
        '       u.id AS uid, COALESCE(u.token_version, 0) AS current_ver '
        'FROM sessions s LEFT JOIN users u ON u.id = s.user_id '
        'WHERE s.token_hash = ?', (h,))
    if row is None:
        return None

    now = time.time()
    if row['expires_at'] <= now:
        db.execute('DELETE FROM sessions WHERE token_hash = ?', (h,))
        return None

    if row['uid'] is None:                      # 账号已被删除
        db.execute('DELETE FROM sessions WHERE token_hash = ?', (h,))
        return None

    if row['issued_ver'] != row['current_ver']:
        revoke_token(token)                     # 凭据已变（改密/禁用）
        return None

    # 滑动续期：剩余时间已不足 TTL - RENEW_INTERVAL，说明至少过去了一个续期间隔。
    # 这样每个令牌最多每 TOKEN_RENEW_INTERVAL 秒写一次库。
    if row['expires_at'] - now < TOKEN_TTL_SECONDS - TOKEN_RENEW_INTERVAL:
        db.execute('UPDATE sessions SET last_seen = ?, expires_at = ? WHERE token_hash = ?',
                   (now, now + TOKEN_TTL_SECONDS, h))
    return int(row['user_id'])


def revoke_token(token: str | None) -> bool:
    if not token:
        return False
    db.ensure_sessions_table()
    before = len(db.query('SELECT 1 FROM sessions WHERE token_hash = ?', (_token_hash(token),)))
    db.execute('DELETE FROM sessions WHERE token_hash = ?', (_token_hash(token),))
    return before > 0


def revoke_all(user_id: int) -> int:
    """删掉该用户所有会话（改密 / 禁用 / 强制下线）。"""
    db.ensure_sessions_table()
    n = len(db.query('SELECT 1 FROM sessions WHERE user_id = ?', (int(user_id),)))
    db.execute('DELETE FROM sessions WHERE user_id = ?', (int(user_id),))
    return n


def purge_expired_tokens(now: float | None = None) -> int:
    """清掉过期会话。启动时调一次即可，返回删除条数。

    不做过期就该删：sessions 只增不减的话，长期运行会积一堆死行。
    """
    db.ensure_sessions_table()
    t = time.time() if now is None else now
    n = len(db.query('SELECT 1 FROM sessions WHERE expires_at <= ?', (t,)))
    db.execute('DELETE FROM sessions WHERE expires_at <= ?', (t,))
    return n


def reset_tokens():
    """测试用：清空所有会话。"""
    db.ensure_sessions_table()
    db.execute('DELETE FROM sessions')
