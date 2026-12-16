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
#
# ⚠️ `quality_flag = 'ok'`（不再接受 'partial'）：
#   `partial` 表示至少一个区域没有效，而综合分是**按有效区域权重重归一化**的
#   —— 缺的正好是低分区域时总分会被抬高（实测：缺最低分的左脸颊，
#   58.5 → 70.7，+12.2）。带着这个偏差进趋势，等于把"拍糊了"画成"皮肤变好了"。
#   等 P5-2 定下 partial 的计分口径（缺失按 0 计并标注）之后再决定是否放回。
#   这一条同时统一了手机端（原来两边一个 `IN ('ok','partial')`、一个 `== 'ok'`）。
BASE_ELIGIBLE = (
    "data_status IN ('ok','ai_failed') "
    "AND skin_score IS NOT NULL AND acne_score IS NOT NULL AND pore_score IS NOT NULL "
    "AND redness_score IS NOT NULL AND uniform_score IS NOT NULL "
    "AND quality_flag = 'ok' "
    "AND is_demo = 0"
)

# 一条趋势曲线至少需要几个点。
# 2 个点能画线但毫无意义（两点必成直线，"趋势"是画出来的不是测出来的）；
# 3 个点才勉强能看出方向 —— 这也是 `06-开发阶段计划.md` P5-1 的门槛。
TREND_MIN_POINTS = 3

# 决定"能不能画在一条线上"的口径字段。
# 顺序即展示顺序；手机端 `Assessment.protocol` 必须与此完全一致。
TREND_PROTOCOL_FIELDS = (
    'algorithm_version', 'analysis_edge', 'frame_count',
    'capture_source', 'quality_flag',
)

_TREND_SELECT = (
    'id, create_time, skin_score, acne_score, pore_score, '
    'redness_score, uniform_score, '
    + ', '.join(TREND_PROTOCOL_FIELDS)
)



