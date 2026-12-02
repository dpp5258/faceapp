"""建账号 / 改密码 / 提权 命令行 — scripts/create_user.py

密码一律以 PBKDF2 哈希存库（不落明文）。

用法：
    python scripts/create_user.py --list
    python scripts/create_user.py --username demo --password demo123456
    python scripts/create_user.py --username demo --random-password
    python scripts/create_user.py --username demo --random-password --save-to temp/pw.txt
    python scripts/create_user.py --username demo --update --role admin      # 只提权，不动密码
    python scripts/create_user.py --username demo --update --password newpass123
    python scripts/create_user.py --username bad --update --status banned

`--update` 只改**你显式给出的**字段（密码 / 角色 / 状态），不再无脑把状态重置为
approved —— 以前那样会顺手把被禁用的账号解封，是隐患。
"""

from __future__ import annotations

import argparse
import os
import secrets
import string
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from models import db                    # noqa: E402
from services import auth_service        # noqa: E402

# 生成口令用的字符集：去掉容易抄错的 l/I/O/0/1
_PW_ALPHABET = ''.join(
    c for c in (string.ascii_letters + string.digits) if c not in 'lIO01')
PW_LENGTH = 16


def _generate_password(length: int = PW_LENGTH) -> str:
    while True:
        pwd = ''.join(secrets.choice(_PW_ALPHABET) for _ in range(length))
        if (any(c.islower() for c in pwd) and any(c.isupper() for c in pwd)
                and any(c.isdigit() for c in pwd)):
            return pwd


def _list_accounts() -> int:
    for r in db.query('SELECT id, username, role, status, create_time FROM users ORDER BY id'):
        stored = db.query_one('SELECT password FROM users WHERE id = ?', (r['id'],))
        kind = '哈希' if auth_service.is_hashed(stored['password']) else '明文(待升级)'
        print(f"  #{r['id']:<3} {r['username']:<12} {r['role'] or 'user':<6} "
              f"{r['status'] or '?':<9} 密码={kind:<12} {r['create_time']}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--username')
    ap.add_argument('--password')
    ap.add_argument('--phone', default=None)
    ap.add_argument('--role', choices=['user', 'admin'])
    ap.add_argument('--status', choices=['approved', 'pending', 'banned', 'rejected'])
    ap.add_argument('--update', action='store_true', help='账号已存在时允许修改')
    ap.add_argument('--random-password', action='store_true',
                    help='随机生成强口令（不在终端回显）')
    ap.add_argument('--save-to', default=None,
                    help='把随机口令写入该文件（配合 --random-password；'
                         '建议放 temp/，该目录不入库）')
    ap.add_argument('--list', action='store_true', help='列出账号')
    args = ap.parse_args()

    if args.list:
        return _list_accounts()

    if not args.username:
        print('❌ 需要 --username')
        return 1

    existing = db.query_one('SELECT id, role, status FROM users WHERE username = ?',
                            (args.username,))
    if existing and not args.update:
        print(f'❌ 用户已存在: {args.username}（加 --update 可修改）')
        return 1

    # ---------------- 口令处理 ----------------
    password = args.password
    saved_path = None
    if args.random_password:
        if args.password:
            print('❌ --random-password 与 --password 不能同时给')
            return 1
        password = _generate_password()
        if args.save_to:
            target = args.save_to if os.path.isabs(args.save_to) \
                else os.path.join(BASE_DIR, args.save_to)
            os.makedirs(os.path.dirname(target) or '.', exist_ok=True)
            with open(target, 'w', encoding='utf-8') as f:
                f.write(f'username={args.username}\npassword={password}\n')
            saved_path = target
        # 没给 --save-to 时仍然打出来：否则这个口令就彻底丢了
        else:
            print(f'🔑 新口令（仅显示这一次）：{password}')

    # ---------------- 新建 ----------------
    if not existing:
        if not password:
            print('❌ 新账号需要 --password 或 --random-password')
            return 1
        uid = db.execute(
            'INSERT INTO users (username, password, phone, role, status) '
            'VALUES (?, ?, ?, ?, ?)',
            (args.username, auth_service.hash_password(password), args.phone,
             args.role or 'user', args.status or 'approved'))
        print(f'✅ 已创建 {args.username}（id={uid}，角色 {args.role or "user"}，'
              f'密码为 PBKDF2 哈希）')
        if saved_path:
            print(f'   口令已写入 {saved_path}（请记录后删除该文件）')
        return 0

    # ---------------- 修改（只动显式给出的字段） ----------------
    sets, params, changed = [], [], []
    if password:
        sets.append('password = ?')
        params.append(auth_service.hash_password(password))
        changed.append('密码')
    if args.role:
        sets.append('role = ?')
        params.append(args.role)
        changed.append(f'角色→{args.role}')
    if args.status:
        sets.append('status = ?')
        params.append(args.status)
        changed.append(f'状态→{args.status}')
    if args.phone:
        sets.append('phone = ?')
        params.append(args.phone)
        changed.append('手机号')

    if not sets:
        print(f'❌ {args.username} 已存在，但没给任何要改的字段'
              f'（--password / --role / --status / --phone）')
        return 1

    params.append(existing['id'])
    db.execute(f'UPDATE users SET {", ".join(sets)} WHERE id = ?', tuple(params))
    print(f'✅ 已更新 {args.username}：{"，".join(changed)}')
    if saved_path:
        print(f'   口令已写入 {saved_path}（请记录后删除该文件）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
