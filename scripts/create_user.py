"""建账号 / 改密码 命令行 — scripts/create_user.py

密码一律以 PBKDF2 哈希存库（不落明文）。

用法：
    python scripts/create_user.py --username demo --password demo123456
    python scripts/create_user.py --username demo --password newpass123 --update
    python scripts/create_user.py --list
"""

from __future__ import annotations

import argparse
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from models import db                    # noqa: E402
from services import auth_service        # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--username')
    ap.add_argument('--password')
    ap.add_argument('--phone', default=None)
    ap.add_argument('--role', default='user', choices=['user', 'admin'])
    ap.add_argument('--update', action='store_true', help='已存在则重置密码/角色')
    ap.add_argument('--list', action='store_true', help='列出账号')
    args = ap.parse_args()

    if args.list:
        for r in db.query('SELECT id, username, role, status, create_time FROM users ORDER BY id'):
            hashed = db.query_one('SELECT password FROM users WHERE id = ?', (r['id'],))
            kind = '哈希' if auth_service.is_hashed(hashed['password']) else '明文(待升级)'
            print(f"  #{r['id']:<3} {r['username']:<12} {r['role']:<6} {r['status']:<9} 密码={kind}")
        return 0

    if not args.username or not args.password:
        print('❌ 需要 --username 与 --password')
        return 1

    existing = db.query_one('SELECT id FROM users WHERE username = ?', (args.username,))
    if existing and not args.update:
        print(f'❌ 用户已存在: {args.username}（加 --update 可重置）')
        return 1

    pwd_hash = auth_service.hash_password(args.password)
    if existing:
        db.execute('UPDATE users SET password = ?, role = ?, status = ? WHERE id = ?',
                   (pwd_hash, args.role, 'approved', existing['id']))
        print(f'✅ 已更新 {args.username}（密码已重置为哈希，状态 approved）')
    else:
        uid = db.execute(
            'INSERT INTO users (username, password, phone, role, status) '
            'VALUES (?, ?, ?, ?, ?)',
            (args.username, pwd_hash, args.phone, args.role, 'approved'))
        print(f'✅ 已创建 {args.username}（id={uid}，密码为 PBKDF2 哈希）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
