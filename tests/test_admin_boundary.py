"""管理员权限边界验收测试 — tests/test_admin_boundary.py

需求：**电脑端保留管理员，手机端登录不了。**

实现不是"识别设备"（User-Agent 可伪造），而是利用传输边界：
  · 桌面端登录 = `services.auth_service.login()` 直连本地 SQLite，不经 HTTP
  · 手机端登录 = `POST /api/user/login`，后端在这里拒绝为 admin 签发令牌

覆盖：
  1. HTTP 登录管理员 → 403 ADMIN_LOCAL_ONLY，且响应里不含令牌
  2. 普通用户 HTTP 登录不受影响
  3. 改动前已签发的管理员令牌立刻失效（current_user 二次拦截）
  4. 本地（桌面端路径）登录管理员仍然成功
  5. 注册接口造不出管理员
  6. 管理端数据层的三道保护：不能改自己 / 不能废掉最后一个管理员 / 状态白名单
  7. 「禁用」是真生效的 —— 手机端与桌面端都登不进来
  8. 管理端查询能正常返回（用户 / 全站记录 / 安全日志 / 系统状态）
"""

import os
import sys

import pytest

from conftest import BASE_DIR

pytest.importorskip('httpx')
from fastapi.testclient import TestClient   # noqa: E402

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

from scripts import create_tables           # noqa: E402
from models import db                       # noqa: E402
from services import auth_service           # noqa: E402

ADMIN_PWD = 'rootPwd123456'
USER_PWD = 'alice123456'


@pytest.fixture()
def env(tmp_path, monkeypatch):
    """临时库 + TestClient + 一个管理员 root 和一个普通用户 alice。"""
    db_path = str(tmp_path / 'admin.db')
    create_tables.create_all(db_path)
    monkeypatch.setattr(db, 'DB_PATH', db_path)

    from services import assessment_service as svc
    monkeypatch.setattr(svc, 'DB_PATH', db_path)
    monkeypatch.setattr(svc, 'UPLOAD_DIR', str(tmp_path / 'uploads'))

    auth_service.reset_tokens()

    auth_service.register('alice', USER_PWD)
    auth_service.register('root', ADMIN_PWD)
    # register() 写死 role='user'，管理员只能从数据层提升
    db.execute("UPDATE users SET role = 'admin' WHERE username = 'root'")

    from backend.main import app
    client = TestClient(app)
    return {'client': client, 'db_path': db_path}


def _login(client, username, password):
    return client.post('/api/user/login',
                       json={'username': username, 'password': password})


# ══════════════════════════════════════════════════════════
# 1~3  手机端（HTTP）：管理员进不来
# ══════════════════════════════════════════════════════════
def test_admin_login_over_http_is_rejected(env):
    r = _login(env['client'], 'root', ADMIN_PWD)

    assert r.status_code == 403, r.text
    detail = r.json()['detail']
    assert detail['code'] == 'ADMIN_LOCAL_ONLY'
    assert '电脑端' in detail['message']
    # 关键：绝不能顺手把令牌发出去
    assert 'token' not in r.json()


def test_admin_login_rejected_even_with_wrong_password(env):
    """密码错时先走常规校验（401），不会因为角色检查而泄露"这个号存在"。"""
    r = _login(env['client'], 'root', 'wrong-password')
    assert r.status_code == 401, r.text
    assert r.json()['detail']['code'] == 'BAD_PASSWORD'


def test_normal_user_login_still_works(env):
    r = _login(env['client'], 'alice', USER_PWD)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['token']
    assert body['user']['role'] == 'user'


def test_previously_issued_admin_token_is_dead(env):
    """模拟"改动之前签发出去的令牌"：直接签发，再拿它访问受保护接口。"""
    root = db.query_one("SELECT id FROM users WHERE username = 'root'")
    token = auth_service.issue_token(root['id'])

    r = env['client'].get('/api/user/profile',
                          headers={'Authorization': f'Bearer {token}'})
    assert r.status_code == 403, r.text
    assert r.json()['detail']['code'] == 'ADMIN_LOCAL_ONLY'


# ══════════════════════════════════════════════════════════
# 4~5  电脑端（本地直连）与其他入口
# ══════════════════════════════════════════════════════════
def test_admin_can_still_login_locally(env):
    """桌面端走的是这条路径，不受网络层限制影响。"""
    user = auth_service.login('root', ADMIN_PWD)
    assert user['username'] == 'root'
    assert user['role'] == 'admin'


