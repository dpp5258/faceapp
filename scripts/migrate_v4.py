"""数据库迁移 v4 — scripts/migrate_v4.py

Q4 复核后需要的两个持久化字段（幂等 / 跨进程令牌失效）：

  · assessments.idempotency_key  幂等键落库 + **唯一索引**（用户+键），
                                 依赖数据库约束兜住"同键并发提交"的竞态
  · users.token_version          凭据版本号。改密/禁用时 +1，
                                 鉴权时比对 → **跨进程**令牌立即失效
                                 （原来只在进程内存里 revoke，桌面端与 API 双进程时失效不了）

用法：
    python scripts/migrate_v4.py
    python scripts/migrate_v4.py --db path.db
"""

# ⚠️ 本脚本**只用于升级老数据库**。
#    新环境请直接 `python scripts/create_tables.py` —— 它一步产出最新 schema，
#    不需要依次跑 v2…v7。详见 CONTRIBUTING「迁移脚本」一节。

from __future__ import annotations

import argparse
import os
import sqlite3
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(BASE_DIR, 'databases', 'face_system.db')

COLUMNS = [
    ('assessments', 'idempotency_key', 'TEXT', '幂等键（配合唯一索引）'),
    ('users', 'token_version', 'INTEGER DEFAULT 0', '凭据版本，改密时 +1'),
]

INDEXES = [
    ('uq_assessments_idem',
     'CREATE UNIQUE INDEX IF NOT EXISTS uq_assessments_idem '
     'ON assessments(user_id, idempotency_key) WHERE idempotency_key IS NOT NULL'),
]


def migrate(db_path: str | None = None) -> str:
    db_path = db_path or DEFAULT_DB
    if not os.path.exists(db_path):
        raise SystemExit(f'❌ 数据库不存在: {db_path}')

    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        for table, name, col_type, desc in COLUMNS:
            existing = {r[1] for r in cur.execute(f'PRAGMA table_info({table})')}
            if name in existing:
                print(f'跳过已存在列: {table}.{name}')
                continue
            cur.execute(f'ALTER TABLE {table} ADD COLUMN {name} {col_type}')
            print(f'新增列: {table}.{name:<16} {col_type:<22} — {desc}')

        for name, ddl in INDEXES:
            cur.execute(ddl)
            print(f'索引就绪: {name}')

        cur.execute('UPDATE users SET token_version = 0 WHERE token_version IS NULL')
        conn.commit()
        print(f'\n✅ v4 迁移完成 ({db_path})')
    finally:
        conn.close()
    return db_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=None)
    args = ap.parse_args()
    migrate(args.db)


if __name__ == '__main__':
    main()
