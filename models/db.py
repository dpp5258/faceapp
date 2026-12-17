"""统一数据库访问 — models/db.py

全项目**唯一**的 SQLite 连接入口。所有服务层 / 数据层都应通过这里拿连接，
不要再各写一份 `sqlite3.connect(...)`。

统一做四件事：
  1. **绝对路径**：避免"CWD 一变就创建出第二个空库"（这类事故极难排查）
  2. **WAL + busy_timeout**：桌面 GUI 与 FastAPI 两个进程同时访问的前提
  3. **短事务**：`with db.tx() as cur:` 结束即提交，异常自动回滚；
     **绝不在跑 CV / AI 期间持有写事务**
  4. **安全备份**：`db.backup_to()` 用官方 backup API，运行中也一致
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager

# 路径唯一真源在 models/paths.py。
# 这里**必须**用 `from ... import DB_PATH` 绑定成本模块的模块级名字：
# 测试会 `monkeypatch.setattr(db, 'DB_PATH', 临时库)`，引用同一名字才生效。
from models.paths import DB_PATH                     # noqa: F401

BUSY_TIMEOUT_MS = 5000


def db_path() -> str:
    """当前数据库绝对路径（测试可 monkeypatch `models.db.DB_PATH`）。"""
    return DB_PATH


def connect(path: str | None = None, readonly: bool = False) -> sqlite3.Connection:
    """打开连接并套用统一 PRAGMA。

    Args:
        path: 库路径，默认 `databases/face_system.db`
        readonly: 只读连接（不会触发 WAL 写入）
    """
    target = path or db_path()
    if readonly and os.path.exists(target):
        conn = sqlite3.connect(f'file:{target}?mode=ro', uri=True, timeout=5.0)
    else:
        os.makedirs(os.path.dirname(target) or '.', exist_ok=True)
        conn = sqlite3.connect(target, timeout=5.0)

    conn.row_factory = sqlite3.Row
    if not readonly:
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute(f'PRAGMA busy_timeout={BUSY_TIMEOUT_MS}')
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


@contextmanager
def tx(path: str | None = None):
    """短事务上下文：正常结束提交，异常回滚，最后必关连接。

        with db.tx() as cur:
            cur.execute(...)
    """
    conn = connect(path)
    try:
        cur = conn.cursor()
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def read(path: str | None = None):
    """只读取数上下文（不写库）。"""
    conn = connect(path)
    try:
        yield conn
    finally:
        conn.close()


def query(sql: str, params: tuple = (), path: str | None = None) -> list:
    """查询并返回 dict 列表（最常用的一条捷径）。"""
    with read(path) as conn:
        return [dict(r) for r in conn.execute(sql, params)]


def query_one(sql: str, params: tuple = (), path: str | None = None) -> dict | None:
    rows = query(sql, params, path)
    return rows[0] if rows else None


def execute(sql: str, params: tuple = (), path: str | None = None) -> int:
    """执行写语句，返回 lastrowid。"""
    with tx(path) as cur:
        cur.execute(sql, params)
        return cur.lastrowid


def backup_to(dest_path: str, path: str | None = None) -> str:
    """用 SQLite 官方 backup API 把当前库快照到 dest_path（运行中也安全）。"""
    src = connect(path, readonly=True)
    os.makedirs(os.path.dirname(dest_path) or '.', exist_ok=True)
    dst = sqlite3.connect(dest_path)
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()
    return dest_path


# A separate child row keeps preview geometry out of score summaries and old records.
ASSESSMENT_VISUALS_DDL = '''CREATE TABLE IF NOT EXISTS assessment_visuals (
    assessment_id INTEGER PRIMARY KEY REFERENCES assessments(id) ON DELETE CASCADE,
    payload TEXT NOT NULL
)'''
ASSESSMENT_VISUAL_ASSETS_DDL = '''CREATE TABLE IF NOT EXISTS assessment_visual_assets (
    assessment_id INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    image BLOB NOT NULL,
    PRIMARY KEY (assessment_id, kind)
)'''

SKIN_PROFILE_DDL = '''CREATE TABLE IF NOT EXISTS skin_profiles (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    skin_type TEXT NOT NULL,
    concerns TEXT NOT NULL
)'''

CARE_ENTRY_DDL = '''CREATE TABLE IF NOT EXISTS care_entries (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    feelings TEXT NOT NULL,
    note TEXT NOT NULL
)'''

CARE_ENTRY_INDEX = 'CREATE INDEX IF NOT EXISTS idx_care_entries_user ON care_entries(user_id, id DESC)'


OFFICE_DDL = '''CREATE TABLE IF NOT EXISTS office_cards (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    nickname TEXT NOT NULL, avatar TEXT NOT NULL, signature TEXT NOT NULL
)'''

LIGHTHOUSE_DDL = '''CREATE TABLE IF NOT EXISTS lighthouse_preferences (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    preferences TEXT NOT NULL
)'''

CARE_DDL = (
    SKIN_PROFILE_DDL,
    '''CREATE TABLE IF NOT EXISTS care_diary (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        feelings TEXT NOT NULL,
        note TEXT NOT NULL,
        request_id TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        UNIQUE(user_id, request_id)
    )''',
    'CREATE INDEX IF NOT EXISTS idx_care_diary_user_id ON care_diary(user_id, id DESC)',
    '''CREATE TABLE IF NOT EXISTS care_diary_images (
        diary_id INTEGER PRIMARY KEY REFERENCES care_diary(id) ON DELETE CASCADE,
        source TEXT NOT NULL CHECK(source IN ('upload', 'assessment')),
        assessment_id INTEGER REFERENCES assessments(id) ON DELETE SET NULL,
        photo BLOB,
        CHECK((source = 'upload' AND photo IS NOT NULL AND assessment_id IS NULL)
           OR (source = 'assessment' AND photo IS NULL))
    )''',
    '''CREATE TABLE IF NOT EXISTS care_plan_tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        week_start TEXT NOT NULL,
        text TEXT NOT NULL,
        completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0, 1)),
        note TEXT NOT NULL DEFAULT '',
        assessment_id INTEGER REFERENCES assessments(id) ON DELETE SET NULL,
        request_id TEXT NOT NULL,
        UNIQUE(user_id, request_id)
    )''',
    'CREATE INDEX IF NOT EXISTS idx_care_plan_week ON care_plan_tasks(user_id, week_start, id)',
)


def ensure_care_tables() -> None:
    available = query_one('''SELECT COUNT(*) AS count FROM sqlite_master
                             WHERE type = 'table' AND name IN
                             ('skin_profiles', 'care_diary', 'care_diary_images', 'care_plan_tasks')''')['count']
    legacy = query_one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='care_entries'")
    pending_entries = '''FROM care_entries AS legacy
                         WHERE NOT EXISTS (
                             SELECT 1 FROM care_diary AS diary
                             WHERE diary.user_id = legacy.user_id
                               AND diary.request_id = 'local-entry:' || legacy.id
                         )'''
    if available == 4 and (not legacy or not query_one(f'SELECT 1 {pending_entries} LIMIT 1')):
        return
    with tx() as cursor:
        if available != 4:
            for statement in CARE_DDL:
                cursor.execute(statement)
        if legacy:
            cursor.execute(f'''INSERT INTO care_diary (user_id, feelings, note, request_id, created_at)
                               SELECT user_id, feelings, note, 'local-entry:' || id, created_at
                               {pending_entries} ORDER BY id
                               ON CONFLICT(user_id, request_id) DO NOTHING''')


def save_assessment_visuals(cur: sqlite3.Cursor, assessment_id: int, visuals: dict,
                            assets: dict[str, bytes] | None = None) -> None:
    """Save within the transaction that creates the corresponding assessment."""
    cur.execute(ASSESSMENT_VISUALS_DDL)
    cur.execute(
        'INSERT INTO assessment_visuals (assessment_id, payload) VALUES (?, ?)',
        (assessment_id, json.dumps(visuals, separators=(',', ':'), allow_nan=False)),
    )
    if assets:
        cur.execute(ASSESSMENT_VISUAL_ASSETS_DDL)
        cur.executemany(
            'INSERT INTO assessment_visual_assets (assessment_id, kind, image) VALUES (?, ?, ?)',
            [(assessment_id, kind, data) for kind, data in assets.items()],
        )


def read_json_object(raw) -> dict | None:
    """损坏的旧扩展字段不能阻塞整条报告、偏好设置的读取。"""
    if not raw:
        return None
    try:
        value = json.loads(raw)
        # SQLite 中的历史 JSON 可能含 NaN/Infinity，HTTP 响应不允许这些值。
        if isinstance(value, dict):
            json.dumps(value, allow_nan=False)
            return value
    except (TypeError, ValueError, RecursionError):
        pass
    return None


def load_assessment_visuals(assessment_id: int, path: str | None = None) -> dict | None:
    with read(path) as conn:
        # An existing database may have no visual records until the first new upload.
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'assessment_visuals'").fetchone() is None:
            return None
        row = conn.execute(
            'SELECT payload FROM assessment_visuals WHERE assessment_id = ?', (assessment_id,),
        ).fetchone()
    return read_json_object(row['payload']) if row else None


def load_assessment_visual_asset(assessment_id: int, kind: str) -> bytes | None:
    with read() as conn:
        if conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'assessment_visual_assets'"
        ).fetchone() is None:
            return None
        row = conn.execute(
            'SELECT image FROM assessment_visual_assets WHERE assessment_id = ? AND kind = ?',
            (assessment_id, kind),
        ).fetchone()
    return row['image'] if row else None


# ══════════════════════════════════════════════════════════
# sessions 表（令牌持久化）
# ══════════════════════════════════════════════════════════
# DDL 放在数据层而不是 scripts/create_tables.py，两个原因：
#   1. 运行时要在**缺表时自动补建**：缺这张表会让所有人都登不进来，而 500 的
#      报错信息大概率被埋掉，部署方很难猜到"要先跑迁移"。
#   2. 依赖方向必须是 `scripts → models`。反过来（services 运行时 import scripts）
#      会把"运维脚本"变成运行时依赖，违反分层。
# `scripts/create_tables.py` 与 `scripts/migrate_v8.py` 都从这里取同一份 DDL，
# 不存在"建表脚本与运行时各写一份"的漂移风险。
SESSIONS_DDL = '''CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    last_seen REAL NOT NULL,
    expires_at REAL NOT NULL,
    token_version INTEGER DEFAULT 0,
    ua TEXT,
    ip TEXT,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
)'''

SESSIONS_INDEXES = [
    'CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)',
    'CREATE INDEX IF NOT EXISTS idx_sessions_exp ON sessions(expires_at)',
]

_ensured_paths = set()


def ensure_sessions_table(path: str | None = None) -> None:
    """确保 sessions 表存在（幂等）。每个库路径只执行一次。

    按路径缓存的原因：测试会把 `db.DB_PATH` 换成一个个临时库，
    只用"全局布尔标记"会导致第二个临时库上不再建表。
    """
    key = path or db_path()
    if key in _ensured_paths:
        return
    with tx(path) as cur:
        cur.execute(SESSIONS_DDL)
        for idx in SESSIONS_INDEXES:
            cur.execute(idx)
    _ensured_paths.add(key)
