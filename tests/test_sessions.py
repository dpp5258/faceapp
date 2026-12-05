"""令牌落库（sessions 表）验收测试 — tests/test_sessions.py

核心需求：**后端重启不该让已登录用户掉线。**

原来令牌存在 `services/auth_service.py` 的 `_tokens = {}` 里，进程一重启
（改代码 / 重新部署 / 断电重开）所有会话全丢。真实系统不是这样的：
教务系统重启服务时，正在填表的学生不会被跳回登录页。

这个文件把"重启后仍然有效"变成一条自动断言 —— 用**新进程**去校验旧进程签出的
令牌，这是"重启"最忠实的模拟（不是清缓存、不是重新 import）。
"""

import os
import subprocess
import sys
import time

import pytest

from conftest import BASE_DIR

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

from scripts import create_tables                # noqa: E402
from models import db                            # noqa: E402
from services import auth_service                # noqa: E402


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    """临时库（含 sessions 表）+ 一个已注册用户，返回 (db_path, user_id)。"""
    db_path = str(tmp_path / 'sessions.db')
    create_tables.create_all(db_path)
    monkeypatch.setattr(db, 'DB_PATH', db_path)
    # ensure_sessions_table 按路径缓存；临时库路径每次都不同，所以不会互相干扰
    uid = auth_service.register('sessu', 'sess123456')['id']
    return db_path, uid


def _session_rows(db_path):
    import sqlite3
    conn = sqlite3.connect(db_path)
    try:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute('SELECT * FROM sessions')]
    finally:
        conn.close()


