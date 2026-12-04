"""账号自助接口测试 — tests/test_user_api.py

对应 2026-12-04 的后端补全（P0）：新增三个**任何前端都要用**的接口

    PATCH  /api/user/profile      改用户名 / 手机号
    POST   /api/user/password     改密码
    DELETE /api/assessments/{id}  删记录

写这些测试的理由不是"覆盖率"，而是这三件事以前**只有桌面端能做**（逻辑在
`Controllers/user_controller.py`，直连 SQLite）。下沉到 `services/user_service.py`
之后必须证明：HTTP 这条路与桌面端行为一致，且越权拿不到别人的数据。
"""

import os
import sys

import pytest

from conftest import BASE_DIR

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

pytest.importorskip('httpx')                 # TestClient 依赖
from fastapi.testclient import TestClient    # noqa: E402

from scripts import create_tables            # noqa: E402
from models import db                        # noqa: E402
from services import auth_service            # noqa: E402


# ══════════════════════════════════════════════════════════
# 装置：临时库 + TestClient（两个用户，用于越权）
# ══════════════════════════════════════════════════════════
@pytest.fixture()
def api(tmp_path, monkeypatch):
    db_path = str(tmp_path / 'user_api.db')
    create_tables.create_all(db_path)
    monkeypatch.setattr(db, 'DB_PATH', db_path)

    from services import assessment_service as svc
    monkeypatch.setattr(svc, 'DB_PATH', db_path)
    monkeypatch.setattr(svc, 'UPLOAD_DIR', str(tmp_path / 'uploads'))

    # 让删记录时的图片清理落在临时目录里，绝不碰仓库的 uploads/
    from backend.routers import assessment as assessment_router
    monkeypatch.setattr(assessment_router, 'BASE_DIR', str(tmp_path))

    auth_service.reset_tokens()

    from backend.main import app
    client = TestClient(app)
    auth_service.register('alice', 'alice123456')
    auth_service.register('bob', 'bob123456')
    return client


def _login(client, username, password):
    r = client.post('/api/user/login', json={'username': username, 'password': password})
    assert r.status_code == 200, r.text
    return r.json()['token']


def _auth(token):
    return {'Authorization': f'Bearer {token}'}


def _uid(username):
    return db.query_one('SELECT id FROM users WHERE username = ?', (username,))['id']


def _add_record(user_id, image_path=None, score=66.6):
    """直接插一条记录（不跑 CV，测试只关心接口行为）。"""
    return db.execute(
        'INSERT INTO assessments (user_id, skin_score, acne_score, pore_score, '
        'redness_score, uniform_score, algorithm_version, quality_flag, data_status, '
        'is_demo, image_path) '
        "VALUES (?, ?, 80.0, 70.0, 60.0, 75.0, 'cv-1.4.0', 'ok', 'ok', 0, ?)",
        (user_id, score, image_path))


def _logs_of(user_id, log_type):
    return db.query(
        'SELECT details FROM security_logs WHERE user_id = ? AND log_type = ?',
        (user_id, log_type))


# ══════════════════════════════════════════════════════════
# 1. 未登录一律 401
# ══════════════════════════════════════════════════════════
@pytest.mark.parametrize('method,path,body', [
    ('patch', '/api/user/profile', {'username': 'newname'}),
    ('post', '/api/user/password', {'old_password': 'alice123456', 'new_password': 'alice654321'}),
    ('delete', '/api/assessments/1', None),
])
def test_requires_token(api, method, path, body):
    r = getattr(api, method)(path, json=body) if body is not None else getattr(api, method)(path)
    assert r.status_code == 401, r.text
    assert r.json()['detail']['code'] == 'UNAUTHORIZED'


