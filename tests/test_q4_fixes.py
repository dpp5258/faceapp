"""Q4 复核修复的验收测试 — tests/test_q4_fixes.py

覆盖 Q4 提出的 6 条 + 参数错误统一：

  1. 同键并发提交只落一条（原子登记 + 数据库唯一索引）
  2. 跨进程改密后旧令牌失效（凭据版本持久化）
  3. 桌面改密窗口接入新密码服务（哈希账号可用）
  4. 中文密码不再 500（bytes 比较）
  5. 超尺寸/损坏图片在解码前被拒、解码异常统一 400
  6. 检测不阻塞事件循环（并发心跳不被拖慢）
  7. 参数校验错误统一成 {code, message, fields}
"""

import io
import os
import sqlite3
import sys
import threading
import time

import pytest

from conftest import BASE_DIR, load

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

pytest.importorskip('httpx')
from fastapi.testclient import TestClient     # noqa: E402

from scripts import create_tables             # noqa: E402
from models import db                         # noqa: E402
from services import auth_service             # noqa: E402


@pytest.fixture()
def api(tmp_path, monkeypatch):
    db_path = str(tmp_path / 'q4.db')
    create_tables.create_all(db_path)
    monkeypatch.setattr(db, 'DB_PATH', db_path)

    from services import assessment_service as svc
    monkeypatch.setattr(svc, 'DB_PATH', db_path)
    monkeypatch.setattr(svc, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    auth_service.reset_tokens()

    from backend.main import app
    client = TestClient(app)
    auth_service.register('alice', 'alice123456')
    return client


def _token(client):
    r = client.post('/api/user/login', json={'username': 'alice', 'password': 'alice123456'})
    assert r.status_code == 200, r.text
    return r.json()['token']


def _img_bytes():
    import cv2
    from conftest import sample_images
    fx = sample_images(1)[0]        # 样本不入库：缺失时 skip（CI / 新克隆）
    ok, buf = cv2.imencode('.png', load(fx))
    assert ok
    return buf.tobytes()


# ── 1. 同键并发只落一条 ─────────────────────────────────────
def test_concurrent_same_key_writes_one_record(api):
    token = _token(api)
    hdr = {'Authorization': f'Bearer {token}', 'Idempotency-Key': 'concurrent-1'}
    data = _img_bytes()
    results, errors = [], []

    def call():
        try:
            r = api.post('/api/assessments',
                         files={'image': ('a.png', data, 'image/png')},
                         headers=hdr)
            results.append((r.status_code, r.json().get('id')))
        except Exception as e:                              # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=call) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, errors[:2]
    ids = {i for code, i in results if code == 200}
    assert len(ids) == 1, f'同键并发出现了多个记录 id: {ids}'
    rows = db.query('SELECT id FROM assessments')
    assert len(rows) == 1, f'数据库里写入了 {len(rows)} 条（应只有 1 条）'


# ── 2. 跨进程改密后旧令牌失效 ───────────────────────────────
def test_token_invalidated_after_external_password_change(api, tmp_path):
    token = _token(api)
    hdr = {'Authorization': f'Bearer {token}'}
    assert api.get('/api/user/profile', headers=hdr).status_code == 200

    # 模拟"另一个进程"改密：直接用另一个连接改库并 bump token_version
    other = sqlite3.connect(str(tmp_path / 'q4.db'))
    other.execute('UPDATE users SET token_version = COALESCE(token_version,0)+1 '
                  "WHERE username='alice'")
    other.commit()
    other.close()

    assert api.get('/api/user/profile', headers=hdr).status_code == 401, \
        '另一个进程改密后，旧令牌仍然有效'


# ── 3. 哈希账号也能改密（Q4 原始 bug：明文比对导致哈希账号改不了）──────
def test_change_password_service_accepts_hashed_account(api):
    """Q4 #3 回归：改密必须走哈希校验。

    历史上 `UserController.update_password()` 用 `user[2] != old_password` 做明文比对，
    哈希账号即使输对旧密码也提示「旧密码错误」。现在统一走
    `auth_service.change_password()`（PBKDF2 校验 + token_version 递增）。

    桌面端删掉后这条回归改在服务层验证 —— 它本来就是服务层的契约。
    """
    assert auth_service.change_password(1, 'alice123456', 'newpass123') is True

    row = db.query_one("SELECT password FROM users WHERE username='alice'")
    assert auth_service.is_hashed(row['password']), '改密后必须仍是哈希'
    assert auth_service.verify_password('newpass123', row['password'])[0]

    # 旧密码不再可用
    with pytest.raises(auth_service.AuthError):
        auth_service.login('alice', 'alice123456')


# ── 4. 中文密码不再 500 ────────────────────────────────────
def test_chinese_password_login_and_upgrade(api):
    db.execute("INSERT INTO users (username, password, status) "
               "VALUES ('zh', '密码123456', 'approved')")
    r = api.post('/api/user/login', json={'username': 'zh', 'password': '密码123456'})
    assert r.status_code == 200, r.text
    row = db.query_one("SELECT password FROM users WHERE username='zh'")
    assert auth_service.is_hashed(row['password']), '中文明文密码未升级为哈希'
    # 升级后仍能登录
    r2 = api.post('/api/user/login', json={'username': 'zh', 'password': '密码123456'})
    assert r2.status_code == 200


# ── 5. 尺寸检查与解码异常 ──────────────────────────────────
def test_oversize_png_rejected_before_decode(api):
    import struct
    import zlib

    token = _token(api)
    hdr = {'Authorization': f'Bearer {token}'}

    # 手工构造一个"声明 20000x20000"的 PNG 头（不真正解码）
    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data +
                struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', 20000, 20000, 8, 2, 0, 0, 0))
           + chunk(b'IEND', b''))
    r = api.post('/api/assessments',
                 files={'image': ('huge.png', png, 'image/png')}, headers=hdr)
    assert r.status_code == 413, r.text
    assert r.json()['detail']['code'] == 'IMAGE_TOO_LARGE_DIM'


