"""Only settings are persisted. Camera observations stay in the current browser tab.

灯塔（防窥）动作都写 `security_logs` 审计，管理端「用户日志 → 灯塔日志」里能看到：
    lighthouse_settings        改了防窥设置（只记开关，不记密码）
    lighthouse_unlock          用账号口令解除了锁定
    lighthouse_unlock_failed   口令错误（连续失败能被看出来）
前端的 guard_* 事件（离席保护、多人入镜遮罩、锁定解锁）走 office_service 的 events 接口，
也归在灯塔日志分类里（分类表见 `services/admin_service.py`）。
"""

import json

from models import db
from services import auth_service


def _audit(user_id: int, log_type: str, details: str = '') -> None:
    """写审计。**失败不抛出** —— 日志写不进去不该让防窥设置保存失败。"""
    try:
        db.execute(
            'INSERT INTO security_logs (user_id, log_type, details) VALUES (?, ?, ?)',
            (user_id, log_type, details))
    except Exception as e:                                    # noqa: BLE001
        print(f'[WARN] 灯塔审计写入失败({log_type}): {e}')


def _describe(values: dict) -> str:
    """把设置压成一行人话（只记开关状态，口令不进日志）。"""
    flags = []
    for key, label in (('sensitivity', '灵敏度'), ('multiple', '多人入镜'),
                       ('away', '离席保护'), ('blur', '模糊'), ('lock', '锁定')):
        if key in values:
            flags.append(f'{label}={values[key]}')
    return '防窥设置：' + '，'.join(flags)


def preferences(user_id: int) -> dict:
    db.execute(db.LIGHTHOUSE_DDL)
    row = db.query_one('SELECT preferences FROM lighthouse_preferences WHERE user_id = ?', (user_id,))
    return (db.read_json_object(row['preferences']) or {}) if row else {}


def save_preferences(user_id: int, values: dict) -> None:
    with db.tx() as cursor:
        cursor.execute(db.LIGHTHOUSE_DDL)
        cursor.execute(
            '''INSERT INTO lighthouse_preferences(user_id, preferences) VALUES (?, ?)
               ON CONFLICT(user_id) DO UPDATE SET preferences = excluded.preferences''',
            (user_id, json.dumps(values)),
        )
    _audit(user_id, 'lighthouse_settings', _describe(values))


def verify_owner(user_id: int, password: str) -> bool:
    row = db.query_one('SELECT password FROM users WHERE id = ?', (user_id,))
    ok = bool(row and auth_service.verify_password(password, row['password'])[0])
    _audit(user_id, 'lighthouse_unlock' if ok else 'lighthouse_unlock_failed',
           '口令解除锁定' if ok else '口令错误，未解除锁定')
    return ok
