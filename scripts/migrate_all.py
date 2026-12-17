"""一键升级老库 — scripts/migrate_all.py

按顺序执行全部增量迁移（都幂等，可重复运行）：
    migrate_v2  补指标 / 区域 JSON / 来源 / 版本 / 质量标记 / 图片尺寸 + 索引
    migrate_v3  补 analysis_edge / is_demo / data_status，并拆分 quality_flag 语义

用法：
    python scripts/migrate_all.py
    python scripts/migrate_all.py --db path.db     # 测试用
    python scripts/migrate_all.py --check          # 迁移后自动结构校验
"""

# ⚠️ 本脚本**只用于升级老数据库**。
#    新环境请直接 `python scripts/create_tables.py` —— 它一步产出最新 schema，
#    不需要依次跑 v2…v7。详见 CONTRIBUTING「迁移脚本」一节。

from __future__ import annotations

import argparse
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from scripts import create_tables, migrate_v2, migrate_v3, migrate_v4, migrate_v5, schema_check     # noqa: E402

DEFAULT_DB = os.path.join(BASE_DIR, 'databases', 'face_system.db')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=None)
    ap.add_argument('--check', action='store_true', help='迁移后运行结构校验')
    args = ap.parse_args()

    db = args.db or DEFAULT_DB
    if not os.path.exists(db):
        raise SystemExit(f'❌ 数据库不存在: {db}\n   新环境请先运行 scripts/create_tables.py')

    for mod, name in ((migrate_v2, 'v2'), (migrate_v3, 'v3'), (migrate_v4, 'v4'), (migrate_v5, 'v5')):
        if name in ('v4', 'v5'):
            mod.migrate(db)                   # v4 用参数式接口
            continue
        mod.DB_PATH = db                      # 让迁移脚本作用到指定库
        print(f'\n══════ migrate_{name} ══════')
        mod.main()

    # 与新建库使用同一份幂等 DDL，补齐会话、护理、灯塔、身份卡及报告图层表。
    create_tables.create_all(db)

    if args.check:
        print('\n══════ 结构校验 ══════')
        problems = schema_check.check(db)
        if problems:
            for p in problems:
                print(f'   ❌ {p}')
            return 1
        print('   ✅ 符合 schema_spec')
    return 0


if __name__ == '__main__':
    sys.exit(main())
