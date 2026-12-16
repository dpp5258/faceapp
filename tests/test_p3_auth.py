"""P3 鉴权与后端契约验收测试 — tests/test_p3_auth.py

对应 `06-开发阶段计划.md` 的 **P3 与 Gate 3**：
「越权访问返回 404/403 且不泄露存在性；密码库中无明文；TestClient 覆盖关键路径」。

覆盖：
  1. 密码哈希/校验；历史明文自动升级
  2. 登录拒绝错误密码 / 禁用账号；允许 pending（带提示）
  3. 令牌签发/过期/注销/改密后失效
  4. API：未登录 401；正常上传 200；越权 404；图片越权 404
  5. 上传限制：超大体积 413、超大像素 413、格式非法 400、无人脸 422
  6. 幂等：同 key 重复提交只建一条记录
"""

import os
import sys

import cv2
import numpy as np
import pytest

from conftest import BASE_DIR, load

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

pytest.importorskip('httpx')          # TestClient 依赖
from fastapi.testclient import TestClient   # noqa: E402

from scripts import create_tables           # noqa: E402
from models import db                       # noqa: E402
from services import auth_service           # noqa: E402


# ══════════════════════════════════════════════════════════
# 装置：临时库 + TestClient
# ══════════════════════════════════════════════════════════
@pytest.fixture()
def api(tmp_path, monkeypatch):
    db_path = str(tmp_path / 'api.db')
    create_tables.create_all(db_path)
    monkeypatch.setattr(db, 'DB_PATH', db_path)

    from services import assessment_service as svc
    monkeypatch.setattr(svc, 'DB_PATH', db_path)
    monkeypatch.setattr(svc, 'UPLOAD_DIR', str(tmp_path / 'uploads'))

    auth_service.reset_tokens()

    from backend.main import app
    client = TestClient(app)

    # 两个用户：A（approved）与 B（approved），用于越权测试
    auth_service.register('alice', 'alice123456')
    auth_service.register('bob', 'bob123456')
    return client


def _login(client, username, password):
    r = client.post('/api/user/login', json={'username': username, 'password': password})
    assert r.status_code == 200, r.text
    return r.json()['token']


def _img_bytes(scale=1.0):
    from conftest import sample_images
    fx = sample_images(1)[0]        # 样本不入库：缺失时 skip（CI / 新克隆）
    img = load(fx)
    if scale != 1.0:
        import cv2
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    ok, buf = __import__('cv2').imencode('.png', img)
    assert ok
    return buf.tobytes()


# ══════════════════════════════════════════════════════════
# 1. 密码
# ══════════════════════════════════════════════════════════
def test_password_hash_roundtrip_and_legacy_upgrade(tmp_path, monkeypatch):
    h = auth_service.hash_password('secret123')
    assert h.startswith('pbkdf2_sha256$') and 'secret123' not in h
    assert auth_service.verify_password('secret123', h) == (True, False)
    assert auth_service.verify_password('wrong', h)[0] is False

    # 历史明文
    ok, upgrade = auth_service.verify_password('plain123', 'plain123')
    assert ok is True and upgrade is True

    # 登录后自动升级为哈希
    db_path = str(tmp_path / 'legacy.db')
    create_tables.create_all(db_path)
    monkeypatch.setattr(db, 'DB_PATH', db_path)
    db.execute("INSERT INTO users (username, password, status) "
               "VALUES ('legacy', 'plain123', 'approved')")
    auth_service.login('legacy', 'plain123')
    row = db.query_one("SELECT password FROM users WHERE username='legacy'")
    assert auth_service.is_hashed(row['password']), '历史明文未被升级为哈希'


# ══════════════════════════════════════════════════════════
# 2. 登录状态
# ══════════════════════════════════════════════════════════
def test_login_rejects_bad_password_and_banned(api):
    r = api.post('/api/user/login', json={'username': 'alice', 'password': 'wrong-pass'})
    assert r.status_code == 401 and r.json()['detail']['code'] == 'BAD_PASSWORD'

    r = api.post('/api/user/login', json={'username': 'nobody', 'password': 'x'})
    assert r.status_code == 401 and r.json()['detail']['code'] == 'USER_NOT_FOUND'

    db.execute("UPDATE users SET status='banned' WHERE username='bob'")
    r = api.post('/api/user/login', json={'username': 'bob', 'password': 'bob123456'})
    assert r.status_code == 403 and r.json()['detail']['code'] == 'ACCOUNT_DISABLED'


def test_pending_user_can_login_with_warning(api):
    db.execute("UPDATE users SET status='pending' WHERE username='alice'")
    r = api.post('/api/user/login', json={'username': 'alice', 'password': 'alice123456'})
    assert r.status_code == 200
    assert r.json()['user']['status'] == 'pending'
    assert r.json()['user']['status_warning']


