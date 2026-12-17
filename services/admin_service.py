"""管理端业务层 — services/admin_service.py

管理端读写的是**别人的**数据，所以这里的每条查询都显式列字段、绝不 `SELECT *`：
`users` 曾经是 `SELECT *` 裸元组风格，字段顺序一错位就会把 `role` 当 `status` 读
（归档前 `Controllers/admin_controller.py` 的注释里记过这个坑）。**任何函数都不返回密码**，
只返回 `password_state`（`hashed` / `plaintext` / `missing`），前端能看出哪些账号还待升级。

职责边界（`CONTRIBUTING.md` §1：业务只写在 `services/`，宿主只做表皮）：
    本模块只做数据与规则，不 import FastAPI、不 import backend。
    「谁在调、从哪个 IP 调、是不是管理员」由 `backend/auth.py` 与 `backend/routers/admin.py` 判断。

写操作共 5 件，**每一条都写 `security_logs` 审计**（`user_id` 记操作者、`details` 写清目标）：

    set_user_status    禁用 / 恢复 / 置为待定 → 改 `users.status`
                       登录处与每次鉴权处都会拦（`BLOCKED_STATUSES`），所以是真生效
    set_user_role      提权 / 降权 → 改 `users.role`
                       下一次请求立刻生效（`current_admin` 每次都读库，不信任令牌里的角色）
    update_user_info   改用户名 / 手机号 → 复用 `user_service`，同一条校验与审计口径
    create_user        建账号（不给密码就生成随机强口令，只返回一次）
    reset_password     重置密码（`token_version + 1`，目标用户已签发的令牌立刻失效）

日志读取（`list_logs` / `log_summary`）按**三分类**过滤，与前端「用户日志」三个页签一一对应：
    login      登录日志   login / login_failed / logout / register / admin_login*
    lighthouse 灯塔日志   guard_*（离席保护、多人入镜遮罩、锁定解锁）+ lighthouse_*（设置、解锁口令）
    action     操作日志   其余（改密、改资料、护理计划、导出、游园事件、管理端操作…）
未知的 `log_type` 一律归 `action`，这样以后新增日志种类**不用改这里也不会漏**。
"""

from __future__ import annotations

import os
import secrets
import sqlite3
import string

from models import db
from services import auth_service, user_service

# ── 白名单 ──
# 'rejected' 不放进可设置的状态：单机场景没有审核流程，它和 banned 语义重叠且更暧昧
ALLOWED_STATUSES = ('approved', 'banned', 'pending')
ALLOWED_ROLES = ('user', 'admin')
BLOCKED_STATUSES = ('banned', 'rejected')
ADMIN_ROLE = 'admin'

# 分页
DEFAULT_SIZE = 50
MAX_SIZE = 200

# 口令长度：与注册接口（6–20）取并集放宽到 64，管理员设的口令不受注册上限约束
PASSWORD_MIN = 6
PASSWORD_MAX = 64
# 随机口令字符集：去掉容易抄错的 l / I / O / 0 / 1（与 `scripts/create_user.py` 一致）
_PW_ALPHABET = ''.join(c for c in (string.ascii_letters + string.digits) if c not in 'lIO01')
PW_LENGTH = 16

# ── 日志分类 ──
LOGIN_LOG_TYPES = ('login', 'login_failed', 'logout', 'register',
                   'admin_login', 'admin_login_failed')
LIGHTHOUSE_LOG_TYPES = (
    'lighthouse_settings', 'lighthouse_unlock', 'lighthouse_unlock_failed',
    'guard_notice', 'guard_warn', 'guard_away', 'guard_blur', 'guard_locked', 'guard_unlock',
)
LOG_CATEGORIES = {
    'login': '登录日志',
    'action': '操作日志',
    'lighthouse': '灯塔日志',
}