def test_register_cannot_create_admin(env):
    r = env['client'].post('/api/user/register',
                           json={'username': 'newbie', 'password': 'newbie123456'})
    assert r.status_code == 200, r.text
    assert r.json()['user']['role'] == 'user'
    row = db.query_one("SELECT role FROM users WHERE username = 'newbie'")
    assert row['role'] == 'user'


# ══════════════════════════════════════════════════════════
# 6  管理端数据层的保护
# ══════════════════════════════════════════════════════════
def test_cannot_change_own_status(env):
    from Controllers import admin_controller

    root = db.query_one("SELECT id FROM users WHERE username = 'root'")
    ok, message = admin_controller.set_user_status(root['id'], root['id'], 'banned')
    assert not ok
    assert '自己' in message
    # 自己仍然是正常状态
    assert db.query_one('SELECT status FROM users WHERE id = ?',
                        (root['id'],))['status'] == 'approved'


def test_status_value_is_whitelisted(env):
    from Controllers import admin_controller

    alice = db.query_one("SELECT id FROM users WHERE username = 'alice'")
    ok, message = admin_controller.set_user_status(1, alice['id'], 'whatever')
    assert not ok
    assert '不支持' in message


def test_cannot_ban_last_admin(env):
    from Controllers import admin_controller

    root = db.query_one("SELECT id FROM users WHERE username = 'root'")

    # 另一个账号（id=1，alice）作为操作者，对唯一的管理员下手
    ok, message = admin_controller.set_user_status(1, root['id'], 'banned')
    assert not ok
    assert '最后一个管理员' in message
    assert db.query_one('SELECT status FROM users WHERE id = ?',
                        (root['id'],))['status'] == 'approved'


# ══════════════════════════════════════════════════════════
# 7  「禁用」端到端生效
# ══════════════════════════════════════════════════════════
def test_banned_user_cannot_login_anywhere(env):
    from Controllers import admin_controller

    root = db.query_one("SELECT id FROM users WHERE username = 'root'")
    alice = db.query_one("SELECT id FROM users WHERE username = 'alice'")

    ok, message = admin_controller.set_user_status(root['id'], alice['id'], 'banned')
    assert ok, message

    # 手机端
    r = _login(env['client'], 'alice', USER_PWD)
    assert r.status_code == 403
    assert r.json()['detail']['code'] == 'ACCOUNT_DISABLED'

    # 电脑端
    with pytest.raises(auth_service.AuthError) as exc:
        auth_service.login('alice', USER_PWD)
    assert exc.value.code == 'ACCOUNT_DISABLED'

    # 恢复后又能登录
    ok, _ = admin_controller.set_user_status(root['id'], alice['id'], 'approved')
    assert ok
    assert _login(env['client'], 'alice', USER_PWD).status_code == 200


def test_status_change_is_audited(env):
    from Controllers import admin_controller

    root = db.query_one("SELECT id FROM users WHERE username = 'root'")
    alice = db.query_one("SELECT id FROM users WHERE username = 'alice'")
    admin_controller.set_user_status(root['id'], alice['id'], 'pending')

    logs = admin_controller.list_security_logs()
    hit = [l for l in logs if l['log_type'] == 'admin_set_status']
    assert hit, '管理端操作必须留下审计日志'
    assert 'alice' in hit[0]['details']


# ══════════════════════════════════════════════════════════
# 8  管理端查询
# ══════════════════════════════════════════════════════════
def test_admin_queries_return_data(env):
    from Controllers import admin_controller

    users = admin_controller.list_users()
    names = {u['username'] for u in users}
    assert {'alice', 'root'} <= names
    assert all('records' in u for u in users)

    summary = admin_controller.user_summary()
    assert summary['total'] == len(users)
    assert summary['admins'] == 1

    # 空库也要能正常返回，不能抛异常
    assert admin_controller.list_assessments(limit=10) == []
    assert admin_controller.assessment_summary()['total'] == 0
    assert admin_controller.list_security_logs(limit=10) is not None

    status = admin_controller.system_status()
    assert status['db_exists'] is True
    assert status['integrity'] == 'ok'
    assert status['algorithm_version']
    assert isinstance(status['errors'], list)