# ══════════════════════════════════════════════════════════
# 3. 令牌生命周期
# ══════════════════════════════════════════════════════════
def test_token_lifecycle(api):
    token = _login(api, 'alice', 'alice123456')
    assert auth_service.resolve_token(token) is not None

    r = api.get('/api/user/profile', headers={'Authorization': f'Bearer {token}'})
    assert r.status_code == 200 and r.json()['user']['username'] == 'alice'

    # 注销后失效
    api.post('/api/user/logout', headers={'Authorization': f'Bearer {token}'})
    r = api.get('/api/user/profile', headers={'Authorization': f'Bearer {token}'})
    assert r.status_code == 401

    # 过期令牌
    t2 = auth_service.issue_token(1, ttl=-1)
    assert auth_service.resolve_token(t2) is None

    # 改密后全部令牌失效
    t3 = auth_service.issue_token(1)
    auth_service.change_password(1, 'alice123456', 'alice654321')
    assert auth_service.resolve_token(t3) is None


# ══════════════════════════════════════════════════════════
# 4. 鉴权与归属
# ══════════════════════════════════════════════════════════
def test_requires_token(api):
    for method, url in (('get', '/api/assessments'),):
        assert getattr(api, method)(url).status_code == 401
    r = api.post('/api/assessments', files={'image': ('a.jpg', _img_bytes(), 'image/jpeg')})
    assert r.status_code == 401


def test_cross_user_access_is_denied(api):
    token_a = _login(api, 'alice', 'alice123456')
    token_b = _login(api, 'bob', 'bob123456')

    r = api.post('/api/assessments',
                 files={'image': ('a.png', _img_bytes(), 'image/png')},
                 data={'gender': 'female'},
                 headers={'Authorization': f'Bearer {token_a}'})
    assert r.status_code == 200, r.text
    rid = r.json()['id']

    # A 自己能看
    assert api.get(f'/api/assessments/{rid}',
                   headers={'Authorization': f'Bearer {token_a}'}).status_code == 200
    assert api.get(f'/api/assessments/{rid}/image',
                   headers={'Authorization': f'Bearer {token_a}'}).status_code == 200

    # B 不能看详情，也不能看图；且不泄露记录是否存在（统一 404）
    assert api.get(f'/api/assessments/{rid}',
                   headers={'Authorization': f'Bearer {token_b}'}).status_code == 404
    assert api.get(f'/api/assessments/{rid}/image',
                   headers={'Authorization': f'Bearer {token_b}'}).status_code == 404

    # B 的列表里看不到 A 的记录
    lst = api.get('/api/assessments', headers={'Authorization': f'Bearer {token_b}'}).json()
    assert lst['total'] == 0


# ══════════════════════════════════════════════════════════
# 5. 上传限制
# ══════════════════════════════════════════════════════════
def test_upload_limits(api):
    from backend.config import MAX_UPLOAD_BYTES
    token = _login(api, 'alice', 'alice123456')
    hdr = {'Authorization': f'Bearer {token}'}

    r = api.post('/api/assessments',
                 files={'image': ('bad.txt', b'not an image', 'text/plain')},
                 headers=hdr)
    assert r.status_code == 400 and r.json()['detail']['code'] == 'BAD_EXT'

    r = api.post('/api/assessments',
                 files={'image': ('big.jpg', b'x' * (MAX_UPLOAD_BYTES + 1), 'image/jpeg')},
                 headers=hdr)
    assert r.status_code == 413 and r.json()['detail']['code'] == 'IMAGE_TOO_LARGE'

    # 超大像素（用 1/8 解码探针反推）：先造一张足够大的纯色图
    import cv2
    huge = np.full((9000, 9000, 3), 128, np.uint8)
    ok, buf = cv2.imencode('.jpg', huge)
    assert ok
    r = api.post('/api/assessments',
                 files={'image': ('huge.jpg', buf.tobytes(), 'image/jpeg')}, headers=hdr)
    assert r.status_code == 413 and r.json()['detail']['code'] == 'IMAGE_TOO_LARGE_DIM'

    # 无人脸
    import cv2 as cv
    blank = np.full((800, 800, 3), 120, np.uint8)
    ok, buf2 = cv.imencode('.png', blank)
    r = api.post('/api/assessments',
                 files={'image': ('blank.png', buf2.tobytes(), 'image/png')}, headers=hdr)
    assert r.status_code == 422 and r.json()['detail']['code'] == 'NO_FACE'


# ══════════════════════════════════════════════════════════
# 6. 幂等
# ══════════════════════════════════════════════════════════
def test_idempotent_upload(api):
    token = _login(api, 'alice', 'alice123456')
    hdr = {'Authorization': f'Bearer {token}', 'Idempotency-Key': 'k-001'}
    files = {'image': ('a.png', _img_bytes(), 'image/png')}

    r1 = api.post('/api/assessments', files=files, headers=hdr)
    r2 = api.post('/api/assessments', files=files, headers=hdr)
    assert r1.status_code == r2.status_code == 200
    assert r1.json()['id'] == r2.json()['id'], '同 key 重复提交建了两条记录'
    assert r2.json().get('idempotent_replay') is True

    rows = db.query('SELECT id FROM assessments')
    assert len(rows) == 1

    # 不同 key 应正常新建
    r3 = api.post('/api/assessments', files=files,
                  headers={'Authorization': f'Bearer {token}',
                           'Idempotency-Key': 'k-002'})
    assert r3.json()['id'] != r1.json()['id']


