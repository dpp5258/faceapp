"""One self-reported profile and a dated diary for each account."""

from __future__ import annotations

import json
from uuid import uuid4

from models import db


class DiaryRequestConflict(Exception):
    """A previously used request ID was sent with a different entry."""


class AssessmentPhotoUnavailable(Exception):
    """The selected report photo is unavailable to this account."""


class PlanRequestConflict(Exception):
    """A plan request ID was reused with different details."""


class PlanReportUnavailable(Exception):
    """The source report is unavailable to this account."""


class PlanCopyWeekError(Exception):
    """The destination must be later than the source week."""


ENTRY_COLUMNS = 'd.id, d.feelings, d.note, d.created_at, i.source, i.assessment_id'
ENTRY_TABLES = 'care_diary d LEFT JOIN care_diary_images i ON i.diary_id = d.id'

# care_entries 原为本地时间，care_diary 新记录为 UTC。保留原值，只统一比较和统计口径。
DIARY_UTC = """COALESCE(CASE WHEN substr(d.created_at,11,1) = ' '
    THEN strftime('%Y-%m-%dT%H:%M:%SZ', d.created_at, 'utc')
    ELSE strftime('%Y-%m-%dT%H:%M:%SZ', d.created_at) END, '')"""
DIARY_ORDER = f' ORDER BY {DIARY_UTC} DESC, d.id DESC'


def saved_tags(raw) -> list[str]:
    try:
        tags = json.loads(raw)
    except (ValueError, TypeError):
        return []
    return [tag for tag in tags if isinstance(tag, str)] if isinstance(tags, list) else []


def _entry(row) -> dict:
    return {
        'id': row['id'], 'feelings': saved_tags(row['feelings']),
        'note': row['note'], 'created_at': row['created_at'],
        'image': {'source': row['source'], 'assessment_id': row['assessment_id']} if row['source'] else None,
    }


def _read_profile(conn, user_id: int) -> dict:
    row = conn.execute('SELECT skin_type, concerns FROM skin_profiles WHERE user_id = ?', (user_id,)).fetchone()
    if row is None:
        return {'type': '未填写', 'concerns': []}
    return {'type': row['skin_type'] or '未填写', 'concerns': saved_tags(row['concerns'])}


def get_profile(user_id: int) -> dict:
    db.ensure_care_tables()
    with db.read() as conn:
        return _read_profile(conn, user_id)


def overview(user_id: int, limit: int, before: int | None = None) -> dict:
    db.ensure_care_tables()
    with db.read() as conn:
        conn.execute('BEGIN')
        profile = _read_profile(conn, user_id)
        count = conn.execute('SELECT COUNT(*) FROM care_diary WHERE user_id = ?', (user_id,)).fetchone()[0]
        sql = f'SELECT {ENTRY_COLUMNS} FROM {ENTRY_TABLES} WHERE d.user_id = ?'
        args = [user_id]
        if before is not None:
            # 保持 before 为日记 ID，按同一账号的时间和 ID 定位，兼容同秒记录。
            sql += f''' AND ({DIARY_UTC}, d.id) < (
                SELECT {DIARY_UTC}, d.id FROM care_diary d WHERE d.user_id = ? AND d.id = ?
            )'''
            args.extend((user_id, before))
        rows = conn.execute(sql + DIARY_ORDER + ' LIMIT ?', (*args, limit + 1)).fetchall()
    entries = [_entry(row) for row in rows[:limit]]
    return {
        'profile': profile,
        'entries': entries, 'count': count,
        'next_before': entries[-1]['id'] if len(rows) > limit else None,
    }


def save_profile(user_id: int, skin_type: str, concerns: list[str]) -> dict:
    db.ensure_care_tables()
    concerns = list(dict.fromkeys(concerns))
    db.execute('''INSERT INTO skin_profiles (user_id, skin_type, concerns) VALUES (?, ?, ?)
                  ON CONFLICT(user_id) DO UPDATE SET skin_type = excluded.skin_type,
                                                     concerns = excluded.concerns''',
               (user_id, skin_type, json.dumps(concerns, ensure_ascii=False)))
    db.execute("INSERT INTO security_logs(user_id,log_type) VALUES (?, 'skin_profile')", (user_id,))
    return {'type': skin_type, 'concerns': concerns}


