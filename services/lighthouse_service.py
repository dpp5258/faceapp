"""Only settings are persisted. Camera observations stay in the current browser tab."""

import json

from models import db
from services import auth_service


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


def verify_owner(user_id: int, password: str) -> bool:
    row = db.query_one('SELECT password FROM users WHERE id = ?', (user_id,))
    return bool(row and auth_service.verify_password(password, row['password'])[0])