# ══════════════════════════════════════════════════════════
# 2. 改资料：PATCH /api/user/profile
# ══════════════════════════════════════════════════════════
def test_update_username_ok(api):
    token = _login(api, 'alice', 'alice123456')
    r = api.patch('/api/user/profile', json={'username': 'alice2'}, headers=_auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['ok'] is True and body['changed'] == ['username']
    assert body['user']['username'] == 'alice2'
    # 落库生效
    assert db.query_one('SELECT username FROM users WHERE id = ?',
                        (_uid('alice2'),))['username'] == 'alice2'
    # 审计日志
    logs = _logs_of(_uid('alice2'), 'update_username')
    assert logs and 'alice -> alice2' in logs[0]['details']


def test_update_username_taken(api):
    token = _login(api, 'alice', 'alice123456')
    r = api.patch('/api/user/profile', json={'username': 'bob'}, headers=_auth(token))
    assert r.status_code == 400
    assert r.json()['detail']['code'] == 'USERNAME_TAKEN'
    # 没被改掉
    assert db.query_one('SELECT username FROM users WHERE id = ?',
                        (_uid('alice'),))['username'] == 'alice'


@pytest.mark.parametrize('name', ['a', 'x' * 21, '   '])       # 太短 / 太长 / 全空白
def test_update_username_bad_length(api, name):
    token = _login(api, 'alice', 'alice123456')
    r = api.patch('/api/user/profile', json={'username': name}, headers=_auth(token))
    assert r.status_code == 400
    assert r.json()['detail']['code'] == 'BAD_USERNAME'


def test_update_phone_ok_and_unbind(api):
    token = _login(api, 'alice', 'alice123456')
    uid = _uid('alice')

    r = api.patch('/api/user/profile', json={'phone': '13800001111'}, headers=_auth(token))
    assert r.status_code == 200, r.text
    assert r.json()['user']['phone'] == '13800001111'
    assert db.query_one('SELECT phone FROM users WHERE id = ?', (uid,))['phone'] == '13800001111'

    # 传空串 = 解绑
    r = api.patch('/api/user/profile', json={'phone': ''}, headers=_auth(token))
    assert r.status_code == 200, r.text
    assert r.json()['user']['phone'] is None
    assert db.query_one('SELECT phone FROM users WHERE id = ?', (uid,))['phone'] is None


def test_update_phone_bad(api):
    token = _login(api, 'alice', 'alice123456')
    r = api.patch('/api/user/profile', json={'phone': '1380000'}, headers=_auth(token))
    assert r.status_code == 400
    assert r.json()['detail']['code'] == 'BAD_PHONE'


def test_update_profile_nothing_to_do(api):
    token = _login(api, 'alice', 'alice123456')
    r = api.patch('/api/user/profile', json={}, headers=_auth(token))
    assert r.status_code == 400
    assert r.json()['detail']['code'] == 'NOTHING_TO_UPDATE'


def test_update_profile_cannot_touch_others(api):
    """body 里没有 user_id 这个字段 —— 改的永远是令牌对应的人。"""
    alice_token = _login(api, 'alice', 'alice123456')
    r = api.patch('/api/user/profile',
                  json={'username': 'renamed', 'user_id': _uid('bob')},
                  headers=_auth(alice_token))
    assert r.status_code == 200
    # bob 没被动
    assert db.query_one('SELECT username FROM users WHERE id = ?',
                        (_uid('bob'),))['username'] == 'bob'


# ══════════════════════════════════════════════════════════
# 3. 改密码：POST /api/user/password
# ══════════════════════════════════════════════════════════
def test_change_password_wrong_old(api):
    token = _login(api, 'alice', 'alice123456')
    r = api.post('/api/user/password',
                 json={'old_password': 'wrongpass', 'new_password': 'alice654321'},
                 headers=_auth(token))
    assert r.status_code == 401
    assert r.json()['detail']['code'] == 'BAD_PASSWORD'
    # 密码没变
    assert api.post('/api/user/login',
                    json={'username': 'alice', 'password': 'alice123456'}).status_code == 200


def test_change_password_too_short_is_rejected(api):
    token = _login(api, 'alice', 'alice123456')
    r = api.post('/api/user/password',
                 json={'old_password': 'alice123456', 'new_password': '123'},
                 headers=_auth(token))
    assert r.status_code == 422            # pydantic 层就挡掉（6-20 位）


def test_change_password_invalidates_old_tokens(api):
    """改密后：旧令牌失效、返回的新令牌可用、新密码能登录、旧密码不能。"""
    old_token = _login(api, 'alice', 'alice123456')

    r = api.post('/api/user/password',
                 json={'old_password': 'alice123456', 'new_password': 'alice654321'},
                 headers=_auth(old_token))
    assert r.status_code == 200, r.text
    new_token = r.json()['token']
    assert new_token and new_token != old_token

    # 旧令牌立刻失效
    assert api.get('/api/user/profile', headers=_auth(old_token)).status_code == 401
    # 新令牌可用
    assert api.get('/api/user/profile', headers=_auth(new_token)).status_code == 200
    # 新旧密码
    assert api.post('/api/user/login',
                    json={'username': 'alice', 'password': 'alice123456'}).status_code == 401
    assert api.post('/api/user/login',
                    json={'username': 'alice', 'password': 'alice654321'}).status_code == 200


def test_change_password_writes_audit(api):
    token = _login(api, 'alice', 'alice123456')
    api.post('/api/user/password',
             json={'old_password': 'alice123456', 'new_password': 'alice654321'},
             headers=_auth(token))
    rows = db.query("SELECT log_type FROM security_logs WHERE user_id = ? AND log_type LIKE '%password%'",
                    (_uid('alice'),))
    assert rows, '改密应留下审计记录'


# ══════════════════════════════════════════════════════════
# 4. 删记录：DELETE /api/assessments/{id}
# ══════════════════════════════════════════════════════════
def test_delete_own_record(api, tmp_path):
    alice_id = _uid('alice')
    img = tmp_path / 'uploads' / 'assessments'
    img.mkdir(parents=True)
    f = img / 'shot.png'
    f.write_bytes(b'fake')
    rid = _add_record(alice_id, image_path='uploads/assessments/shot.png')
    other = _add_record(alice_id, score=70.0)

    token = _login(api, 'alice', 'alice123456')
    r = api.delete(f'/api/assessments/{rid}', headers=_auth(token))
    assert r.status_code == 200, r.text
    assert r.json() == {'ok': True, 'id': rid, 'image_removed': True}

    # 记录没了、图片没了、另一条还在
    assert api.get(f'/api/assessments/{rid}', headers=_auth(token)).status_code == 404
    assert not f.exists()
    assert api.get(f'/api/assessments/{other}', headers=_auth(token)).status_code == 200
    assert db.query_one('SELECT COUNT(*) AS n FROM assessments WHERE user_id = ?',
                        (alice_id,))['n'] == 1


def test_delete_others_record_is_404(api):
    bob_id = _uid('bob')
    rid = _add_record(bob_id)
    token = _login(api, 'alice', 'alice123456')

    r = api.delete(f'/api/assessments/{rid}', headers=_auth(token))
    assert r.status_code == 404
    assert r.json()['detail']['code'] == 'NOT_FOUND'
    # bob 的记录还在
    assert db.query_one('SELECT COUNT(*) AS n FROM assessments WHERE id = ?',
                        (rid,))['n'] == 1


def test_delete_missing_record_is_404(api):
    token = _login(api, 'alice', 'alice123456')
    assert api.delete('/api/assessments/999999', headers=_auth(token)).status_code == 404


def test_delete_record_without_image(api):
    rid = _add_record(_uid('alice'), image_path=None)
    token = _login(api, 'alice', 'alice123456')
    r = api.delete(f'/api/assessments/{rid}', headers=_auth(token))
    assert r.status_code == 200
    assert r.json()['image_removed'] is False


def test_delete_refuses_path_outside_uploads(api, tmp_path):
    """构造一个越界 image_path：记录可以删，但**不许**顺着路径删到 uploads 之外。"""
    victim = tmp_path / 'important.txt'
    victim.write_text('do not delete me', encoding='utf-8')
    rid = _add_record(_uid('alice'), image_path='../important.txt')

    token = _login(api, 'alice', 'alice123456')
    r = api.delete(f'/api/assessments/{rid}', headers=_auth(token))
    assert r.status_code == 200
    assert r.json()['image_removed'] is False
    assert victim.exists(), '越界路径被删掉了，这是安全问题'


# ══════════════════════════════════════════════════════════
# 5. 桌面端与 HTTP 走同一份实现（回归守卫）
# ══════════════════════════════════════════════════════════
def test_desktop_controller_uses_same_service(api, monkeypatch):
    """桌面端 UserController 必须调 services.user_service，不能自己再写一份。"""
    from Controllers.user_controller import UserController

    token = _login(api, 'alice', 'alice123456')     # 确认 HTTP 侧可用
    assert token

    uid = _uid('alice')
    ok, msg = UserController.update_username(uid, 'alice_desktop')
    assert ok, msg
    # 同一条库记录被改（说明两边动的是同一份数据、同一套校验）
    assert db.query_one('SELECT username FROM users WHERE id = ?', (uid,))['username'] == 'alice_desktop'

    # 桌面端的失败提示来自服务层的同一条规则（重名）
    ok, msg = UserController.update_username(uid, 'bob')
    assert ok is False and '占用' in msg
