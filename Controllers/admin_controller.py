"""管理端数据访问 — Controllers/admin_controller.py

**只在电脑端本机使用。** 桌面端登录是 `services.auth_service` 直连本地 SQLite，
不经过 HTTP；后端会拒绝为管理员签发令牌（`backend/auth.py` 的 ADMIN_LOCAL_ONLY），
所以这里的跨用户查询永远不会暴露到网络上。

## 为什么另开一份查询，而不是复用 models/user_model.get_all_users()

`user_model.get_all_users()` 返回 `SELECT *` 的**裸元组**，字段顺序由建表顺序决定。
这正是我们当初不敢删 `users.face_vector` 列的原因（删了整条元组前移一位，
把 `role` 当 `status` 读）。管理端要展示的是**别人的**数据，位置错位会直接显示成
错误的角色/状态，比普通页面危险。所以这里统一走 `models.db.query()` 拿 dict。

## 写操作只有一件：改 users.status

`services.auth_service.BLOCKED_STATUSES = {'banned', 'rejected'}` 会在登录时硬拒，
后端 `current_user()` 也会 403 —— 所以"禁用"是真生效的，不是界面装饰。
每次改动都会写一条 `security_logs` 审计（这张表我们特意保留了下来）。
"""

from __future__ import annotations

import os
import sqlite3

from models import db

# 允许通过管理端设置的状态。
# 'rejected' 不放进白名单：单机场景没有审核流程，它和 banned 的语义重叠且更暧昧。
ALLOWED_STATUSES = ('approved', 'banned', 'pending')
BLOCKED_STATUSES = ('banned', 'rejected')

ADMIN_ROLE = 'admin'

# 列表默认上限：记录/日志都可能有几千条，一次全灌进 QTableWidget 会卡死界面
DEFAULT_LIMIT = 200


def _is_admin(role) -> bool:
    return (role or 'user').strip().lower() == ADMIN_ROLE


# ============================== 用户管理 ==============================

def list_users() -> list:
    """全部账号 + 各自的分析记录数。按 id 升序（管理员 / 老账号在前）。"""
    rows = db.query(
        'SELECT u.id, u.username, u.phone, u.role, u.status, u.create_time, '
        '       (SELECT COUNT(*) FROM assessments a WHERE a.user_id = u.id) AS records '
        'FROM users u ORDER BY u.id'
    )
    return [{**r, 'records': r['records'] or 0} for r in rows]


def user_summary() -> dict:
    """顶部一行统计。"""
    row = db.query_one(
        "SELECT COUNT(*) AS total, "
        "  SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved, "
        "  SUM(CASE WHEN status = 'pending'  THEN 1 ELSE 0 END) AS pending, "
        "  SUM(CASE WHEN status IN ('banned','rejected') THEN 1 ELSE 0 END) AS blocked, "
        "  SUM(CASE WHEN LOWER(COALESCE(role,'user')) = 'admin' THEN 1 ELSE 0 END) AS admins "
        'FROM users'
    ) or {}
    return {k: (v or 0) for k, v in row.items()}


def set_user_status(operator_id, target_id, status) -> tuple:
    """禁用 / 启用 / 置为待定。返回 (ok, message)。

    三道保护，都是"改别人数据"必须有的：
      1. 状态值白名单 —— 不接受任意字符串（写错一个 typo 就等于永久锁死账号）
      2. 不能改自己 —— 管理员把自己禁掉就再也进不来了，没有第二个入口能解锁
      3. 不能废掉最后一个管理员 —— 否则管理端从此无人可用
    """
    if status not in ALLOWED_STATUSES:
        return False, f'不支持的状态：{status}'

    target = db.query_one('SELECT id, username, role, status FROM users WHERE id = ?',
                          (int(target_id),))
    if target is None:
        return False, '账号不存在'

    if int(target_id) == int(operator_id or 0):
        return False, '不能修改自己的账号状态（会把你自己锁在外面）'

    if status in BLOCKED_STATUSES and _is_admin(target['role']):
        admins = db.query_one(
            "SELECT COUNT(*) AS n FROM users "
            "WHERE LOWER(COALESCE(role,'user')) = 'admin' "
            "  AND COALESCE(status,'approved') NOT IN ('banned','rejected')"
        )
        if (admins or {}).get('n', 0) <= 1:
            return False, '不能禁用最后一个管理员账号'

    before = target['status']
    db.execute('UPDATE users SET status = ? WHERE id = ?', (status, int(target_id)))

    # 审计：与 update_phone / update_password 同一张表，管理端动作也要留痕。
    # 这里直接走 `db.execute` 而不是 `SecurityLogModel.create_log()`：
    # 后者自带一份 `sqlite3.connect(DB_PATH)`，不跟随 `models.db.DB_PATH`，
    # 测试里 monkeypatch 临时库时会静默写进生产库。
    try:
        from datetime import datetime
        db.execute(
            'INSERT INTO security_logs (user_id, log_type, details, create_time) '
            'VALUES (?, ?, ?, ?)',
            (operator_id, 'admin_set_status',
             f'管理员把 {target["username"]}(#{target_id}) 的状态 {before} → {status}',
             datetime.now()))
    except Exception as e:                                    # noqa: BLE001
        # 审计失败不该让业务失败，但必须留下痕迹，不能静默
        print(f'[WARN] 管理端操作审计写入失败: {e}')

    return True, f'{target["username"]} 已设为 {status}'


