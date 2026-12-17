"""用户资料自助服务 — services/user_service.py

把「改自己的资料」这件事从桌面控制器下沉到服务层，让**桌面端与 HTTP 接口共用同一份实现**。
（对应 `CONTRIBUTING.md` 第 1 节的铁律：业务只写在 `services/`，宿主只做表皮。）

    职责                          不归这里管
    ─────────────────────────     ────────────────────────────────────────
    get_profile(user_id)          密码        → auth_service.change_password
    update_username(...)          角色/状态    → admin_service.set_user_role / set_user_status
    update_phone(...)             注册/登录    → auth_service

管理端（`services/admin_service.py`）**复用**这两个改资料函数并传入 `operator_id`，
所以「用户自己改」和「管理员代改」走同一份校验、同一条审计口径。

为什么下沉（历史背景）：
    · 这段逻辑原本在 `Controllers/user_controller.py`（桌面端表皮，2026-12-04 随桌面端归档）；
      放在控制器里时 HTTP 接口够不着它，后端要提供「改资料」就只能重写一份
    · 两份实现 = 两份校验规则、两份审计日志格式，迟早对不上

数据访问一律走 `models/db.py`（`models/user_model` 里那套 `SELECT *` 裸元组 + 自带
`DB_PATH` 的写法，在测试与多进程下都会出问题，不再新增调用方）。
"""

from __future__ import annotations

from models import db

# ── 校验规则 ──
# ⚠️ 已知不一致（README「已知限制」第 8 条）：注册用户名限 1–6 位，改名限 2–20 位。
#    这里保持**改名 2–20**的历史行为，避免这次重构顺带改变桌面端可观察行为。
#    将来统一时，三处（注册 / 改名 / 登录）要一起改，并同步手机端文案。
USERNAME_MIN = 2
USERNAME_MAX = 20

PHONE_LENGTH = 11


class UserError(Exception):
    """用户资料相关错误，`code` 供程序分支，`message` 直接给人看。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _audit(user_id: int, log_type: str, details: str) -> None:
    """写审计日志。**失败不抛出** —— 日志写不进去不该让改资料整体失败。"""
    try:
        db.execute(
            'INSERT INTO security_logs (user_id, log_type, details) VALUES (?, ?, ?)',
            (user_id, log_type, details))
    except Exception as e:                                  # noqa: BLE001
        print(f'[WARN] 审计日志写入失败({log_type}): {e}')


def _require_user(user_id: int) -> dict:
    row = db.query_one(
        'SELECT id, username, phone, role, status, create_time FROM users WHERE id = ?',
        (user_id,))
    if row is None:
        raise UserError('USER_NOT_FOUND', '用户不存在')
    return row


def get_profile(user_id: int) -> dict:
    """取资料。**绝不返回 password / face_vector**。"""
    row = _require_user(user_id)
    return {
        'id': row['id'],
        'username': row['username'],
        'phone': row['phone'],
        'role': row['role'],
        'status': row['status'],
        'create_time': row['create_time'],
    }


def update_username(user_id: int, new_username: str, operator_id: int | None = None) -> dict:
    """改用户名。返回更新后的资料。

    Raises:
        UserError: `BAD_USERNAME`（长度）/ `USERNAME_TAKEN`（重名）/ `USER_NOT_FOUND`
    """
    name = (new_username or '').strip()
    if len(name) < USERNAME_MIN:
        raise UserError('BAD_USERNAME', f'用户名至少需要 {USERNAME_MIN} 个字符')
    if len(name) > USERNAME_MAX:
        raise UserError('BAD_USERNAME', f'用户名不能超过 {USERNAME_MAX} 个字符')

    old = _require_user(user_id)                    # 顺带确认用户存在
    if name == old['username']:
        return get_profile(user_id)                 # 没变化，不算错误，也不写日志

    dup = db.query_one('SELECT id FROM users WHERE username = ?', (name,))
    if dup is not None and int(dup['id']) != int(user_id):
        raise UserError('USERNAME_TAKEN', '用户名已被占用')

    db.execute('UPDATE users SET username = ? WHERE id = ?', (name, user_id))
    _audit(operator_id or user_id, 'update_username',
           f'修改用户 {user_id} 的用户名: {old["username"]} -> {name}')
    return get_profile(user_id)


def update_phone(user_id: int, new_phone: str | None, operator_id: int | None = None) -> dict:
    """改手机号。传空（None 或空串）表示**清空**手机号。

    Raises:
        UserError: `BAD_PHONE`（位数不对）/ `USER_NOT_FOUND`
    """
    phone = (new_phone or '').strip() or None
    if phone is not None and len(phone) != PHONE_LENGTH:
        raise UserError('BAD_PHONE', f'手机号应为 {PHONE_LENGTH} 位')

    _require_user(user_id)
    db.execute('UPDATE users SET phone = ? WHERE id = ?', (phone, user_id))
    _audit(operator_id or user_id, 'update_phone',
           f'修改用户 {user_id} 的手机号: {phone or "空"}')
    return get_profile(user_id)