class AdminError(Exception):
    """管理端错误：`code` 供程序分支，`message` 直接给人看。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ══════════════════════════════ 通用 ══════════════════════════════

def _audit(operator_id: int | None, log_type: str, details: str) -> None:
    """写审计。**失败不抛出**（日志写不进去不该让管理操作整体失败），但必须留下痕迹。"""
    try:
        db.execute(
            'INSERT INTO security_logs (user_id, log_type, details) VALUES (?, ?, ?)',
            (operator_id, log_type, details))
    except Exception as e:                                    # noqa: BLE001
        print(f'[WARN] 管理端审计写入失败({log_type}): {e}')


def _page_args(page: int, size: int) -> tuple[int, int]:
    page = max(1, int(page or 1))
    size = int(size or DEFAULT_SIZE)
    size = min(MAX_SIZE, max(1, size))
    return page, size


def _password_state(stored: str | None) -> str:
    if not stored:
        return 'missing'
    return 'hashed' if auth_service.is_hashed(stored) else 'plaintext'


def _generate_password(length: int = PW_LENGTH) -> str:
    """随机强口令：同时含大小写与数字（太小概率全小写时重摇）。"""
    while True:
        pwd = ''.join(secrets.choice(_PW_ALPHABET) for _ in range(length))
        if (any(c.islower() for c in pwd) and any(c.isupper() for c in pwd)
                and any(c.isdigit() for c in pwd)):
            return pwd


def _check_password(password: str) -> str:
    pwd = password or ''
    if len(pwd) < PASSWORD_MIN:
        raise AdminError('BAD_PASSWORD', f'密码至少需要 {PASSWORD_MIN} 位')
    if len(pwd) > PASSWORD_MAX:
        raise AdminError('BAD_PASSWORD', f'密码不能超过 {PASSWORD_MAX} 位')
    return pwd


def _active_admins() -> int:
    row = db.query_one(
        "SELECT COUNT(*) AS n FROM users "
        "WHERE LOWER(COALESCE(role,'user')) = 'admin' "
        "  AND COALESCE(status,'approved') NOT IN ('banned','rejected')")
    return int((row or {}).get('n') or 0)


def _is_admin(role) -> bool:
    return (role or 'user').strip().lower() == ADMIN_ROLE


def _require_user(user_id: int) -> dict:
    row = db.query_one(
        'SELECT id, username, phone, role, status, password, create_time '
        'FROM users WHERE id = ?', (int(user_id),))
    if row is None:
        raise AdminError('USER_NOT_FOUND', '用户不存在')
    return row


# ══════════════════════════════ 用户管理 ══════════════════════════════

def user_summary() -> dict:
    """账号统计（列表页顶部那行）。"""
    row = db.query_one(
        'SELECT COUNT(*) AS total, '
        "  SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved, "
        "  SUM(CASE WHEN status = 'pending'  THEN 1 ELSE 0 END) AS pending, "
        "  SUM(CASE WHEN status IN ('banned','rejected') THEN 1 ELSE 0 END) AS blocked, "
        "  SUM(CASE WHEN LOWER(COALESCE(role,'user')) = 'admin' THEN 1 ELSE 0 END) AS admins "
        'FROM users') or {}
    return {k: int(v or 0) for k, v in row.items()}


def list_users(q: str | None = None, role: str | None = None,
               status: str | None = None, page: int = 1, size: int = DEFAULT_SIZE) -> dict:
    """账号列表（分页）。每条带分析记录数、最后登录时间、密码是否已哈希。

    过滤：`q` 匹配用户名或手机号（LIKE，大小写不敏感）；`role` / `status` 精确匹配。
    **不返回 password 字段本身。**
    """
    page, size = _page_args(page, size)
    where, params = [], []
    if q:
        where.append('(LOWER(u.username) LIKE ? OR COALESCE(u.phone, "") LIKE ?)')
        needle = f'%{q.strip().lower()}%'
        params += [needle, f'%{q.strip()}%']
    if role:
        where.append("LOWER(COALESCE(u.role,'user')) = ?")
        params.append(role.strip().lower())
    if status:
        where.append("LOWER(COALESCE(u.status,'approved')) = ?")
        params.append(status.strip().lower())
    clause = ('WHERE ' + ' AND '.join(where)) if where else ''

    total = int((db.query_one(f'SELECT COUNT(*) AS n FROM users u {clause}', tuple(params)) or {}).get('n') or 0)
    rows = db.query(
        f'SELECT u.id, u.username, u.phone, u.role, u.status, u.password, u.create_time, '
        f'       (SELECT COUNT(*) FROM assessments a WHERE a.user_id = u.id) AS records, '
        f"       (SELECT MAX(create_time) FROM security_logs l "
        f"         WHERE l.user_id = u.id AND l.log_type = 'login') AS last_login "
        f'FROM users u {clause} ORDER BY u.id LIMIT ? OFFSET ?',
        tuple(params) + (size, (page - 1) * size))

    items = [{
        'id': r['id'],
        'username': r['username'],
        'phone': r['phone'],
        'role': r['role'] or 'user',
        'status': r['status'] or 'approved',
        'create_time': r['create_time'],
        'records': int(r['records'] or 0),
        'last_login': r['last_login'],
        'password_state': _password_state(r['password']),
    } for r in rows]
    return {'items': items, 'total': total, 'page': page, 'size': size,
            'summary': user_summary()}


def get_user(user_id: int) -> dict:
    """账号详情：资料 + 计数 + 最近 5 条日志。"""
    row = _require_user(user_id)
    uid = int(row['id'])

    def _n(sql, params=()):
        """计数查询：表缺失（老库没建 sessions 之类）不该让详情接口 500。"""
        try:
            return int((db.query_one(sql, params) or {}).get('n') or 0)
        except sqlite3.Error:
            return None
    recent = db.query(
        'SELECT id, log_type, details, create_time FROM security_logs '
        'WHERE user_id = ? ORDER BY id DESC LIMIT 5', (uid,))
    return {
        'id': uid,
        'username': row['username'],
        'phone': row['phone'],
        'role': row['role'] or 'user',
        'status': row['status'] or 'approved',
        'create_time': row['create_time'],
        'password_state': _password_state(row['password']),
        'records': _n('SELECT COUNT(*) AS n FROM assessments WHERE user_id = ?', (uid,)),
        'logs': _n('SELECT COUNT(*) AS n FROM security_logs WHERE user_id = ?', (uid,)),
        'sessions': _n('SELECT COUNT(*) AS n FROM sessions WHERE user_id = ?', (uid,)),
        'recent_logs': [{'id': r['id'], 'log_type': r['log_type'], 'category': classify_log(r['log_type']),
                         'details': r['details'], 'create_time': r['create_time']} for r in recent],
    }


def set_user_status(operator_id: int, target_id: int, status: str) -> dict:
    """禁用 / 恢复 / 置为待定。三道保护，都是「改别人数据」必须有的：

      1. 状态白名单 —— 不接受任意字符串（一个 typo 就等于永久锁死账号）
      2. 不能改自己 —— 管理员把自己禁掉就再也进不来了
      3. 不能废掉最后一个可用管理员 —— 否则管理端从此无人可用
    """
    if status not in ALLOWED_STATUSES:
        raise AdminError('BAD_STATUS', f'不支持的状态：{status}（可选 {"/".join(ALLOWED_STATUSES)}）')
    target = _require_user(target_id)
    if int(target_id) == int(operator_id or 0):
        raise AdminError('SELF_LOCKOUT', '不能修改自己的账号状态（会把自己锁在外面）')
    if status in BLOCKED_STATUSES and _is_admin(target['role']) and _active_admins() <= 1:
        raise AdminError('LAST_ADMIN', '不能禁用最后一个管理员账号')

    before = target['status'] or 'approved'
    db.execute('UPDATE users SET status = ? WHERE id = ?', (status, int(target_id)))
    _audit(operator_id, 'admin_set_status',
           f'管理员把 {target["username"]}(#{target["id"]}) 的状态 {before} → {status}')
    return {'ok': True, 'user': get_user(target_id)}


def set_user_role(operator_id: int, target_id: int, role: str) -> dict:
    """提权 / 降权。同样三道保护（白名单、不能改自己、不能撤掉最后一个管理员）。

    降权立刻生效：`current_admin` 每次都读库判断角色，不信任令牌里签过的角色。
    """
    if role not in ALLOWED_ROLES:
        raise AdminError('BAD_ROLE', f'不支持的角色：{role}（可选 {"/".join(ALLOWED_ROLES)}）')
    target = _require_user(target_id)
    if int(target_id) == int(operator_id or 0):
        raise AdminError('SELF_LOCKOUT', '不能修改自己的角色（会把自己锁在外面）')
    was_admin = _is_admin(target['role'])
    if was_admin and role != ADMIN_ROLE and _active_admins() <= 1:
        raise AdminError('LAST_ADMIN', '不能撤销最后一个管理员账号')

    db.execute('UPDATE users SET role = ? WHERE id = ?', (role, int(target_id)))
    _audit(operator_id, 'admin_set_role',
           f'管理员把 {target["username"]}(#{target["id"]}) 的角色 '
           f'{target["role"] or "user"} → {role}')
    return {'ok': True, 'user': get_user(target_id)}


def update_user_info(operator_id: int, target_id: int, username: str | None = None,
                     phone: str | None = None) -> dict:
    """改别人的用户名 / 手机号。校验与审计口径**复用 `user_service`**，不另写一份。

    Raises:
        AdminError: `USER_NOT_FOUND` / `NOTHING_TO_UPDATE`
        user_service.UserError: `BAD_USERNAME` / `USERNAME_TAKEN` / `BAD_PHONE`
    """
    _require_user(target_id)
    if username is None and phone is None:
        raise AdminError('NOTHING_TO_UPDATE', '请至少提供一个要修改的字段（username 或 phone）')
    changed = []
    if username is not None:
        user_service.update_username(int(target_id), username, operator_id=operator_id)
        changed.append('username')
    if phone is not None:
        user_service.update_phone(int(target_id), phone, operator_id=operator_id)
        changed.append('phone')
    return {'ok': True, 'changed': changed, 'user': get_user(target_id)}


def create_user(operator_id: int, username: str, password: str | None = None,
                role: str = 'user', status: str = 'approved',
                phone: str | None = None) -> dict:
    """建账号。不给密码就生成随机强口令，**只在返回值里出现这一次**。

    用户名长度沿用 `user_service`（2–20，与「改名」一致；注册接口那个 1–6 是历史遗留）。
    """
    name = (username or '').strip()
    if len(name) < user_service.USERNAME_MIN:
        raise AdminError('BAD_USERNAME', f'用户名至少需要 {user_service.USERNAME_MIN} 个字符')
    if len(name) > user_service.USERNAME_MAX:
        raise AdminError('BAD_USERNAME', f'用户名不能超过 {user_service.USERNAME_MAX} 个字符')
    if role not in ALLOWED_ROLES:
        raise AdminError('BAD_ROLE', f'不支持的角色：{role}')
    if status not in ALLOWED_STATUSES:
        raise AdminError('BAD_STATUS', f'不支持的状态：{status}')
    if db.query_one('SELECT id FROM users WHERE username = ?', (name,)) is not None:
        raise AdminError('USERNAME_TAKEN', '用户名已存在')

    generated = False
    if password is None:
        password = _generate_password()
        generated = True
    else:
        password = _check_password(password)

    uid = db.execute(
        'INSERT INTO users (username, password, phone, role, status) VALUES (?, ?, ?, ?, ?)',
        (name, auth_service.hash_password(password), phone, role, status))
    _audit(operator_id, 'admin_create_user',
           f'管理员创建账号 {name}(#{uid})，角色 {role}，状态 {status}')
    return {'ok': True, 'user': get_user(uid),
            'generated_password': password if generated else None}


def reset_password(operator_id: int, target_id: int, new_password: str | None = None) -> dict:
    """重置密码。递增 `token_version`，目标用户已签发的令牌立刻全部失效。

    不给新密码就生成随机强口令，只在返回值里出现这一次。
    """
    target = _require_user(target_id)
    generated = False
    if new_password is None:
        new_password = _generate_password()
        generated = True
    else:
        new_password = _check_password(new_password)

    db.execute(
        'UPDATE users SET password = ?, token_version = COALESCE(token_version, 0) + 1 '
        'WHERE id = ?', (auth_service.hash_password(new_password), int(target_id)))
    _audit(operator_id, 'admin_reset_password',
           f'管理员重置了 {target["username"]}(#{target["id"]}) 的密码（其已登录会话全部作废）')
    return {'ok': True, 'user_id': int(target['id']), 'username': target['username'],
            'generated_password': new_password if generated else None}


# ══════════════════════════════ 用户日志 ══════════════════════════════

def classify_log(log_type: str | None) -> str:
    """把 `log_type` 归到三分类之一；未知类型归 `action`（新增日志种类不会漏掉）。"""
    kind = (log_type or '').strip()
    if kind in LOGIN_LOG_TYPES:
        return 'login'
    if kind in LIGHTHOUSE_LOG_TYPES:
        return 'lighthouse'
    return 'action'


def _category_clause(category: str | None) -> tuple[str, tuple]:
    """把分类名翻成 SQL 条件。未知分类 → 不认识的返回空（调用方已校验）。"""
    def marks(items):
        return ','.join('?' * len(items)), tuple(items)
    if category == 'login':
        m, p = marks(LOGIN_LOG_TYPES)
        return f'log_type IN ({m})', p
    if category == 'lighthouse':
        m, p = marks(LIGHTHOUSE_LOG_TYPES)
        return f'log_type IN ({m})', p
    # action = 既不是登录也不是灯塔
    allmarks, allparams = marks(LOGIN_LOG_TYPES + LIGHTHOUSE_LOG_TYPES)
    return f'log_type NOT IN ({allmarks})', allparams


def list_logs(category: str | None = None, log_type: str | None = None,
              user_id: int | None = None, since: str | None = None,
              until: str | None = None, q: str | None = None,
              page: int = 1, size: int = DEFAULT_SIZE) -> dict:
    """日志列表（分页，按 id 倒序）。

    `since` / `until` 接受 `YYYY-MM-DD`（含当天）或完整时间串；`q` 匹配 details / 用户名。
    每条带 `category`，前端三个页签直接用。
    """
    page, size = _page_args(page, size)
    where, params = [], []
    if category:
        if category not in LOG_CATEGORIES:
            raise AdminError('BAD_CATEGORY',
                             f'不支持的日志分类：{category}（可选 {"/".join(LOG_CATEGORIES)}）')
        clause, cparams = _category_clause(category)
        where.append(clause)
        params += list(cparams)
    if log_type:
        where.append('l.log_type = ?')
        params.append(log_type.strip())
    if user_id is not None:
        where.append('l.user_id = ?')
        params.append(int(user_id))
    if since:
        where.append('l.create_time >= ?')
        params.append(since if len(since) > 10 else f'{since} 00:00:00')
    if until:
        where.append('l.create_time <= ?')
        params.append(until if len(until) > 10 else f'{until} 23:59:59')
    if q:
        where.append('(LOWER(COALESCE(l.details, "")) LIKE ? OR LOWER(COALESCE(u.username, "")) LIKE ?)')
        needle = f'%{q.strip().lower()}%'
        params += [needle, needle]
    clause = ('WHERE ' + ' AND '.join(where)) if where else ''

    base = ('FROM security_logs l LEFT JOIN users u ON u.id = l.user_id ' + clause)
    total = int((db.query_one(f'SELECT COUNT(*) AS n {base}', tuple(params)) or {}).get('n') or 0)
    rows = db.query(
        f'SELECT l.id, l.user_id, COALESCE(u.username, "(已删除)") AS username, '
        f'       l.log_type, l.details, l.create_time {base} '
        f'ORDER BY l.id DESC LIMIT ? OFFSET ?',
        tuple(params) + (size, (page - 1) * size))
    items = [{
        'id': r['id'], 'user_id': r['user_id'], 'username': r['username'],
        'log_type': r['log_type'], 'category': classify_log(r['log_type']),
        'details': r['details'], 'create_time': r['create_time'],
    } for r in rows]
    return {'items': items, 'total': total, 'page': page, 'size': size,
            'categories': LOG_CATEGORIES}


def log_summary() -> dict:
    """分类计数 + 每种 `log_type` 的条数（前端做筛选项）。"""
    rows = db.query('SELECT log_type, COUNT(*) AS n FROM security_logs GROUP BY log_type')
    by_type = [{'log_type': r['log_type'], 'category': classify_log(r['log_type']),
                'n': int(r['n'])} for r in rows]
    by_type.sort(key=lambda x: -x['n'])
    totals = {key: 0 for key in LOG_CATEGORIES}
    for item in by_type:
        totals[item['category']] += item['n']
    return {
        'total': sum(totals.values()),
        'categories': [{'key': key, 'label': LOG_CATEGORIES[key], 'n': totals[key]}
                       for key in LOG_CATEGORIES],
        'types': by_type,
    }


# ══════════════════════════════ 系统状态 ══════════════════════════════

def counts() -> dict:
    """全站计数（状态栏显示用）。"""
    def _n(sql: str):
        try:
            row = db.query_one(sql)
            return int(list(row.values())[0] or 0) if row else 0
        except sqlite3.Error:
            return None
    return {
        'users': _n('SELECT COUNT(*) AS n FROM users'),
        'assessments': _n('SELECT COUNT(*) AS n FROM assessments'),
        'logs': _n('SELECT COUNT(*) AS n FROM security_logs'),
        'sessions': _n('SELECT COUNT(*) AS n FROM sessions'),
    }


def db_status() -> dict:
    """数据库体检。**只读**，不修任何东西。

    ⚠️ 不 import backend：AI 配置那部分由 `backend/routers/admin.py` 自己拼上
    （`tests/test_layering.py` 守着 `services/` 不许依赖 `backend/`）。
    """
    path = db.db_path()
    info = {
        'db_path': os.path.relpath(path, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if os.path.exists(path) else path,
        'db_exists': os.path.exists(path),
        'db_size_mb': None,
        'integrity': None,
        'journal_mode': None,
        'tables': [],
        'counts': counts(),
        'errors': [],
    }
    if not info['db_exists']:
        info['errors'].append('数据库文件不存在')
        return info
    try:
        info['db_size_mb'] = round(os.path.getsize(path) / 1048576, 2)
    except OSError as e:
        info['errors'].append(f'size: {e}')
    try:
        row = db.query_one('PRAGMA integrity_check')
        info['integrity'] = (list(row.values())[0] if row else None)
    except Exception as e:                                    # noqa: BLE001
        info['errors'].append(f'integrity: {e}')
    try:
        row = db.query_one('PRAGMA journal_mode')
        info['journal_mode'] = (row or {}).get('journal_mode')
    except Exception as e:                                    # noqa: BLE001
        info['errors'].append(f'journal_mode: {e}')
    try:
        info['tables'] = [r['name'] for r in db.query(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    except Exception as e:                                    # noqa: BLE001
        info['errors'].append(f'tables: {e}')
    return info


def algorithm_versions() -> list:
    """各算法版本的记录数 —— 版本隔离决定了哪些记录能进同一条趋势线。"""
    return db.query(
        "SELECT COALESCE(algorithm_version, '(未标注)') AS version, COUNT(*) AS n "
        'FROM assessments GROUP BY algorithm_version ORDER BY n DESC')