# ============================== 全站记录 ==============================

def list_assessments(limit: int = DEFAULT_LIMIT) -> list:
    """跨用户的分析记录（只读）。带用户名，方便看出是谁的。"""
    return db.query(
        'SELECT a.id, a.user_id, COALESCE(u.username, "(已删除)") AS username, '
        '       a.beauty_score, a.skin_score, a.acne_score, a.pore_score, '
        '       a.redness_score, a.uniform_score, '
        '       a.skin_type, a.algorithm_version, a.quality_flag, a.data_status, '
        '       a.frame_count, a.capture_source, a.create_time '
        'FROM assessments a LEFT JOIN users u ON u.id = a.user_id '
        'ORDER BY a.id DESC LIMIT ?',
        (int(limit),)
    )


def assessment_summary() -> dict:
    row = db.query_one(
        'SELECT COUNT(*) AS total, '
        "  SUM(CASE WHEN COALESCE(quality_flag,'') = 'ok' THEN 1 ELSE 0 END) AS ok_quality, "
        "  SUM(CASE WHEN data_status IN ('ok','ai_failed') THEN 1 ELSE 0 END) AS eligible "
        'FROM assessments'
    ) or {}
    return {k: (v or 0) for k, v in row.items()}


def algorithm_versions() -> list:
    """各算法版本的记录数 —— 版本隔离决定了哪些记录能进同一条趋势线。"""
    return db.query(
        'SELECT COALESCE(algorithm_version, "(未标注)") AS version, COUNT(*) AS n '
        'FROM assessments GROUP BY algorithm_version ORDER BY n DESC'
    )


# ============================== 安全日志 ==============================

def list_security_logs(limit: int = DEFAULT_LIMIT) -> list:
    return db.query(
        'SELECT l.id, l.user_id, COALESCE(u.username, "(已删除)") AS username, '
        '       l.log_type, l.details, l.create_time '
        'FROM security_logs l LEFT JOIN users u ON u.id = l.user_id '
        'ORDER BY l.id DESC LIMIT ?',
        (int(limit),)
    )


def log_type_summary() -> list:
    return db.query(
        'SELECT log_type, COUNT(*) AS n FROM security_logs '
        'GROUP BY log_type ORDER BY n DESC'
    )


# ============================== 系统状态 ==============================

def system_status() -> dict:
    """给管理员看的运行状态。**不发起网络请求**（AI 是否可用只看 Key 是否配了）。"""
    info = {
        'db_path': db.db_path(),
        'db_exists': os.path.exists(db.db_path()),
        'db_size_mb': None,
        'integrity': None,
        'journal_mode': None,
        'algorithm_version': None,
        'calibration': None,
        'ai_provider': None,
        'ai_enabled': None,
        'python': None,
        'errors': [],
    }

    if info['db_exists']:
        try:
            info['db_size_mb'] = round(os.path.getsize(db.db_path()) / 1048576, 2)
        except OSError:
            pass
        try:
            info['integrity'] = 'ok' if db.integrity_ok() else '异常'
        except Exception as e:                                # noqa: BLE001
            info['errors'].append(f'integrity: {e}')
        try:
            row = db.query_one('PRAGMA journal_mode')
            info['journal_mode'] = (row or {}).get('journal_mode')
        except Exception as e:                                # noqa: BLE001
            info['errors'].append(f'journal_mode: {e}')
    else:
        info['errors'].append('数据库文件不存在')

    try:
        from features.skin_analysis import config as face_config
        info['algorithm_version'] = face_config.ALGORITHM_VERSION
        info['detect_num_faces'] = face_config.DETECT_NUM_FACES
        info['normalize_long_edge'] = face_config.NORMALIZE_LONG_EDGE
    except Exception as e:                                    # noqa: BLE001
        info['errors'].append(f'算法配置: {e}')

    try:
        from features.skin_analysis import calibration
        info['calibration'] = calibration.describe()
    except Exception as e:                                    # noqa: BLE001
        info['errors'].append(f'标定信息: {e}')

    try:
        from backend import config as backend_config
        settings = backend_config.ai_settings()
        info['ai_provider'] = settings.get('provider')
        info['ai_model'] = settings.get('model')
        info['ai_enabled'] = backend_config.ai_enabled()
    except Exception as e:                                    # noqa: BLE001
        info['errors'].append(f'AI 配置: {e}')

    try:
        import sys
        info['python'] = sys.version.split()[0]
    except Exception:                                         # noqa: BLE001
        pass

    return info


def counts() -> dict:
    """四个页签共用的总数（状态栏显示）。"""
    def _n(sql):
        try:
            row = db.query_one(sql)
            return list(row.values())[0] if row else 0
        except sqlite3.Error:
            return None
    return {
        'users': _n('SELECT COUNT(*) AS n FROM users'),
        'assessments': _n('SELECT COUNT(*) AS n FROM assessments'),
        'logs': _n('SELECT COUNT(*) AS n FROM security_logs'),
    }