def test_upload_saves_acne_visual_for_history(api):
    token = _login(api, 'alice', 'alice123456')
    headers = {'Authorization': f'Bearer {token}'}
    db.execute('DROP TABLE assessment_visuals')  # Simulate a database from before the feature.
    old_id = db.execute("INSERT INTO assessments (user_id) VALUES (1)")
    assert api.get(f'/api/assessments/{old_id}', headers=headers).json().get('visuals') is None

    response = api.post('/api/assessments',
                        files={'image': ('face.png', _img_bytes(), 'image/png')},
                        headers={**headers, 'Idempotency-Key': 'acne-visual-history'})
    assert response.status_code == 200, response.text
    payload = response.json()
    acne = payload['visuals']['acne']
    assert payload['visuals']['capture_quality'] == payload['quality_report']
    assert 0 <= payload['visuals']['photo_quality']['score'] <= 100
    width, height = acne['size']
    assert width > 0 and height > 0
    assert len(acne['face_outline']) >= 3
    assert acne['regions']
    for region in acne['regions'].values():
        left, top, crop_width, crop_height = region['bounds']
        assert crop_width > 0 and crop_height > 0
        assert 0 <= left < left + crop_width <= width
        assert 0 <= top < top + crop_height <= height
        assert all(left <= x < left + crop_width and top <= y < top + crop_height
                   for x, y in region['spots'])

    record_id = payload['id']
    stored = api.get(f'/api/assessments/{record_id}', headers=headers)
    assert stored.status_code == 200
    assert stored.json()['visuals'] == payload['visuals']
    assert api.get(f'/api/assessments/{record_id}/image', headers=headers).status_code == 200
    other = _login(api, 'bob', 'bob123456')
    assert api.get(f'/api/assessments/{record_id}',
                   headers={'Authorization': f'Bearer {other}'}).status_code == 404
    for kind in ('redness', 'texture', 'brightness', 'brightness_full'):
        assert payload['visuals'][kind]['bounds']
        url = f'/api/assessments/{record_id}/visuals/{kind}'
        asset = api.get(url, headers=headers)
        assert asset.status_code == 200
        assert asset.headers['content-type'].startswith('image/')
        assert len(asset.content) > 100
        assert api.get(url, headers={'Authorization': f'Bearer {other}'}).status_code == 404

    full_url = f'/api/assessments/{record_id}/visuals/brightness_full'
    full_brightness = api.get(full_url, headers=headers).content
    local_brightness = api.get(f'/api/assessments/{record_id}/visuals/brightness', headers=headers).content
    assert full_brightness != local_brightness
    assert payload['visuals']['brightness_full']['bounds'] == payload['visuals']['brightness']['bounds']
    assert payload['visuals']['brightness_full']['scale_max'] == payload['visuals']['brightness']['scale_max']
    # Older records have the same face geometry and photo, but no stored full-face picture.
    db.execute(
        "DELETE FROM assessment_visual_assets WHERE assessment_id = ? AND kind = 'brightness_full'",
        (record_id,),
    )
    rebuilt = api.get(full_url, headers=headers)
    assert rebuilt.status_code == 200
    assert rebuilt.content == full_brightness

    overlay_url = f'/api/assessments/{record_id}/visuals/redness_overlay'
    assert payload['visuals']['redness_overlay']['bounds'] == payload['visuals']['redness']['bounds']
    for preexisting in (False, True):
        if preexisting:
            db.execute(
                "DELETE FROM assessment_visual_assets WHERE assessment_id = ? AND kind = 'redness_overlay'",
                (record_id,),
            )
        overlay = api.get(overlay_url, headers=headers)
        assert overlay.status_code == 200
        assert overlay.headers['content-type'] == 'image/png'
        pixels = cv2.imdecode(np.frombuffer(overlay.content, np.uint8), cv2.IMREAD_UNCHANGED)
        assert pixels.shape[2] == 4
        assert tuple(pixels.shape[1::-1]) == tuple(payload['visuals']['redness']['size'])
        mask = pixels[..., 3] > 0
        assert mask.any() and not mask.all()
        assert (pixels[mask, :3] == [65, 27, 221]).all()
    assert api.get(overlay_url, headers={'Authorization': f'Bearer {other}'}).status_code == 404
    assert api.delete(f'/api/assessments/{record_id}', headers=headers).status_code == 200
    assert db.query_one('SELECT * FROM assessment_visuals WHERE assessment_id = ?', (record_id,)) is None
    assert db.query_one('SELECT * FROM assessment_visual_assets WHERE assessment_id = ?', (record_id,)) is None


# ══════════════════════════════════════════════════════════
# 7. 密码库中不得出现明文
# ══════════════════════════════════════════════════════════
def test_no_plaintext_password_in_db(api):
    rows = db.query('SELECT username, password FROM users')
    for r in rows:
        assert auth_service.is_hashed(r['password']), f'{r["username"]} 密码仍是明文'
        assert r['password'] not in ('alice123456', 'bob123456')