def test_corrupt_image_returns_400_not_500(api):
    token = _token(api)
    hdr = {'Authorization': f'Bearer {token}'}
    corrupt = b'\x89PNG\r\n\x1a\n' + b'\x00' * 40      # 头合法、内容损坏
    r = api.post('/api/assessments',
                 files={'image': ('bad.png', corrupt, 'image/png')}, headers=hdr)
    assert r.status_code in (400, 413), r.text
    assert r.json()['detail']['code'] in ('DECODE_FAILED', 'IMAGE_TOO_LARGE_DIM')


# ── 6. 检测不阻塞事件循环 ──────────────────────────────────
def test_detection_does_not_block_event_loop(api, monkeypatch):
    """检测耗时 1s 时，并发的 /api/ping 必须能很快返回。"""
    from services import assessment_service as svc

    real = svc.analyze

    def slow(*a, **k):
        time.sleep(1.0)
        return real(*a, **k)

    monkeypatch.setattr(svc, 'analyze', slow)

    token = _token(api)
    hdr = {'Authorization': f'Bearer {token}'}
    data = _img_bytes()
    result = {}

    def upload():
        r = api.post('/api/assessments',
                     files={'image': ('a.png', data, 'image/png')}, headers=hdr)
        result['code'] = r.status_code

    t = threading.Thread(target=upload, daemon=True)
    t.start()
    time.sleep(0.15)                       # 让上传请求进入检测阶段

    t0 = time.time()
    ping = api.get('/api/ping')
    heartbeat = time.time() - t0
    t.join(timeout=30)

    assert ping.status_code == 200
    assert heartbeat < 0.5, f'心跳被检测阻塞了 {heartbeat:.2f}s（应 < 0.5s）'


# ── 7. 参数校验错误统一结构 ────────────────────────────────
def test_validation_error_has_unified_shape(api):
    r = api.post('/api/user/login', json={'username': 'alice'})     # 缺 password
    assert r.status_code == 422
    det = r.json()['detail']
    assert det['code'] == 'VALIDATION_ERROR'
    assert det['message'] and isinstance(det['fields'], list)
    assert det['fields'][0]['field']