# ══════════════════════════════════════════════════════════
# 1. 核心：跨进程（= 后端重启）仍然有效
# ══════════════════════════════════════════════════════════
def test_token_survives_process_restart(fresh_db):
    """在**新进程**里校验旧进程签出的令牌 —— 这就是"重启后端"。

    断言的是修复前一定失败的那条：令牌原来只在本进程内存里，
    新进程的 `_tokens` 是空的，必然校验失败。
    """
    db_path, uid = fresh_db
    token = auth_service.issue_token(uid)

    code = (
        'import sys; sys.path.insert(0, %r)\n'
        'from models import db\n'
        'db.DB_PATH = %r\n'
        'from services import auth_service\n'
        'print(auth_service.resolve_token(%r))\n'
    ) % (BASE_DIR, db_path, token)

    out = subprocess.run([sys.executable, '-c', code],
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == str(uid), f'新进程里令牌失效了: {out.stdout!r} / {out.stderr!r}'


def test_multiple_sessions_coexist(fresh_db):
    """同一用户可以同时在多台设备登录，各自独立。"""
    _, uid = fresh_db
    a = auth_service.issue_token(uid)
    b = auth_service.issue_token(uid)
    assert a != b
    assert auth_service.resolve_token(a) == uid
    assert auth_service.resolve_token(b) == uid

    # 注销其中一个不影响另一个
    assert auth_service.revoke_token(a) is True
    assert auth_service.resolve_token(a) is None
    assert auth_service.resolve_token(b) == uid


# ══════════════════════════════════════════════════════════
# 2. 库里存的是哈希，不是明文令牌
# ══════════════════════════════════════════════════════════
def test_db_never_stores_plaintext_token(fresh_db):
    """库泄露时必须拿不到可用令牌 —— 这是落库最关键的安全前提。"""
    db_path, uid = fresh_db
    token = auth_service.issue_token(uid)

    rows = _session_rows(db_path)
    assert len(rows) == 1
    blob = str(rows[0])
    assert token not in blob, '明文令牌出现在库里！'
    assert rows[0]['token_hash'] == auth_service._token_hash(token)
    assert len(rows[0]['token_hash']) == 64, '应为 sha256 十六进制'


def test_plaintext_token_absent_from_whole_db_file(fresh_db):
    """整库文件里也不该能找到令牌明文（防止有人又加一条写明文的分支）。"""
    import sqlite3
    db_path, uid = fresh_db
    token = auth_service.issue_token(uid)
    # 把 WAL 合并进主库文件，避免只读到旧快照而漏判
    conn = sqlite3.connect(db_path)
    try:
        conn.execute('PRAGMA wal_checkpoint(FULL)')
    finally:
        conn.close()
    with open(db_path, 'rb') as f:
        raw = f.read()
    assert token.encode() not in raw


# ══════════════════════════════════════════════════════════
# 3. 过期 / 清理
# ══════════════════════════════════════════════════════════
def test_expired_token_rejected_and_deleted(fresh_db):
    db_path, uid = fresh_db
    token = auth_service.issue_token(uid, ttl=-1)
    assert auth_service.resolve_token(token) is None
    # 命中过期分支时应顺手删掉这条死会话
    assert _session_rows(db_path) == []


def test_purge_expired_tokens(fresh_db):
    db_path, uid = fresh_db
    live = auth_service.issue_token(uid)
    auth_service.issue_token(uid, ttl=-10)
    auth_service.issue_token(uid, ttl=-100)

    removed = auth_service.purge_expired_tokens()
    assert removed == 2
    rows = _session_rows(db_path)
    assert len(rows) == 1
    assert auth_service.resolve_token(live) == uid


# ══════════════════════════════════════════════════════════
# 4. 滑动续期：活跃用户不会"登录满 12 小时"被踢
# ══════════════════════════════════════════════════════════
def test_active_token_gets_renewed(fresh_db):
    db_path, uid = fresh_db
    # 造一个"已经过了大半"的令牌：剩余时间不足 TTL-续期间隔
    token = auth_service.issue_token(uid, ttl=auth_service.TOKEN_TTL_SECONDS
                                     - auth_service.TOKEN_RENEW_INTERVAL - 10)
    before = _session_rows(db_path)[0]['expires_at']

    time.sleep(0.01)
    assert auth_service.resolve_token(token) == uid

    after = _session_rows(db_path)[0]['expires_at']
    assert after > before, '访问后没有续期'
    assert after - time.time() > auth_service.TOKEN_TTL_SECONDS - 60, '续期后应接近满额'


def test_freshly_issued_token_is_not_rewritten(fresh_db):
    """刚签发的令牌不该每次访问都写库（续期必须节流）。"""
    db_path, uid = fresh_db
    token = auth_service.issue_token(uid)
    before = _session_rows(db_path)[0]['expires_at']

    for _ in range(3):
        assert auth_service.resolve_token(token) == uid

    after = _session_rows(db_path)[0]['expires_at']
    assert after == before, '刚签发的令牌被无谓地续期了'


# ══════════════════════════════════════════════════════════
# 5. 失效的四种来源
# ══════════════════════════════════════════════════════════
def test_change_password_revokes_every_session(fresh_db):
    """改密码 = 所有设备下线（换手机号同理，走同一个 revoke_all）。"""
    db_path, uid = fresh_db
    a = auth_service.issue_token(uid)
    b = auth_service.issue_token(uid)

    auth_service.change_password(uid, 'sess123456', 'sess654321')
    assert auth_service.resolve_token(a) is None
    assert auth_service.resolve_token(b) is None
    assert _session_rows(db_path) == []


def test_token_version_bump_invalidates_without_deleting(fresh_db):
    """另一个进程改了密码（token_version +1）时，本进程的令牌也要失效。"""
    db_path, uid = fresh_db
    token = auth_service.issue_token(uid)

    # 绕过 revoke_all，只加版本号，模拟"另一个进程改的密码"
    db.execute('UPDATE users SET token_version = COALESCE(token_version, 0) + 1 WHERE id = ?',
               (uid,))
    assert auth_service.resolve_token(token) is None


def test_token_of_deleted_user_is_rejected(fresh_db):
    """账号被删 → 会话随 FK 级联删除（`ON DELETE CASCADE`），令牌自然失效。

    注：`security_logs` / `assessments` 对 users 也建了外键但**没有级联**
    （审计与检测记录不该因为删账号就被静默抹掉），所以这里先清它们。
    """
    db_path, uid = fresh_db
    token = auth_service.issue_token(uid)
    db.execute('DELETE FROM security_logs WHERE user_id = ?', (uid,))
    db.execute('DELETE FROM users WHERE id = ?', (uid,))
    assert _session_rows(db_path) == [], '删用户后会话行应被级联删除'
    assert auth_service.resolve_token(token) is None


def test_garbage_token_is_rejected(fresh_db):
    fresh_db
    for bad in ('', None, 'not-a-real-token', 'a' * 64):
        assert auth_service.resolve_token(bad) is None


# ══════════════════════════════════════════════════════════
# 6. 自愈：老库没有 sessions 表时自动补建
# ══════════════════════════════════════════════════════════
def test_missing_sessions_table_is_created_automatically(tmp_path, monkeypatch):
    """部署漏跑迁移时不能让"所有人都登不进来"，必须自动补建。

    这里只建 users 表（含一个 id=1 的用户），故意不带 sessions。
    """
    import sqlite3
    db_path = str(tmp_path / 'old.db')
    conn = sqlite3.connect(db_path)
    conn.execute('''CREATE TABLE users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE, password TEXT NOT NULL,
        status TEXT DEFAULT 'approved', token_version INTEGER DEFAULT 0)''')
    conn.execute("INSERT INTO users (id, username, password) VALUES (1, 'old', 'x')")
    conn.commit()
    conn.close()

    monkeypatch.setattr(db, 'DB_PATH', db_path)
    assert not _has_table(db_path), 'sessions 表本不该存在'

    token = auth_service.issue_token(1)
    assert _has_table(db_path), 'sessions 表没有被自动补建'
    assert auth_service.resolve_token(token) == 1


def _has_table(db_path):
    import sqlite3
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='sessions'"
        ).fetchone() is not None
    finally:
        conn.close()
