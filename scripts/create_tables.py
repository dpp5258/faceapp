"""建表脚本 — scripts/create_tables.py

**新环境**用这个脚本从零建库；老库升级请用 `scripts/migrate_all.py`。
结构必须满足 `scripts/schema_spec.py`（由 `schema_check.py` 校验）。

历史教训：上一版脚本与实际库已经漂移（脚本里 `username` 带 CHECK、实库没有），
所以现在把"完整结构"一次性写全，并配上自动校验。

用法：
    python scripts/create_tables.py                 # 建到 databases/face_system.db
    python scripts/create_tables.py --db path.db    # 建到指定路径（测试用）
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
DEFAULT_DB = os.path.join(BASE_DIR, 'databases', 'face_system.db')

# sessions（令牌）表的 DDL 唯一来源在 models/db.py ——
# 运行时要在缺表时自动补建，依赖方向必须是 scripts → models。
from models.db import (    # noqa: E402
    ASSESSMENT_VISUAL_ASSETS_DDL, ASSESSMENT_VISUALS_DDL, CARE_ENTRY_DDL,
    CARE_ENTRY_INDEX, CARE_DDL, LIGHTHOUSE_DDL, OFFICE_DDL, SESSIONS_DDL, SESSIONS_INDEXES,
)

DDL = [
    # 1. 用户表
    '''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password TEXT NOT NULL,
        phone TEXT,
        face_vector TEXT,
        role TEXT DEFAULT 'user',
        status TEXT DEFAULT 'approved',
        create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
        token_version INTEGER DEFAULT 0
    )''',

    # 2. 测评记录表
    #
    # ⚠️ 列顺序必须与"老库升级后的顺序"**完全一致**：
    #    老库是 v1 建表后由 migrate_v2/v3 追加列，所以顺序是
    #    「v1 原有 7 列 → v2 追加 11 列 → v3 追加 3 列」。
    #    之前这里按"好看的顺序"重排过，导致新库与迁移库列序不同，
    #    而首页用 `SELECT *` + 位置索引读取（record[2]=颜值分、record[3]=肤质、
    #    record[6]=时间），在新库上直接串位（实测"肤质：40.0"、时间字段浮点切片报错）。
    #    `tests/test_q3_fixes.py::test_fresh_and_migrated_column_order_match` 守住这条。
    '''CREATE TABLE IF NOT EXISTS assessments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        beauty_score REAL,
        skin_type TEXT,
        suggestion TEXT,
        image_path TEXT,
        create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
        skin_score REAL,
        acne_score REAL,
        pore_score REAL,
        redness_score REAL,
        uniform_score REAL,
        region_metrics TEXT,
        capture_source TEXT,
        algorithm_version TEXT,
        quality_flag TEXT,
        image_width INTEGER,
        image_height INTEGER,
        analysis_edge INTEGER,
        is_demo INTEGER DEFAULT 0,
        data_status TEXT,
        idempotency_key TEXT,
        frame_count INTEGER DEFAULT 1,
        FOREIGN KEY (user_id) REFERENCES users (id)
    )''',

    ASSESSMENT_VISUALS_DDL,
    ASSESSMENT_VISUAL_ASSETS_DDL,
    *CARE_DDL,
    LIGHTHOUSE_DDL,
    CARE_ENTRY_DDL,
    OFFICE_DDL,

    # 3. 安全 / 运行日志
    #
    # 保留：记录改密 / 换手机号 / 改用户名等**凭据变更**，是独立于
    # （已删除的）面部匹配之外的安全审计需求，不能按"旧功能"一刀切。
    '''CREATE TABLE IF NOT EXISTS security_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        log_type TEXT NOT NULL,
        details TEXT,
        create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users (id)
    )''',

    # 4~5. 历史表（公告 / 帖子）不再创建。
    #
    # 对应界面已随 P5-5 裁剪删除。已登记到 `schema_spec.LEGACY_TABLES`：
    # 老库里残留的表无害、缺少也不报错。新库不建，避免"留着一张永远没数据的表"。

    # 5. 会话（令牌落库，v8）
    #
    # 为什么要落库：原来令牌存在 Python 字典里，**后端一重启所有人都掉线**。
    # 库里只存 sha256(token)，不存明文 —— 库泄露不等于会话被接管。
    SESSIONS_DDL,
]

INDEXES = [
    CARE_ENTRY_INDEX,
    'CREATE INDEX IF NOT EXISTS idx_assessments_user_time '
    'ON assessments(user_id, create_time DESC)',
    'CREATE INDEX IF NOT EXISTS idx_assessments_version '
    'ON assessments(algorithm_version)',
    'CREATE INDEX IF NOT EXISTS idx_logs_user_time '
    'ON security_logs(user_id, create_time DESC)',
    'CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)',
    # 幂等键唯一约束：兜住"同键并发提交"的竞态（应用层锁只在单进程内有效）
    'CREATE UNIQUE INDEX IF NOT EXISTS uq_assessments_idem '
    'ON assessments(user_id, idempotency_key) WHERE idempotency_key IS NOT NULL',
] + SESSIONS_INDEXES


def create_all(db_path: str | None = None) -> str:
    """建库建表建索引（幂等），返回数据库路径。"""
    db_path = db_path or DEFAULT_DB
    os.makedirs(os.path.dirname(db_path) or '.', exist_ok=True)

    conn = sqlite3.connect(db_path)
    try:
        conn.execute('PRAGMA foreign_keys = ON')
        for ddl in DDL:
            conn.execute(ddl)
        for idx in INDEXES:
            conn.execute(idx)
        conn.commit()
    finally:
        conn.close()
    print(f'✅ 数据库结构已就绪: {db_path}')
    return db_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=None)
    args = ap.parse_args()
    create_all(args.db)


if __name__ == '__main__':
    main()