def add_diary(user_id: int, feelings: list[str], note: str, request_id: str, *,
              assessment_id: int | None = None, photo: bytes | None = None) -> dict:
    db.ensure_care_tables()
    feelings = list(dict.fromkeys(feelings))
    with db.tx() as cursor:
        cursor.execute('''INSERT INTO care_diary (user_id, feelings, note, request_id) VALUES (?, ?, ?, ?)
                          ON CONFLICT(user_id, request_id) DO NOTHING''',
                       (user_id, json.dumps(feelings, ensure_ascii=False), note, request_id))
        created = cursor.rowcount == 1
        entry_id = cursor.lastrowid if created else None
        if created and assessment_id is not None:
            assessment = cursor.execute(
                'SELECT image_path FROM assessments WHERE id = ? AND user_id = ? AND is_demo = 0',
                (assessment_id, user_id),
            ).fetchone()
            if not assessment or not assessment['image_path']:
                raise AssessmentPhotoUnavailable()
            cursor.execute('INSERT INTO care_diary_images (diary_id, source, assessment_id) VALUES (?, ?, ?)',
                           (entry_id, 'assessment', assessment_id))
        if created and photo is not None:
            cursor.execute('INSERT INTO care_diary_images (diary_id, source, photo) VALUES (?, ?, ?)',
                           (entry_id, 'upload', photo))
        row = cursor.execute(f'''SELECT {ENTRY_COLUMNS}, i.photo FROM {ENTRY_TABLES}
                                 WHERE d.user_id = ? AND d.request_id = ?''', (user_id, request_id)).fetchone()
        entry = _entry(row)
        if (entry['feelings'] != feelings or entry['note'] != note or
                row['assessment_id'] != assessment_id or row['photo'] != photo):
            raise DiaryRequestConflict()
    return entry


def diary_photo(user_id: int, diary_id: int) -> bytes | None:
    db.ensure_care_tables()
    row = db.query_one(f'''SELECT i.photo FROM {ENTRY_TABLES}
                          WHERE d.user_id = ? AND d.id = ? AND i.source = 'upload' ''', (user_id, diary_id))
    return row['photo'] if row else None


PLAN_COLUMNS = 'id, week_start, text, completed, note, assessment_id'


def _plan_task(row) -> dict:
    task = dict(row)
    task['completed'] = bool(task['completed'])
    return task


def export_plan_tasks(user_id: int) -> list[dict]:
    db.ensure_care_tables()
    rows = db.query(f'SELECT {PLAN_COLUMNS} FROM care_plan_tasks WHERE user_id=? ORDER BY week_start, id',
                    (user_id,))
    return [_plan_task(row) for row in rows]


def weekly_plan(user_id: int, week_start: str) -> dict:
    db.ensure_care_tables()
    rows = db.query(f'''SELECT {PLAN_COLUMNS} FROM care_plan_tasks
                       WHERE user_id = ? AND week_start = ? ORDER BY id''', (user_id, week_start))
    return {'week_start': week_start, 'items': [_plan_task(row) for row in rows]}


def add_plan_task(user_id: int, week_start: str, text: str, request_id: str,
                  assessment_id: int | None) -> dict:
    db.ensure_care_tables()
    with db.tx() as cursor:
        cursor.execute('''INSERT INTO care_plan_tasks (user_id, week_start, text, request_id, assessment_id)
                          SELECT ?, ?, ?, ?, ?
                           WHERE ? IS NULL OR EXISTS (
                               SELECT 1 FROM assessments WHERE id = ? AND user_id = ?
                                 AND is_demo = 0 AND COALESCE(data_status, '') <> 'legacy_bad'
                                 AND LENGTH(TRIM(suggestion)) BETWEEN 1 AND 1500
                           )
                          ON CONFLICT(user_id, request_id) DO NOTHING''',
                       (user_id, week_start, text, request_id, assessment_id, assessment_id, assessment_id, user_id))
        if cursor.rowcount:
            cursor.execute("INSERT INTO security_logs(user_id,log_type) VALUES (?, 'plan_add')", (user_id,))
        row = cursor.execute(f'''SELECT {PLAN_COLUMNS} FROM care_plan_tasks
                                WHERE user_id = ? AND request_id = ?''', (user_id, request_id)).fetchone()
        if row is None:
            raise PlanReportUnavailable()
        if (row['week_start'], row['text'], row['assessment_id']) != (week_start, text, assessment_id):
            raise PlanRequestConflict()
        return _plan_task(row)