def list_assessments(user_id: int, page: int = 1, size: int = 20,
                     include_demo: bool = False, days: int | None = None,
                     date: str | None = None) -> dict:
    """分页列表（摘要字段，不含大文本）。"""
    offset = max(0, (page - 1) * size)
    where = 'user_id = ?' + ('' if include_demo else ' AND is_demo = 0')
    params = (user_id,)
    if date is not None:
        where += " AND create_time >= ? AND create_time < date(?, '+1 day')"
        params += (date, date)
    elif days is not None:
        where += " AND create_time >= datetime('now', 'localtime', ?)"
        params += (f'-{days} days',)
    with db.read() as conn:
        total = conn.execute(
            f'SELECT COUNT(*) FROM assessments WHERE {where}', params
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
        ''', (*params, size, offset)).fetchall()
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


def get_assessment_owned(record_id: int, user_id: int, *, include_visuals: bool = False) -> dict | None:
    """带归属校验的详情读取 —— 详情/图片接口必须用它，不能只校验 token。"""
    row = get_assessment(record_id)
    if row is None or int(row.get('user_id') or 0) != int(user_id):
        return None
    if include_visuals:
        visuals = db.load_assessment_visuals(record_id)
        if visuals is not None:
            row['visuals'] = visuals
            if _needs_redness_display_upgrade(visuals):
                from services.assessment_service import original_photo_path

                if original_photo_path(row) is not None:
                    for kind in ('redness', 'redness_overlay'):
                        if kind in visuals:
                            visuals[kind].update(version=3, excludes_eyes_and_lips=True)
                            visuals[kind].pop('relative_local', None)
    return row


def _needs_redness_display_upgrade(visuals):
    return bool(visuals.get('native') and visuals.get('redness', {}).get('version') == 2)


def compare_assessments(user_id: int, first: int, second: int) -> dict | None:
    records = [get_assessment_owned(record_id, user_id) for record_id in (first, second)]
    if any(record is None for record in records):
        return None
    matches = db.query_one(
        f'''SELECT COUNT(*) AS count FROM assessments WHERE user_id = ?
            AND id IN (?, ?) AND {BASE_ELIGIBLE}''', (user_id, first, second)
    )['count']
    comparable = matches == 2 and all(records[0][field] == records[1][field]
                                      for field in TREND_PROTOCOL_FIELDS)
    fields = ('id', 'create_time', 'skin_score', 'acne_score', 'pore_score', 'redness_score',
              'uniform_score', 'region_metrics', 'image_path')
    return {'comparable': comparable,
            'records': [{field: record[field] for field in fields} for record in records]}


def visual_asset_owned(record_id: int, user_id: int, kind: str) -> bytes | None:
    record = get_assessment_owned(record_id, user_id)
    if record is None:
        return None
    image = db.load_assessment_visual_asset(record_id, kind)
    if kind in ('redness', 'redness_overlay'):
        visuals = db.load_assessment_visuals(record_id) or {}
        if _needs_redness_display_upgrade(visuals):
            mask = db.load_assessment_visual_asset(record_id, 'native_labels')
            if mask is not None:
                from services.assessment_service import redness_layers_for_record

                record['visuals'] = visuals
                restored = redness_layers_for_record(record, mask)
                if kind in restored:
                    return restored[kind]
    if image is None and kind == 'redness_overlay':
        from features.skin_analysis.report_visuals import overlay_from_redness

        redness = db.load_assessment_visual_asset(record_id, 'redness')
        return overlay_from_redness(redness) if redness is not None else None
    if image is None and kind == 'brightness_full':
        from services.assessment_service import full_brightness_for_record

        record['visuals'] = db.load_assessment_visuals(record_id)
        return full_brightness_for_record(record)
    return image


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

    ⚠️ 新代码请直接用 `trend_report()` —— 它把"为什么画不出曲线"也算清楚并给出
       结构化原因，是趋势的**唯一真源**。本函数保留只为兼容既有调用点。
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


# ══════════════════════════════════════════════════════════
# 趋势报告 —— 趋势的**唯一真源**
#
# 为什么要把它做成"报告"而不是"点数组"：
#
# 之前服务端有 `trend_series()`（从没被调用），手机端自己又写了一套
# `comparableSeries()` + `trendDiagnosis()`。两套判定必然漂移
# （实际已经漂了：`quality_flag IN ('ok','partial')` vs `== 'ok'`），
# 而且客户端只能靠猜来解释"为什么没有曲线"。
#
# 现在服务端把结论和原因一起给出，客户端只负责渲染，不再自己判定。
# ══════════════════════════════════════════════════════════

def _protocol_of(row: dict) -> dict:
    return {k: row.get(k) for k in TREND_PROTOCOL_FIELDS}


def trend_report(user_id: int, days: int | None = None,
                 min_points: int | None = None, *,
                 algorithm_version: str | None = None) -> dict:
    """返回可直接渲染的趋势报告。

    Args:
        days: 只看最近 N 天；`None` 表示不限时间
        min_points: 画线所需最少点数，默认 `TREND_MIN_POINTS`
        algorithm_version: 指定版本时，从该版本最新一条合格记录确定口径。

    Returns:
        {
          'status': 'ok' | 'empty' | 'no_eligible' | 'insufficient_data'
                    | 'window_too_narrow',
          'reason': 中文说明（客户端直接显示，不要自己再拼），
          'points': [...],                       # 已经过滤好、时间升序
          'protocol': {...} | None,              # 曲线用的口径（取最新一条合格记录）
          'counts': {...},
          'available_versions': [...],            # 按最近合格记录倒序
          'min_points': int,
          'days': int | None,
        }
    """
    need = TREND_MIN_POINTS if min_points is None else int(min_points)

    total = db.query_one(
        'SELECT COUNT(*) AS c FROM assessments WHERE user_id = ? AND is_demo = 0',
        (user_id,))['c']

    # 全部合格记录（不限时间）—— 用来判断"是记录不够"还是"时间窗太窄"
    eligible = db.query(
        f'''SELECT {_TREND_SELECT} FROM assessments
             WHERE user_id = ? AND {BASE_ELIGIBLE}
             ORDER BY create_time ASC, id ASC''', (user_id,))

    versions = list(dict.fromkeys(row['algorithm_version'] for row in reversed(eligible)
                                  if row['algorithm_version']))
    counts = {
        'total': total,
        'eligible': len(eligible),
        'same_protocol_all_time': 0,
        'same_protocol_in_window': 0,
        'other_protocol': 0,
    }

    if total == 0:
        return _report('empty', '还没有任何检测记录。先做一次检测，再回来看趋势。',
                       [], None, counts, need, days, versions)

    if not eligible:
        return _report(
            'no_eligible',
            f'这 {total} 条记录都不满足趋势条件：需要评分区域完整、'
            f'非演示数据、四项指标齐全（旧记录可能缺指标，或拍摄质量不达标）。',
            [], None, counts, need, days, versions)

    candidates = eligible if algorithm_version is None else [
        row for row in eligible if row['algorithm_version'] == algorithm_version]
    if not candidates:
        return _report('no_eligible', '该算法版本没有可用于趋势的记录。',
                       [], None, counts, need, days, versions)

    protocol = _protocol_of(candidates[-1])    # 已按时间升序

    same = [r for r in eligible if _protocol_of(r) == protocol]
    counts['same_protocol_all_time'] = len(same)
    counts['other_protocol'] = len(eligible) - len(same)

    points = same if days is None else [
        r for r in same if _within_days(r.get('create_time'), days)]
    counts['same_protocol_in_window'] = len(points)

    label = _protocol_label(protocol)

    if len(same) < need:
        record_label = '该版本最新记录' if algorithm_version else '最新记录'
        tail = (f'另有 {counts["other_protocol"]} 条属于其他口径 —— '
                f'算法升级、分析尺寸或帧数变化后，分数不可直接比较。'
                if counts['other_protocol'] else '')
        return _report(
            'insufficient_data',
            f'{record_label}的口径是「{label}」，同口径只有 {len(same)} 条'
            f'（画趋势至少需要 {need} 条）。{tail}',
            points, protocol, counts, need, days, versions)

    if len(points) < need:
        # 明明够数却画不出来，只可能是时间窗把它滤空了。
        # 这与"记录不够"是两回事，必须分开告诉用户，
        # 否则用户会以为要再多测几次，其实只需要把时间范围调大。
        span = days or 0
        return _report(
            'window_too_narrow',
            f'同口径共有 {len(same)} 条记录，但最近 {span} 天里只有 {len(points)} 条'
            f'（画趋势至少要 {need} 条）。把时间范围调大（如选「全部」）就能看到完整曲线。',
            points, protocol, counts, need, days, versions)

    return _report('ok', '', points, protocol, counts, need, days, versions)


def _within_days(create_time: str, days: int) -> bool:
    """`create_time` 是否在最近 `days` 天内（本地时间比较，避免 julianday 的浮点误差）。"""
    if not create_time:
        return False
    from datetime import datetime, timedelta
    text = str(create_time).split('.')[0].replace('T', ' ')
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
        try:
            t = datetime.strptime(text, fmt)
            break
        except ValueError:
            continue
    else:
        return False
    # 以"今天 00:00"为基准，含当天，与手机端 `DateTime(y,m,d) - (days-1)` 对齐
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - timedelta(days=max(0, days - 1))
    return t >= start


def _protocol_label(protocol: dict) -> str:
    frames = protocol.get('frame_count') or 1
    source = {'mobile': '手机', 'pc': '电脑'}.get(
        protocol.get('capture_source'), '来源未知')
    return (f'算法 {protocol.get("algorithm_version") or "未知"} · '
            f'分析长边 {protocol.get("analysis_edge") or "未知"} · '
            f'{frames} 帧 · {source}')


def _report(status, reason, points, protocol, counts, need, days, versions) -> dict:
    return {
        'status': status,
        'reason': reason,
        'points': points,
        'protocol': protocol,
        'protocol_label': _protocol_label(protocol) if protocol else None,
        'counts': counts,
        'available_versions': versions,
        'min_points': need,
        'days': days,
    }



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
