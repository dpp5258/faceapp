"""管理接口（/api/admin）—— 本机边界、用户管理、接口查看、用户日志。

测的是「管理端能不能安全地管」：

  · 边界：非本机回环一律 403 ADMIN_LOCAL_ONLY；普通用户令牌 403 ADMIN_ONLY；
          管理员令牌不能用来访问 `/api/user/*`（反过来也成立，两条边界不串）
  · 用户管理：列表不泄露密码、状态白名单、不能改自己、不能撤掉最后一个管理员、
          封禁立刻生效（已签发令牌也拦）、重置密码让旧会话全部作废
  · 接口查看：从 FastAPI 路由表读，新增接口自动出现；每条都标了鉴权要求
  · 用户日志：登录 / 操作 / 灯塔三分类过滤，未知类型归 action，摘要计数自洽
"""

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from models import db, paths
from scripts.create_tables import create_all
from services import admin_service, auth_service, lighthouse_service

LOCAL = ('127.0.0.1', 50000)      # 本机回环（管理接口唯一入口）
REMOTE = ('192.168.1.50', 50000)  # 模拟局域网里的另一台设备


@pytest.fixture
def env(tmp_path, monkeypatch):
    """临时库 + 一个管理员(root) + 一个普通用户(alice) + 本机/远端两个客户端。"""
    path = str(tmp_path / 'admin.db')
    monkeypatch.setattr(db, 'DB_PATH', path)
    monkeypatch.setattr(paths, 'BASE_DIR', str(tmp_path))
    monkeypatch.setattr(paths, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    create_all(path)

    root_id = db.execute(
        'INSERT INTO users (username, password, role, status) VALUES (?, ?, ?, ?)',
        ('root', auth_service.hash_password('root-pass'), 'admin', 'approved'))
    auth_service.register('alice', 'alice-pass')

    local = TestClient(app, client=LOCAL)
    remote = TestClient(app, client=REMOTE)
    login = local.post('/api/admin/login', json={'username': 'root', 'password': 'root-pass'})
    assert login.status_code == 200, login.text
    admin_headers = {'Authorization': 'Bearer ' + login.json()['token']}
    return {'db': path, 'local': local, 'remote': remote,
            'admin': admin_headers, 'root_id': root_id}


# ══════════════════════════════ 本机边界 ══════════════════════════════

def test_admin_login_refuses_remote_and_non_admin(env):
    local, remote = env['local'], env['remote']
    creds = {'username': 'root', 'password': 'root-pass'}

    # 局域网里的设备：连管理员口令都不给它试（先判来源，再查库）
    r = remote.post('/api/admin/login', json=creds)
    assert r.status_code == 403
    assert r.json()['detail']['code'] == 'ADMIN_LOCAL_ONLY'

    # 口令错 → 401
    wrong = local.post('/api/admin/login', json={'username': 'root', 'password': 'nope'})
    assert wrong.status_code == 401

    # 普通账号走管理登录 → 403 ADMIN_ONLY（并留痕 admin_login_failed）
    not_admin = local.post('/api/admin/login',
                           json={'username': 'alice', 'password': 'alice-pass'})
    assert not_admin.status_code == 403
    assert not_admin.json()['detail']['code'] == 'ADMIN_ONLY'
    assert db.query_one("SELECT COUNT(*) AS n FROM security_logs "
                        "WHERE log_type = 'admin_login_failed'")['n'] >= 1


def test_admin_endpoints_need_admin_token_and_local_host(env):
    local, remote, admin = env['local'], env['remote'], env['admin']

    # 没令牌 → 401
    assert local.get('/api/admin/users').status_code == 401

    # 普通用户令牌 → 403 ADMIN_ONLY
    user_token = local.post('/api/user/login',
                            json={'username': 'alice', 'password': 'alice-pass'}).json()['token']
    user_headers = {'Authorization': 'Bearer ' + user_token}
    assert local.get('/api/admin/users', headers=user_headers).status_code == 403

    # 管理员令牌 + 远端来源 → 403（令牌有效也进不来）
    assert remote.get('/api/admin/users', headers=admin).status_code == 403
    assert remote.get('/api/admin/system', headers=admin).status_code == 403

    # 本机 + 管理员令牌 → 200
    assert local.get('/api/admin/users', headers=admin).is_success


def test_admin_token_still_cannot_use_normal_user_endpoints(env):
    """两条边界不串：管理员令牌在 `/api/user/*` 上仍然是 403 ADMIN_LOCAL_ONLY。"""
    local, admin = env['local'], env['admin']
    r = local.get('/api/user/profile', headers=admin)
    assert r.status_code == 403
    assert r.json()['detail']['code'] == 'ADMIN_LOCAL_ONLY'


# ══════════════════════════════ 用户管理 ══════════════════════════════

def test_user_listing_never_returns_passwords(env):
    local, admin = env['local'], env['admin']

    body = local.get('/api/admin/users', headers=admin).json()
    assert body['total'] == 2
    assert body['summary']['admins'] == 1 and body['summary']['total'] == 2
    alice = next(u for u in body['items'] if u['username'] == 'alice')
    assert alice['role'] == 'user' and alice['status'] == 'approved'
    assert alice['password_state'] == 'hashed'
    assert 'password' not in alice and 'pbkdf2' not in str(body).lower()

    # 搜索与筛选
    assert [u['username'] for u in
            local.get('/api/admin/users?q=ali', headers=admin).json()['items']] == ['alice']
    assert [u['username'] for u in
            local.get('/api/admin/users?role=admin', headers=admin).json()['items']] == ['root']
    assert local.get('/api/admin/users?status=banned', headers=admin).json()['total'] == 0

    # 详情：带计数与最近日志，同样没有密码
    detail = local.get(f"/api/admin/users/{alice['id']}", headers=admin).json()
    assert detail['records'] == 0 and detail['password_state'] == 'hashed'
    assert 'recent_logs' in detail and 'password' not in detail


def test_create_user_returns_generated_password_once(env):
    local, admin = env['local'], env['admin']

    made = local.post('/api/admin/users', headers=admin,
                      json={'username': 'bob', 'phone': '13800000000'})
    assert made.status_code == 200, made.text
    created = made.json()
    password = created['generated_password']
    assert password and len(password) == admin_service.PW_LENGTH
    assert created['user']['username'] == 'bob'

    # 生成的口令真的能用（登录成功即证明）
    assert local.post('/api/user/login',
                      json={'username': 'bob', 'password': password}).is_success

    # 重名 → 400 USERNAME_TAKEN；角色/状态非法 → 400
    assert local.post('/api/admin/users', headers=admin,
                      json={'username': 'bob'}).json()['detail']['code'] == 'USERNAME_TAKEN'
    assert local.post('/api/admin/users', headers=admin,
                      json={'username': 'carl', 'role': 'root'}).status_code == 400
    assert local.post('/api/admin/users', headers=admin,
                      json={'username': 'carl', 'status': 'deleted'}).status_code == 400


def test_banning_takes_effect_immediately_for_existing_tokens(env):
    local, admin = env['local'], env['admin']
    alice = next(u for u in local.get('/api/admin/users', headers=admin).json()['items']
                 if u['username'] == 'alice')
    alice_token = local.post('/api/user/login',
                             json={'username': 'alice', 'password': 'alice-pass'}).json()['token']
    alice_headers = {'Authorization': 'Bearer ' + alice_token}
    assert local.get('/api/user/profile', headers=alice_headers).is_success

    banned = local.patch(f"/api/admin/users/{alice['id']}", headers=admin,
                         json={'status': 'banned'})
    assert banned.status_code == 200 and banned.json()['user']['status'] == 'banned'

    # 已经签发出去的令牌立刻被拦（不是等它过期）
    blocked = local.get('/api/user/profile', headers=alice_headers)
    assert blocked.status_code == 403
    assert blocked.json()['detail']['code'] == 'ACCOUNT_DISABLED'
    # 也登不进去了
    assert local.post('/api/user/login',
                      json={'username': 'alice', 'password': 'alice-pass'}).status_code == 403

    # 恢复后又能用
    assert local.patch(f"/api/admin/users/{alice['id']}", headers=admin,
                       json={'status': 'approved'}).is_success
    assert local.post('/api/user/login',
                      json={'username': 'alice', 'password': 'alice-pass'}).is_success


def test_admin_cannot_lock_themselves_out(env):
    local, admin, root_id = env['local'], env['admin'], env['root_id']

    for body in ({'status': 'banned'}, {'status': 'pending'}, {'role': 'user'}):
        r = local.patch(f'/api/admin/users/{root_id}', headers=admin, json=body)
        assert r.status_code == 403
        assert r.json()['detail']['code'] == 'SELF_LOCKOUT'
    # 没被改动
    row = db.query_one('SELECT role, status FROM users WHERE id = ?', (root_id,))
    assert row['role'] == 'admin' and row['status'] == 'approved'


def test_last_active_admin_cannot_be_demoted_or_banned(env):
    """只剩一个可用管理员时：降权和封禁都要被挡住（哪怕操作者不是他本人）。"""
    local, admin, root_id = env['local'], env['admin'], env['root_id']
    other = local.post('/api/admin/users', headers=admin,
                       json={'username': 'root2', 'password': 'root2-pass', 'role': 'admin'})
    assert other.is_success
    admin2_id = other.json()['user']['id']

    # 有两个管理员时降权是允许的（用 root2 自己的令牌去降 root）
    admin2_token = local.post('/api/admin/login',
                              json={'username': 'root2', 'password': 'root2-pass'}).json()['token']
    admin2_headers = {'Authorization': 'Bearer ' + admin2_token}
    assert local.patch(f'/api/admin/users/{root_id}', headers=admin2_headers,
                       json={'role': 'user'}).is_success

    # 降权立刻生效：root 手上那个管理员令牌当场不管用了
    assert local.get('/api/admin/users', headers=admin).status_code == 403

    # 只剩 root2 一个管理员：再撤角色 / 再封禁都不行。
    # 操作者用已降权的 root（存在但不是他本人），避开 SELF_LOCKOUT，专测 LAST_ADMIN。
    with pytest.raises(admin_service.AdminError) as role_err:
        admin_service.set_user_role(root_id, admin2_id, 'user')
    assert role_err.value.code == 'LAST_ADMIN'
    with pytest.raises(admin_service.AdminError) as status_err:
        admin_service.set_user_status(root_id, admin2_id, 'banned')
    assert status_err.value.code == 'LAST_ADMIN'
    row = db.query_one('SELECT role, status FROM users WHERE id = ?', (admin2_id,))
    assert row['role'] == 'admin' and row['status'] == 'approved'


def test_reset_password_kills_existing_sessions(env):
    local, admin = env['local'], env['admin']
    alice = next(u for u in local.get('/api/admin/users', headers=admin).json()['items']
                 if u['username'] == 'alice')
    old_token = local.post('/api/user/login',
                           json={'username': 'alice', 'password': 'alice-pass'}).json()['token']
    old_headers = {'Authorization': 'Bearer ' + old_token}
    assert local.get('/api/user/profile', headers=old_headers).is_success

    reset = local.post(f"/api/admin/users/{alice['id']}/password", headers=admin)
    assert reset.status_code == 200, reset.text
    new_password = reset.json()['generated_password']
    assert new_password and new_password != 'alice-pass'

    # 旧令牌作废、旧口令失效、新口令可用
    assert local.get('/api/user/profile', headers=old_headers).status_code == 401
    assert local.post('/api/user/login',
                      json={'username': 'alice', 'password': 'alice-pass'}).status_code == 401
    assert local.post('/api/user/login',
                      json={'username': 'alice', 'password': new_password}).is_success

    # 指定口令时照用（长度不合规 400）
    assert local.post(f"/api/admin/users/{alice['id']}/password", headers=admin,
                      json={'password': 'short'}).status_code == 400
    assert local.post(f"/api/admin/users/{alice['id']}/password", headers=admin,
                      json={'password': 'brand-new-pass'}).json()['generated_password'] is None


def test_admin_can_edit_profile_of_another_user(env):
    local, admin = env['local'], env['admin']
    alice = next(u for u in local.get('/api/admin/users', headers=admin).json()['items']
                 if u['username'] == 'alice')

    r = local.patch(f"/api/admin/users/{alice['id']}", headers=admin,
                    json={'username': 'alice2', 'phone': '13911112222'})
    assert r.status_code == 200, r.text
    assert r.json()['user']['username'] == 'alice2'
    assert r.json()['user']['phone'] == '13911112222'

    # 复用 user_service 的校验：手机号必须 11 位
    bad = local.patch(f"/api/admin/users/{alice['id']}", headers=admin, json={'phone': '123'})
    assert bad.status_code == 400 and bad.json()['detail']['code'] == 'BAD_PHONE'

    # 空请求 / 不存在的账号
    assert local.patch(f"/api/admin/users/{alice['id']}", headers=admin,
                       json={}).json()['detail']['code'] == 'NOTHING_TO_UPDATE'
    assert local.patch('/api/admin/users/424242', headers=admin,
                       json={'status': 'approved'}).status_code == 404


# ══════════════════════════════ 接口查看 ══════════════════════════════

def test_endpoint_inventory_reads_the_route_table(env):
    local, admin = env['local'], env['admin']
    body = local.get('/api/admin/endpoints', headers=admin).json()
    items = body['items']
    assert body['total'] == len(items) > 20
    assert sum(body['by_auth'].values()) == body['total']

    index = {(i['path'], tuple(i['methods'])): i for i in items}
    # 管理接口自己标 admin、业务接口标 user、探测接口标 public
    assert index[('/api/admin/users', ('GET',))]['auth'] == 'admin'
    assert index[('/api/admin/users', ('POST',))]['auth'] == 'admin'
    assert index[('/api/admin/logs', ('GET',))]['auth'] == 'admin'
    # 管理员登录/退出还没有令牌，只有「仅本机回环」这一道 → 标 local 而不是 public
    assert index[('/api/admin/login', ('POST',))]['auth'] == 'local'
    assert index[('/api/admin/logout', ('POST',))]['auth'] == 'local'
    assert index[('/api/assessments', ('GET',))]['auth'] == 'user'
    assert index[('/api/ping', ('GET',))]['auth'] == 'public'
    # 摘要来自路由定义，不是手写清单
    assert index[('/api/admin/logs', ('GET',))]['summary']
    assert index[('/api/admin/logs', ('GET',))]['tags'] == ['admin']


# ══════════════════════════════ 系统状态 ══════════════════════════════

def test_system_status_reports_db_and_algorithm(env):
    local, admin = env['local'], env['admin']
    body = local.get('/api/admin/system', headers=admin).json()
    assert body['db_exists'] is True
    assert body['integrity'] == 'ok'
    assert body['journal_mode']
    assert 'users' in body['tables'] and 'assessments' in body['tables']
    assert body['counts']['users'] == 2
    assert body['algorithm_version']
    assert 'calibration' in body and 'ai' in body
    assert body['errors'] == []


# ══════════════════════════════ 用户日志 ══════════════════════════════

def test_logs_are_split_into_login_action_and_lighthouse(env):
    local, admin = env['local'], env['admin']
    # 登录日志：一次失败 + 一次成功
    local.post('/api/user/login', json={'username': 'alice', 'password': 'wrong-pass'})
    alice_token = local.post('/api/user/login',
                             json={'username': 'alice', 'password': 'alice-pass'}).json()['token']
    alice_headers = {'Authorization': 'Bearer ' + alice_token}
    # 灯塔日志：改设置 + 口令解锁失败
    assert local.put('/api/lighthouse/settings', headers=alice_headers,
                     json={'sensitivity': 'strict', 'multiple': True, 'away': True,
                           'blur': True, 'lock': True}).is_success
    wrong = local.post('/api/lighthouse/unlock', headers=alice_headers,
                       json={'password': 'not-my-pass'})
    assert wrong.status_code == 403
    # 操作日志：管理员改资料（走 user_service 的审计）
    alice = next(u for u in local.get('/api/admin/users', headers=admin).json()['items']
                 if u['username'] == 'alice')
    local.patch(f"/api/admin/users/{alice['id']}", headers=admin, json={'phone': '13900000000'})

    def types(category):
        r = local.get(f'/api/admin/logs?category={category}&size=200', headers=admin).json()
        assert all(i['category'] == category for i in r['items'])
        return {i['log_type'] for i in r['items']}

    login_types = types('login')
    assert {'login', 'login_failed'} <= login_types
    assert not (login_types & {'lighthouse_settings', 'update_phone'})

    lighthouse_types = types('lighthouse')
    assert {'lighthouse_settings', 'lighthouse_unlock_failed'} <= lighthouse_types
    assert not (lighthouse_types & {'login', 'update_phone'})

    action_types = types('action')
    assert 'update_phone' in action_types
    assert not (action_types & (login_types | lighthouse_types))

    # 摘要与分类计数自洽
    summary = local.get('/api/admin/logs/summary', headers=admin).json()
    counts = {c['key']: c['n'] for c in summary['categories']}
    assert counts['login'] + counts['action'] + counts['lighthouse'] == summary['total']
    assert summary['total'] == len(db.query('SELECT id FROM security_logs'))


def test_logs_never_store_passwords_and_filter_correctly(env):
    local, admin = env['local'], env['admin']
    alice = next(u for u in local.get('/api/admin/users', headers=admin).json()['items']
                 if u['username'] == 'alice')
    alice_token = local.post('/api/user/login',
                             json={'username': 'alice', 'password': 'alice-pass'}).json()['token']
    alice_headers = {'Authorization': 'Bearer ' + alice_token}
    saved = local.put('/api/lighthouse/settings', headers=alice_headers,
                      json={'sensitivity': 'relaxed', 'multiple': True, 'away': False,
                            'blur': False, 'lock': False})
    assert saved.status_code == 200, saved.text
    local.post('/api/lighthouse/unlock', headers=alice_headers, json={'password': 'alice-pass'})

    # 灯塔日志只记开了哪些开关，不记口令（用户口令与解锁口令都不该出现在日志里）
    rows = db.query("SELECT details FROM security_logs WHERE log_type LIKE 'lighthouse%'")
    assert rows, '灯塔动作必须留痕'
    joined = ' '.join((r['details'] or '') for r in rows)
    assert 'alice-pass' not in joined
    assert '灵敏度=relaxed' in joined

    # 按 log_type / user_id / 关键字过滤
    by_type = local.get('/api/admin/logs?log_type=lighthouse_unlock', headers=admin).json()
    assert by_type['items'] and all(i['log_type'] == 'lighthouse_unlock' for i in by_type['items'])
    mine = local.get(f"/api/admin/logs?user_id={alice['id']}&size=200", headers=admin).json()
    assert mine['items'] and all(i['user_id'] == alice['id'] for i in mine['items'])
    assert local.get('/api/admin/logs?q=relaxed', headers=admin).json()['total'] >= 1

    # 不存在的分类 → 400；日期区间能收紧结果
    assert local.get('/api/admin/logs?category=unknown', headers=admin).status_code == 400
    future = local.get('/api/admin/logs?since=2999-01-01', headers=admin).json()
    assert future['total'] == 0


def test_two_categories_cover_every_log_type():
    """分类是「登录 / 灯塔 / 其余」，任何 log_type 都必须落在恰好一个分类里。"""
    for kind in ('login', 'login_failed', 'logout', 'register', 'admin_login',
                 'admin_login_failed', 'lighthouse_settings', 'lighthouse_unlock',
                 'guard_away', 'guard_unlock', 'change_password', 'update_username',
                 'export', 'plan_add', 'play_apple', 'something_brand_new', None):
        cat = admin_service.classify_log(kind)
        assert cat in admin_service.LOG_CATEGORIES
    assert admin_service.classify_log('something_brand_new') == 'action'
    assert admin_service.classify_log('login') == 'login'
    assert admin_service.classify_log('guard_away') == 'lighthouse'
