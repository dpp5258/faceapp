"""删掉遗留表 — scripts/migrate_v7.py

P5-5 把「广场 / 公告 / 内容审核」整条链路裁掉了，但两张表还留在老库里：

    announcements   平台公告（测试数据 4 行）
    user_posts      用户帖子（测试数据 8 行）

新库（`create_tables.py`）早就不再创建它们；本脚本负责把**老库**里的也清掉，
让「代码里没有、库里也没有」，避免以后有人看到表就以为功能还在。

## 为什么默认不删有数据的表

一个会**静默删除用户数据**的迁移脚本是危险的：万一将来有人给这两张表加了
新用途，或者库里其实是生产数据，跑一次 `migrate_all.py` 就没了。
所以：

  · 表不存在          → 跳过（幂等）
  · 表存在且为空      → 直接删
  · 表存在且有数据    → **拒绝**，除非显式 `--force`

删表前请先归档内容（本次已归档到
`backups/legacy_tables_archive_<时间戳>.json`）。

## 用法

    python scripts/migrate_v7.py                 # 演练：只报告，不动手
    python scripts/migrate_v7.py --apply         # 真正执行（有数据则拒绝）
    python scripts/migrate_v7.py --apply --force # 有数据也删（已归档后再用）
    python scripts/migrate_v7.py --db path.db    # 指定库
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
sys.path.insert(0, BASE_DIR)

DEFAULT_DB = os.path.join(BASE_DIR, 'databases', 'face_system.db')

# 与 scripts/schema_spec.py 的 LEGACY_TABLES 保持一致
LEGACY_TABLES = ('announcements', 'user_posts')


def _tables(conn) -> set:
    return {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}


def plan(db_path: str) -> list:
    """返回 [(表名, 行数)]，只包含**存在**的遗留表。"""
    conn = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    try:
        present = _tables(conn)
        out = []
        for t in LEGACY_TABLES:
            if t in present:
                out.append((t, conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]))
        return out
    finally:
        conn.close()


def migrate(db_path: str | None = None, apply: bool = False,
            force: bool = False) -> dict:
    """删除遗留表。返回结果摘要。

    Args:
        db_path: 目标库，默认 `databases/face_system.db`
        apply: False 时只演练（默认）
        force: 表内有数据时是否仍然删除
    """
    db_path = db_path or DEFAULT_DB
    if not os.path.exists(db_path):
        raise SystemExit(f'❌ 数据库不存在: {db_path}')

    todo = plan(db_path)
    result = {'db': db_path, 'found': todo, 'dropped': [], 'skipped': [],
              'applied': apply}

    if not todo:
        print('[migrate_v7] 遗留表都不存在，无需处理（幂等）')
        return result

    for table, rows in todo:
        print(f'[migrate_v7] 发现 {table}: {rows} 行')
        if not apply:
            result['skipped'].append(table)
            continue
        if rows > 0 and not force:
            print(f'  ⚠️ 跳过 {table}：有 {rows} 行数据。'
                  f'先用 --force 确认已归档，或手工清理后再跑。')
            result['skipped'].append(table)
            continue
        conn = sqlite3.connect(db_path)
        try:
            with conn:
                conn.execute(f'DROP TABLE IF EXISTS {table}')
            print(f'  ✅ 已删除 {table}')
            result['dropped'].append(table)
        finally:
            conn.close()

    if not apply:
        print('\n[migrate_v7] 这是演练。加 --apply 才会真正删表。')
    return result


def main():
    ap = argparse.ArgumentParser(description='删除 announcements / user_posts 遗留表')
    ap.add_argument('--db', default=None)
    ap.add_argument('--apply', action='store_true', help='真正执行（默认只演练）')
    ap.add_argument('--force', action='store_true', help='表内有数据也删除')
    args = ap.parse_args()

    result = migrate(args.db, apply=args.apply, force=args.force)

    if result['applied']:
        if result['dropped']:
            print(f'\n已删除: {result["dropped"]}')
        if result['skipped']:
            print(f'未删除: {result["skipped"]}')
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
