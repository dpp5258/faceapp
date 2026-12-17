"""数据导出服务 — services/export_service.py

P5-4 的「JSON 导出」。这是 P5 里唯一真正缺失的一块：

| P5-4 组成 | 状态 |
|---|---|
| zip 备份（db + uploads） | ✅ P1 已完成（`services/backup_service.py`） |
| 恢复脚本 | ✅ P1 已完成（`scripts/backup.py restore`） |
| **JSON 导出** | ← 本文 |
| 管理端/桌面端的导出入口 | ← `views/pages/profile_page.py` 的「导出数据」 |

## 导出与备份的分工（不要混为一谈）

| | 备份 `backup_service` | 导出 `export_service` |
|---|---|---|
| 形式 | zip（整库 + 图片） | 单个 JSON |
| 面向 | **灾难恢复** | **人读 / 迁移 / 核对** |
| 粒度 | 全部用户、全部表 | 一个用户的数据视图 |
| 字段 | 原始表结构 | 带语义、解析过的嵌套结构 |

## 三条硬约束

1. **绝不导出凭据**：`password`（PBKDF2 哈希）、`face_vector`（已废弃但列还在）、
   `token_version` 一律剔除。不是"小心别加"，而是 `_scrub()` 递归删 ——
   将来谁在表里加了敏感列，导出里也不会自动漏出去。由测试硬性把关。
2. **只导出调用者自己的数据**：所有查询都带 `WHERE user_id = ?`。
   接口不接受 `user_id` 参数，身份只来自令牌（见 `backend/routers/export.py`）。
3. **不静默丢记录**：默认把 `is_demo` 记录也导出（每条带 `is_demo` 标记）。
   存档/迁移场景下"悄悄少了几条"比"多了几行演示数据"危险得多。
   只要真实数据就传 `include_demo=False`，被排除的条数会写进 `counts`。
"""

from __future__ import annotations

import json
import re
from datetime import datetime

from models import db

SCHEMA = 'faceapp.export'
SCHEMA_VERSION = 1

# 递归剔除的字段名（小写比较）
FORBIDDEN_FIELDS = frozenset({'password', 'face_vector', 'token_version'})

# 审计日志上限：登录一次就写一条，多年累积可能上万条。
# 超出部分只影响导出文件，不影响库。
LOG_LIMIT = 2000

# 记录里要拆成语义分值的列
SCORE_FIELDS = {
    'skin_score': 'skin',
    'acne_score': 'acne',
    'pore_score': 'pore',
    'redness_score': 'redness',
    'uniform_score': 'uniform',
}


def _now() -> str:
    return datetime.now().strftime('%Y-%m-%dT%H:%M:%S')


def _scrub(obj):
    """递归剔除敏感字段。

    为什么用递归而不是逐字段列白名单：表结构会演进，白名单会忘。
    这里宁可多删，不可漏删。
    """
    if isinstance(obj, dict):
        return {k: _scrub(v) for k, v in obj.items()
                if str(k).lower() not in FORBIDDEN_FIELDS}
    if isinstance(obj, list):
        return [_scrub(v) for v in obj]
    return obj


def _parse_json_field(raw):
    """把 `region_metrics` 这类 TEXT 列解析成对象；坏数据保持原样而不是抛异常。"""
    if raw is None or raw == '':
        return None
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError, ValueError):
        return {'_unparsed': raw[:200]}


def _shape_assessment(row: dict) -> dict:
    """把一行记录整理成带语义的结构：分值分组、JSON 列解析、去掉 forbidden。"""
    scores = {}
    for column, key in SCORE_FIELDS.items():
        scores[key] = row.get(column)

    shaped = {
        'id': row.get('id'),
        'create_time': row.get('create_time'),
        'scores': scores,
        'skin_type': row.get('skin_type'),
        'suggestion': row.get('suggestion'),
        # 口径字段：决定这条记录能不能和别的记录画在同一条线上
        'algorithm_version': row.get('algorithm_version'),
        'capture_source': row.get('capture_source'),
        'frame_count': row.get('frame_count'),
        'analysis_edge': row.get('analysis_edge'),
        'quality_flag': row.get('quality_flag'),
        'data_status': row.get('data_status'),
        'is_demo': row.get('is_demo'),
        'image': {
            'path': row.get('image_path'),
            'width': row.get('image_width'),
            'height': row.get('image_height'),
        },
        'region_metrics': _parse_json_field(row.get('region_metrics')),
    }
    return shaped


