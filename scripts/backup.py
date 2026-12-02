"""备份命令行 — scripts/backup.py

用法：
    python scripts/backup.py create            # 备份到 backups/（保留最近 10 份）
    python scripts/backup.py list              # 列出已有备份
    python scripts/backup.py restore <zip>     # 从备份恢复（会先自动备份现状）
    python scripts/backup.py check             # 校验数据库结构
"""

from __future__ import annotations

import argparse
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from services import backup_service                     # noqa: E402
from scripts import schema_check                       # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    p_create = sub.add_parser('create')
    p_create.add_argument('--keep', type=int, default=10)
    sub.add_parser('list')
    p_restore = sub.add_parser('restore')
    p_restore.add_argument('zip')
    sub.add_parser('check')
    args = ap.parse_args()

    if args.cmd == 'create':
        backup_service.create_backup(keep=args.keep)
    elif args.cmd == 'list':
        items = backup_service.list_backups()
        if not items:
            print('（暂无备份）')
        for it in items:
            print(f'  {it["name"]:<34} {it["size_kb"]:>7} KB')
    elif args.cmd == 'restore':
        backup_service.restore_backup(args.zip)
    elif args.cmd == 'check':
        problems = schema_check.check()
        if problems:
            print('❌ 结构问题:')
            for p in problems:
                print('   -', p)
            return 1
        print('✅ 数据库结构符合规格')
    return 0


if __name__ == '__main__':
    sys.exit(main())