def update_plan_task(user_id: int, task_id: int, completed: bool, note: str) -> dict | None:
    db.ensure_care_tables()
    with db.tx() as cursor:
        cursor.execute('UPDATE care_plan_tasks SET completed = ?, note = ? WHERE user_id = ? AND id = ?',
                       (int(completed), note, user_id, task_id))
        if not cursor.rowcount:
            return None
        cursor.execute("INSERT INTO security_logs(user_id,log_type) VALUES (?, 'plan_edit')", (user_id,))
        row = cursor.execute(f'SELECT {PLAN_COLUMNS} FROM care_plan_tasks WHERE id = ? AND user_id = ?',
                             (task_id, user_id)).fetchone()
        return _plan_task(row)


def past_plan_weeks(user_id: int, before: str) -> list[str]:
    db.ensure_care_tables()
    rows = db.query('''SELECT DISTINCT week_start FROM care_plan_tasks
                        WHERE user_id = ? AND week_start < ? ORDER BY week_start DESC''',
                    (user_id, before))
    return [row['week_start'] for row in rows]


def copy_plan_task(user_id: int, task_id: int, week_start: str) -> dict | None:
    db.ensure_care_tables()
    request_id = f'copy:{week_start}:{task_id}'
    with db.tx() as cursor:
        cursor.execute('''INSERT INTO care_plan_tasks (user_id, week_start, text, assessment_id, request_id)
                          SELECT user_id, ?, text, assessment_id, ? FROM care_plan_tasks
                           WHERE id = ? AND user_id = ? AND week_start < ?
                          ON CONFLICT(user_id, request_id) DO NOTHING''',
                       (week_start, request_id, task_id, user_id, week_start))
        created = cursor.rowcount == 1
        if created:
            cursor.execute("INSERT INTO security_logs(user_id,log_type) VALUES (?, 'plan_copy')", (user_id,))
        copied = cursor.execute(f'''SELECT {PLAN_COLUMNS} FROM care_plan_tasks
                                    WHERE user_id = ? AND request_id = ?''',
                                (user_id, request_id)).fetchone()
        if copied is not None:
            return {'task': _plan_task(copied), 'created': created}
        source = cursor.execute('SELECT id FROM care_plan_tasks WHERE id = ? AND user_id = ?',
                                (task_id, user_id)).fetchone()
        if source:
            raise PlanCopyWeekError()
        return None


def read(user_id, page=1, size=20):
    db.ensure_care_tables()
    with db.read() as conn:
        profile = conn.execute('SELECT skin_type, concerns FROM skin_profiles WHERE user_id=?', (user_id,)).fetchone()
        sql = f'SELECT {ENTRY_COLUMNS} FROM {ENTRY_TABLES} WHERE d.user_id=?' + DIARY_ORDER
        if size is None:
            rows = conn.execute(sql, (user_id,)).fetchall()
        else:
            rows = conn.execute(sql + ' LIMIT ? OFFSET ?', (user_id, size + 1, (page - 1)*size)).fetchall()
    kind = profile['skin_type'] if profile else ''
    return {'profile': {'skin_type': '' if kind == '未填写' else kind,
                        'concerns': saved_tags(profile['concerns']) if profile else []},
            'entries': [_entry(row) for row in rows[:size]], 'has_more': size is not None and len(rows) > size}


def add_entry(user_id, feelings, note):
    return add_diary(user_id, feelings, note, 'platform:' + uuid4().hex)
