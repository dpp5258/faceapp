"""数据库迁移 v5 — scripts/migrate_v5.py

新增 `assessments.frame_count`：这条记录是**几帧合成**的分数。

为什么必须落库：视频重复性分析（`18-视频重复性分析.md`）证明，
单帧与 5 帧中位数的噪声差 2 倍以上。如果不记录帧数，
趋势曲线上"单帧记录"和"5 帧记录"会被混在一起比较，等于拿两种精度画同一条线。

约定：`frame_count = 1` 表示单帧（含所有历史记录），`>=3` 表示多帧中位数合成。

用法：
    python scripts/migrate_v5.py
    python scripts/migrate_v5.py --db path.db
"""

# ⚠️ 本脚本**只用于升级老数据库**。
#    新环境请直接 `python scripts/create_tables.py` —— 它一步产出最新 schema，
#    不需要依次跑 v2…v7。详见 CONTRIBUTING「迁移脚本」一节。

from __future__ import annotations

import argparse
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(BASE_DIR, 'databases', 'face_system.db')


def migrate(db_path: str | None = None) -> str:
    db_path = db_path or DEFAULT_DB
    if not os.path.exists(db_path):
        raise SystemExit(f'❌ 数据库不存在: {db_path}')

    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        existing = {r[1] for r in cur.execute('PRAGMA table_info(assessments)')}
        if 'frame_count' in existing:
            print('跳过已存在列: assessments.frame_count')
        else:
            cur.execute('ALTER TABLE assessments ADD COLUMN frame_count INTEGER DEFAULT 1')
            print('新增列: assessments.frame_count  INTEGER DEFAULT 1  — 合成该分数的帧数')

        cur.execute('UPDATE assessments SET frame_count = 1 WHERE frame_count IS NULL')
        conn.commit()

        rows = cur.execute('SELECT frame_count, COUNT(*) FROM assessments '
                           'GROUP BY frame_count').fetchall()
        print('\n──── 迁移后 ────')
        for fc, n in rows:
            print(f'  frame_count={fc}  {n} 条')
        print(f'\n✅ v5 迁移完成 ({db_path})')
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
