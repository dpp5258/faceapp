"""数据库迁移 v8 — scripts/migrate_v8.py

# ⚠️ 本脚本**只用于升级老数据库**。
#    新环境请直接 `python scripts/create_tables.py` —— 它一步产出最新 schema，
#    不需要依次跑 v2…v8。详见 CONTRIBUTING「迁移脚本」一节。

新增 `sessions` 表：把登录令牌从**进程内存**挪到数据库。

## 为什么要迁

原来 `services/auth_service.py` 里是 `_tokens = {}` 一个字典。后果是
**后端一重启（改代码、重新部署、断电重开）所有已登录用户全部掉线**。
这不是正常行为：教务系统重启服务时，正在填表的学生不会被跳回登录页。

令牌落库后，重启只是"换了个进程"，会话记录还在库里，用户完全无感。

## 表结构

    token_hash   存 sha256(token)，**不存明文** —— 库泄露不等于会话被接管
    user_id      会话属于谁
    create_time  何时登录
    last_seen    最后一次访问（滑动续期的依据）
    expires_at   过期时刻（epoch 秒，比较无时区坑）
    token_version 签发时用户的凭据版本（改密/禁用后自动判失效）
    ua / ip      排查"谁在用"

幂等：表已存在则跳过，不报错。DLL 唯一来源是 `models/db.py`。

用法：
    python scripts/migrate_v8.py
    python scripts/migrate_v8.py --db path.db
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

from models.db import SESSIONS_DDL, SESSIONS_INDEXES     # noqa: E402


def migrate(db_path: str | None = None) -> str:
    """建 sessions 表与索引（幂等）。返回数据库路径。"""
    db_path = db_path or DEFAULT_DB
    if not os.path.exists(db_path):
        raise SystemExit(f'❌ 数据库不存在: {db_path}\n   新环境请先运行 scripts/create_tables.py')

    conn = sqlite3.connect(db_path)
    try:
        existed = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='sessions'"
        ).fetchone()
        conn.execute(SESSIONS_DDL)
        for idx in SESSIONS_INDEXES:
            conn.execute(idx)
        conn.commit()
        rows = conn.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]
    finally:
        conn.close()

    if existed:
        print(f'[migrate_v8] sessions 表已存在，跳过建表（现有 {rows} 条会话）')
    else:
        print(f'[migrate_v8] ✅ 已创建 sessions 表（当前 {rows} 条会话）')
    print('[migrate_v8] 注意：本次之前签发的令牌都在内存里，已经随进程消失；'
          '升级后需要**登录一次**，之后重启就不再掉线了。')
    return db_path


def main():
    ap = argparse.ArgumentParser(description='迁移 v8：令牌落库')
    ap.add_argument('--db', default=None, help='数据库路径（默认 databases/face_system.db）')
    args = ap.parse_args()
    migrate(args.db)


if __name__ == '__main__':
    main()
