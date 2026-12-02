"""统一数据库访问 — models/db.py

全项目**唯一**的 SQLite 连接入口。所有服务层 / 数据层都应通过这里拿连接，
不要再各写一份 `sqlite3.connect(...)`。

统一做四件事：
  1. **绝对路径**：避免"CWD 一变就创建出第二个空库"（这类事故极难排查）
  2. **WAL + busy_timeout**：桌面 GUI 与 FastAPI 两个进程同时访问的前提
  3. **短事务**：`with db.tx() as cur:` 结束即提交，异常自动回滚；
     **绝不在跑 CV / AI 期间持有写事务**
  4. **安全备份**：`db.backup_to()` 用官方 backup API，运行中也一致
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, 'databases', 'face_system.db')

BUSY_TIMEOUT_MS = 5000


def db_path() -> str:
    """当前数据库绝对路径（测试可 monkeypatch `models.db.DB_PATH`）。"""
    return DB_PATH


def connect(path: str | None = None, readonly: bool = False) -> sqlite3.Connection:
    """打开连接并套用统一 PRAGMA。

    Args:
        path: 库路径，默认 `databases/face_system.db`
        readonly: 只读连接（不会触发 WAL 写入）
    """
    target = path or db_path()
    if readonly and os.path.exists(target):
        conn = sqlite3.connect(f'file:{target}?mode=ro', uri=True, timeout=5.0)
    else:
        os.makedirs(os.path.dirname(target) or '.', exist_ok=True)
        conn = sqlite3.connect(target, timeout=5.0)

    conn.row_factory = sqlite3.Row
    if not readonly:
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute(f'PRAGMA busy_timeout={BUSY_TIMEOUT_MS}')
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


@contextmanager
def tx(path: str | None = None):
    """短事务上下文：正常结束提交，异常回滚，最后必关连接。

        with db.tx() as cur:
            cur.execute(...)
    """
    conn = connect(path)
    try:
        cur = conn.cursor()
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def read(path: str | None = None):
    """只读取数上下文（不写库）。"""
    conn = connect(path)
    try:
        yield conn
    finally:
        conn.close()


def query(sql: str, params: tuple = (), path: str | None = None) -> list:
    """查询并返回 dict 列表（最常用的一条捷径）。"""
    with read(path) as conn:
        return [dict(r) for r in conn.execute(sql, params)]


def query_one(sql: str, params: tuple = (), path: str | None = None) -> dict | None:
    rows = query(sql, params, path)
    return rows[0] if rows else None


def execute(sql: str, params: tuple = (), path: str | None = None) -> int:
    """执行写语句，返回 lastrowid。"""
    with tx(path) as cur:
        cur.execute(sql, params)
        return cur.lastrowid


def backup_to(dest_path: str, path: str | None = None) -> str:
    """用 SQLite 官方 backup API 把当前库快照到 dest_path（运行中也安全）。"""
    src = connect(path, readonly=True)
    os.makedirs(os.path.dirname(dest_path) or '.', exist_ok=True)
    dst = sqlite3.connect(dest_path)
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()
    return dest_path


def integrity_ok(path: str | None = None) -> bool:
    with read(path) as conn:
        return conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
