"""数据库结构校验 — scripts/schema_check.py

对比**实际数据库**与 `scripts/schema_spec.py` 声明的结构，输出差异清单。

用途：
  · 新环境装好后先跑一次，确认建表完整
  · CI / 测试里作为验收断言（`check()` 返回空列表即通过）
  · 迁移脚本改完后跑一次，确认没有漏列

用法：
    python scripts/schema_check.py            # 校验数据库并打印报告
    python scripts/schema_check.py --db path  # 校验指定库
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from schema_spec import (                                   # noqa: E402
    REQUIRED_COLUMNS, REQUIRED_INDEXES, ENUM_VALUES, LEGACY_TABLES,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(BASE_DIR, 'databases', 'face_system.db')


def check(db_path: str | None = None) -> list:
    """返回问题清单（空列表 = 通过）。"""
    db_path = db_path or DEFAULT_DB
    problems = []

    if not os.path.exists(db_path):
        return [f'数据库不存在: {db_path}']

    conn = sqlite3.connect(db_path, timeout=5.0)
    try:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}

        # 1. 表与列
        for table, cols in REQUIRED_COLUMNS.items():
            if table not in tables:
                problems.append(f'缺少表: {table}')
                continue
            actual = {r[1] for r in conn.execute(f'PRAGMA table_info({table})')}
            missing = [c for c in cols if c not in actual]
            if missing:
                problems.append(f'{table} 缺少列: {", ".join(missing)}')

        # 2. 索引
        for table, idx_list in REQUIRED_INDEXES.items():
            if table not in tables:
                continue
            actual_idx = {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name=?",
                (table,))}
            for idx in idx_list:
                if idx not in actual_idx:
                    problems.append(f'{table} 缺少索引: {idx}')

        # 3. 枚举取值
        if 'assessments' in tables:
            for col, allowed in ENUM_VALUES.items():
                bad = [r[0] for r in conn.execute(
                    f'SELECT DISTINCT {col} FROM assessments '
                    f'WHERE {col} IS NOT NULL') if r[0] not in allowed]
                if bad:
                    problems.append(f'assessments.{col} 出现非法值: {bad}')

        # 4. 外键完整性
        if 'assessments' in tables:
            orphan = conn.execute(
                'SELECT COUNT(*) FROM assessments a '
                'LEFT JOIN users u ON a.user_id = u.id WHERE u.id IS NULL').fetchone()[0]
            if orphan:
                problems.append(f'assessments 有 {orphan} 条记录指向不存在的用户')

        # 5. 历史表仅提示
        present_legacy = [t for t in LEGACY_TABLES if t in tables]
    finally:
        conn.close()

    if present_legacy:
        print(f'[schema_check] ℹ️ 历史表仍存在（不影响新功能）: {present_legacy}')
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=None)
    args = ap.parse_args()

    problems = check(args.db)
    if not problems:
        print('✅ 数据库结构符合规格')
        return 0
    print(f'❌ 发现 {len(problems)} 个结构问题：')
    for p in problems:
        print(f'   - {p}')
    return 1


if __name__ == '__main__':
    sys.exit(main())
