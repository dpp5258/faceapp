"""Account-owned skin profile and care diary."""

import json

from models import db


def _shape_entry(row):
    return {**dict(row), 'feelings': json.loads(row['feelings'])}


def read(user_id, page=1, size=20):
    with db.read() as conn:
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE name IN ('skin_profiles', 'care_entries')"
        )}
        profile = {'skin_type': '', 'concerns': []}
        if 'skin_profiles' in tables:
            row = conn.execute(
                'SELECT skin_type, concerns FROM skin_profiles WHERE user_id=?', (user_id,)
            ).fetchone()
            if row:
                profile = {'skin_type': row['skin_type'], 'concerns': json.loads(row['concerns'])}
        entries = []
        if 'care_entries' in tables:
            query = '''SELECT id, created_at, feelings, note FROM care_entries WHERE user_id=?
                       ORDER BY id DESC'''
            if size is None:
                entries = conn.execute(query, (user_id,)).fetchall()
            else:
                entries = conn.execute(query + ' LIMIT ? OFFSET ?',
                                       (user_id, size + 1, (page - 1) * size)).fetchall()
    return {
        'profile': profile, 'entries': [_shape_entry(row) for row in entries[:size]],
        'has_more': size is not None and len(entries) > size,
    }


def save_profile(user_id, skin_type, concerns):
    concerns = list(dict.fromkeys(concerns))
    with db.tx() as cur:
        cur.execute(db.SKIN_PROFILE_DDL)
        cur.execute(
            '''INSERT INTO skin_profiles (user_id, skin_type, concerns) VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET skin_type=excluded.skin_type, concerns=excluded.concerns''',
            (user_id, skin_type, json.dumps(concerns, ensure_ascii=False)),
        )
    return {'skin_type': skin_type, 'concerns': concerns}


def add_entry(user_id, feelings, note):
    with db.tx() as cur:
        cur.execute(db.CARE_ENTRY_DDL)
        cur.execute(db.CARE_ENTRY_INDEX)
        cur.execute('INSERT INTO care_entries (user_id, feelings, note) VALUES (?, ?, ?)',
                    (user_id, json.dumps(list(dict.fromkeys(feelings)), ensure_ascii=False), note))
        row = cur.execute('SELECT id, created_at, feelings, note FROM care_entries WHERE id=?',
                          (cur.lastrowid,)).fetchone()
    return _shape_entry(row)
