"""The guard stores preferences per account and verifies only the current user."""

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from models import db
from scripts import create_tables


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    path = str(tmp_path / 'guard.db')
    create_tables.create_all(path)
    monkeypatch.setattr(db, 'DB_PATH', path)
    client = TestClient(app)

    def register(name):
        data = client.post('/api/user/register', json={'username': name, 'password': name + '-pass'}).json()
        return {'Authorization': 'Bearer ' + data['token']}
    return client, register('alice'), register('bob')


def test_account_settings(accounts):
    client, alice, bob = accounts
    url = '/api/lighthouse/settings'
    assert client.get(url).status_code == 401
    db.execute('DROP TABLE lighthouse_preferences')
    defaults = client.get(url, headers=alice).json()
    assert defaults == dict(sensitivity='standard', multiple=True, away=True, blur=True, lock=True)
    change = dict(defaults, sensitivity='strict', multiple=False)
    assert client.put(url, headers=alice, json=change).status_code == 200
    assert client.get(url, headers=alice).json() == change
    assert client.get(url, headers=bob).json() == defaults
    for bad in [{'away': False, 'multiple': False}, {'lock': False, 'blur': False},
                {'sensitivity': 'bad'}, {'enabled': True}, {'frame': 'example'}]:
        assert client.put(url, headers=alice, json=bad).status_code in (400, 422)


def test_lighthouse_password(accounts):
    client, alice, bob = accounts
    url = '/api/lighthouse/unlock'
    data = {'password': 'alice-pass'}
    assert client.post(url, json=data).status_code == 401
    assert client.post(url, headers=bob, json=data).status_code == 403
    assert client.post(url, headers=bob, json={'password': 'bob-pass'}).json() == {'ok': True}
    assert client.post(url, headers=alice, json=data).json() == {'ok': True}
    client.post('/api/user/logout', headers=alice)
    assert client.post(url, headers=alice, json=data).status_code == 401


def test_legacy_preferences_read_without_changing_storage(accounts):
    client, alice, _ = accounts
    url = '/api/lighthouse/settings'
    defaults = client.get(url, headers=alice).json()
    uid = db.query_one("SELECT id FROM users WHERE username='alice'")['id']
    for raw in ('bad', '[]', '{"sensitivity":"obsolete"}', '{"multiple":false,"away":false}'):
        db.execute('INSERT OR REPLACE INTO lighthouse_preferences(user_id,preferences) VALUES (?,?)', (uid, raw))
        assert client.get(url, headers=alice).json() == defaults
        assert db.query_one('SELECT preferences FROM lighthouse_preferences WHERE user_id=?', (uid,))['preferences'] == raw
    db.execute('UPDATE lighthouse_preferences SET preferences=? WHERE user_id=?',
               ('{"sensitivity":"strict","obsolete":true}', uid))
    assert client.get(url, headers=alice).json()['sensitivity'] == 'strict'
    assert client.put(url, json={'obsolete': True}, headers=alice).status_code == 422
