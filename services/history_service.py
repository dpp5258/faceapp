"""档案/历史查询服务 — services/history_service.py

把"读历史"这件事从 `assessment_service` 里独立出来（原来混在一起）：
  · 查询默认**排除演示数据**（`is_demo=0`），需要时才显式包含
  · 趋势可用的判定集中在这里（`trend_eligible`），避免各处口径不一
"""

from __future__ import annotations

from models import db

# 趋势可用条件：数据链路健康 + 指标齐全 + 版本一致（版本一致性由调用方按需追加）
#
# ⚠️ `data_status` 的取值语义（见 `04-功能实现方法设计.md` §2.1——
#    「只表达数据运维状态，不参与趋势」）：
#   · `ok`        正常
#   · `legacy_bad` P0 修复前的记录，分数口径是错的 → **必须**排除
#   · `ai_failed` 只是 AI 建议没生成出来，**CV 指标完好** → 不能排除
#
# 所以这里不能用 `data_status = 'ok'`，那会把"AI 挂了"当成"检测数据坏了"，
# 用户明明测得好好的，一遇到模型超时就从趋势里消失。
BASE_ELIGIBLE = (
    "data_status IN ('ok','ai_failed') "
    "AND acne_score IS NOT NULL "
    "AND quality_flag IN ('ok','partial') "
    "AND is_demo = 0"
)


def list_assessments(user_id: int, page: int = 1, size: int = 20,
                     include_demo: bool = False) -> dict:
    """分页列表（摘要字段，不含大文本）。"""
    offset = max(0, (page - 1) * size)
    where = 'user_id = ?' + ('' if include_demo else ' AND is_demo = 0')
    with db.read() as conn:
        total = conn.execute(
            f'SELECT COUNT(*) FROM assessments WHERE {where}', (user_id,)
        ).fetchone()[0]
        rows = conn.execute(f'''
            SELECT id, user_id, skin_score, acne_score, pore_score,
                   redness_score, uniform_score, quality_flag, data_status,
                   algorithm_version, analysis_edge, is_demo, frame_count, capture_source,
                   image_path, create_time
              FROM assessments
             WHERE {where}
             ORDER BY create_time DESC, id DESC
             LIMIT ? OFFSET ?
        ''', (user_id, size, offset)).fetchall()
    return {'total': total, 'page': page, 'size': size,
            'items': [dict(r) for r in rows]}


def get_assessment(record_id: int) -> dict | None:
    """单条详情（含 region_metrics 解析与四指标）。"""
    import json
    row = db.query_one('SELECT * FROM assessments WHERE id = ?', (record_id,))
    if row is None:
        return None
    try:
        row['region_metrics'] = json.loads(row.get('region_metrics') or 'null')
    except (json.JSONDecodeError, TypeError):
        pass
    return row


def get_assessment_owned(record_id: int, user_id: int) -> dict | None:
    """带归属校验的详情读取 —— 详情/图片接口必须用它，不能只校验 token。"""
    row = get_assessment(record_id)
    if row is None or int(row.get('user_id') or 0) != int(user_id):
        return None
    return row


def latest(user_id: int, include_demo: bool = True) -> dict | None:
    where = 'user_id = ?' + ('' if include_demo else ' AND is_demo = 0')
    return db.query_one(
        f'SELECT * FROM assessments WHERE {where} '
        'ORDER BY create_time DESC, id DESC LIMIT 1', (user_id,))


def delete_assessment(record_id: int, user_id: int) -> bool:
    if get_assessment_owned(record_id, user_id) is None:
        return False
    db.execute('DELETE FROM assessments WHERE id = ?', (record_id,))
    return True


def trend_series(user_id: int, days: int = 30, include_demo: bool = False) -> list:
    """趋势序列（只取口径一致、指标齐全的记录）。

    ⚠️ 版本一致性：调用方应先取 `latest()` 的 algorithm_version，
       再用 `trend_series_of_version()` 过滤，避免把 cv-1.0 的老分数混进 cv-1.2 的曲线。
    """
    where = BASE_ELIGIBLE + ('' if include_demo else '')
    sql = f'''
        SELECT id, create_time, skin_score, acne_score, pore_score,
               redness_score, uniform_score, algorithm_version
          FROM assessments
         WHERE user_id = ? AND {where}
           AND julianday('now') - julianday(create_time) <= ?
         ORDER BY create_time ASC
    '''
    return db.query(sql, (user_id, days))


def trend_series_of_version(user_id: int, version: str, days: int = 90) -> list:
    sql = f'''
        SELECT id, create_time, skin_score, acne_score, pore_score,
               redness_score, uniform_score
          FROM assessments
         WHERE user_id = ? AND algorithm_version = ? AND {BASE_ELIGIBLE}
           AND julianday('now') - julianday(create_time) <= ?
         ORDER BY create_time ASC
    '''
    return db.query(sql, (user_id, version, days))


def stats(user_id: int) -> dict:
    """档案概览：次数、时间范围、最新/首次分数。"""
    row = db.query_one('''
        SELECT COUNT(*) AS n,
               MIN(create_time) AS first_time,
               MAX(create_time) AS last_time,
               MIN(skin_score) AS min_score,
               MAX(skin_score) AS max_score,
               AVG(skin_score) AS avg_score
          FROM assessments
         WHERE user_id = ? AND is_demo = 0 AND skin_score IS NOT NULL
    ''', (user_id,)) or {}
    if row.get('avg_score') is not None:
        row['avg_score'] = round(row['avg_score'], 1)
    return row