def export_user(user_id: int, include_demo: bool = True,
                log_limit: int = LOG_LIMIT) -> dict | None:
    """导出一个用户的全部数据。用户不存在返回 None。

    Args:
        user_id: 要导出的用户
        include_demo: 是否包含 `is_demo=1` 的记录（默认包含，避免静默丢数据）
        log_limit: 审计日志最多导出多少条
    """
    from features.skin_analysis import calibration

    user = db.query_one(
        'SELECT id, username, phone, role, status, create_time '
        'FROM users WHERE id = ?', (user_id,))
    if user is None:
        return None

    where = 'user_id = ?' + ('' if include_demo else ' AND is_demo = 0')

    with db.read() as conn:
        rows = conn.execute(
            f'SELECT * FROM assessments WHERE {where} '
            'ORDER BY create_time ASC, id ASC', (user_id,)).fetchall()
        rows = [dict(r) for r in rows]

        total_all = conn.execute(
            'SELECT COUNT(*) FROM assessments WHERE user_id = ?',
            (user_id,)).fetchone()[0]

        log_total = conn.execute(
            'SELECT COUNT(*) FROM security_logs WHERE user_id = ?',
            (user_id,)).fetchone()[0]

        logs = conn.execute(
            'SELECT id, log_type, details, create_time FROM security_logs '
            'WHERE user_id = ? ORDER BY id DESC LIMIT ?',
            (user_id, int(log_limit))).fetchall()
        logs = [dict(r) for r in logs]

    assessments = [_shape_assessment(r) for r in rows]
    demo_count = sum(1 for a in assessments if a.get('is_demo'))

    from services import care_service, history_service

    care = care_service.read(user_id, size=None)
    payload = {
        'schema': SCHEMA,
        'schema_version': SCHEMA_VERSION,
        'exported_at': _now(),
        'generated_by': {
            'algorithm_version': calibration.effective_algorithm_version(),
        },
        'user': user,
        'counts': {
            'assessments_in_file': len(assessments),
            'assessments_total_in_db': total_all,
            'demo_records': demo_count,
            'security_logs_in_file': len(logs),
            'security_logs_total_in_db': log_total,
            'logs_truncated': log_total > len(logs),
        },
        'trend': history_service.trend_report(user_id),
        'assessments': assessments,
        'skin_profile': care['profile'],
        'care_entries': care['entries'],
        'care_plan_tasks': care_service.export_plan_tasks(user_id),
        'security_logs': logs,
        'notes': {
            'version_isolation':
                '不同 algorithm_version 的分数不可横向比较 —— cv-1.4.0 换了区域掩膜'
                '并重标定了锚点，旧版本分数不能和新版本画在同一条趋势线上。',
            'trend_eligible_rule': history_service.BASE_ELIGIBLE,
            'trend_min_points': history_service.TREND_MIN_POINTS,
            'trend_protocol_fields': list(history_service.TREND_PROTOCOL_FIELDS),
            'demo_records':
                'is_demo=1 的记录是演示/种子数据，不参与趋势。',
            'images':
                '本文件只含图片路径，不含图片本体；整库打包请用 scripts/backup.py。',
            # 这里故意不写具体字段名：导出的一个可机检性质是
            # 「整份文件里不出现任何凭据字段名」，写出来反而会让断言失效。
            'excluded_fields':
                '已剔除全部凭据类字段（密码哈希、人脸特征向量、令牌版本号）。',
        },
    }
    return _scrub(payload)


def to_json_text(payload: dict, indent: int = 2) -> str:
    """序列化为 UTF-8 JSON 文本（`ensure_ascii=False`，中文直接可读）。"""
    return json.dumps(payload, ensure_ascii=False, indent=indent,
                      default=str) + '\n'


_SAFE_NAME = re.compile(r'[^A-Za-z0-9_-]+')


def filename_for(payload: dict) -> str:
    """`faceapp-<用户名>-<时间>.json`；用户名非 ASCII 时退回 `user<id>`。

    Windows 上 `:` / `\\` / `?` 等字符不能出现在文件名里，而用户名允许中文，
    所以这里做一次白名单过滤而不是直接拼接。
    """
    user = payload.get('user') or {}
    name = _SAFE_NAME.sub('', str(user.get('username') or ''))
    if not name:
        name = f'user{user.get("id") or 0}'
    stamp = re.sub(r'[^0-9]', '', str(payload.get('exported_at') or ''))[:14]
    if not stamp:
        stamp = datetime.now().strftime('%Y%m%d%H%M%S')
    return f'faceapp-{name}-{stamp}.json'
