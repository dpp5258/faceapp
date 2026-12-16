"""P5-1 趋势口径 — tests/test_trend.py

覆盖 `/api/trend` 的 5 种状态，以及这次统一口径的两处关键决定：

1. **`quality_flag` 必须 `= 'ok'`**（不再接受 `partial`）
   `partial` 的综合分是按有效区域权重重归一化算的 —— 缺的正好是低分区域时
   总分会被抬高（实测：缺最低分的左脸颊 58.5 → 70.7）。带着这个偏差进趋势，
   等于把"拍糊了"画成"皮肤变好了"。原来服务端 `IN ('ok','partial')`、
   手机端 `== 'ok'`，两端判定不同，现在统一到严格的一侧。

2. **最少 3 个点**（`TREND_MIN_POINTS`）
   2 个点必成直线，"趋势"是画出来的不是测出来的。原来手机端阈值是 2。

3. **`window_too_narrow` 必须与 `insufficient_data` 分开**
   手机端原来把这两种情况混在一句文案里，导致"同口径有 4 条"却提示
   "至少需要 2 条才能画线"（4 ≥ 2，前后矛盾）。
"""

import json
import os
import sys
from datetime import datetime, timedelta

import pytest

from conftest import BASE_DIR

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))
sys.path.insert(0, BASE_DIR)

pytest.importorskip('httpx')
from fastapi.testclient import TestClient        # noqa: E402

from scripts import create_tables                # noqa: E402
from models import db                            # noqa: E402
from services import auth_service, history_service  # noqa: E402


REGION_METRICS = {
    name: {'valid': True, 'acne_raw': 1.0, 'pore_raw': 1.0, 'red_raw': 10.0,
           'even_raw': 20.0, 'acne_score': 80.0, 'pore_score': 70.0,
           'red_score': 60.0, 'even_score': 55.0, 'total_score': 68.0,
           'failed_metrics': []}
    for name in ('forehead', 'right_cheek', 'left_cheek', 'chin')
}


def _insert(dbp, user_id, *, days_ago=0, quality='ok', data_status='ok',
            version='cv-1.3.0', edge=1200, frames=1, source='mobile',
            score=60.0, is_demo=0):
    when = (datetime.now() - timedelta(days=days_ago)).strftime('%Y-%m-%d %H:%M:%S')
    return db.execute(
        '''INSERT INTO assessments
           (user_id, skin_score, acne_score, pore_score, redness_score, uniform_score,
            region_metrics, quality_flag, data_status, is_demo, algorithm_version,
            analysis_edge, frame_count, capture_source, create_time)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (user_id, score, 80.0, 70.0, 60.0, 55.0,
         json.dumps(REGION_METRICS, ensure_ascii=False),
         quality, data_status, is_demo, version, edge, frames, source, when),
        path=dbp)


@pytest.fixture()
def api(tmp_path, monkeypatch):
    dbp = str(tmp_path / 'trend.db')
    create_tables.create_all(dbp)
    monkeypatch.setattr(db, 'DB_PATH', dbp)
    auth_service.reset_tokens()

    from backend.main import app
    client = TestClient(app)

    auth_service.register('alice', 'alice123456')
    auth_service.register('bob', 'bob123456')

    def login(u, p):
        r = client.post('/api/user/login', json={'username': u, 'password': p})
        assert r.status_code == 200, r.text
        return {'Authorization': 'Bearer ' + r.json()['token']}

    client.alice = login('alice', 'alice123456')
    client.bob = login('bob', 'bob123456')
    client.dbp = dbp
    client.alice_id = db.query_one("SELECT id FROM users WHERE username='alice'",
                                   path=dbp)['id']
    client.bob_id = db.query_one("SELECT id FROM users WHERE username='bob'",
                                 path=dbp)['id']
    return client


def _trend(client, headers=None, **params):
    r = client.get('/api/trend', headers=headers or client.alice, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_comparison_and_time_filter_use_the_authenticated_account(api):
    first = _insert(api.dbp, api.alice_id)
    second = _insert(api.dbp, api.alice_id, days_ago=2)
    older = _insert(api.dbp, api.alice_id, days_ago=35, frames=3)
    other = _insert(api.dbp, api.bob_id)

    def compare(second_id):
        return api.get('/api/assessments/compare', headers=api.alice,
                       params={'first': first, 'second': second_id})

    assert compare(second).json()['comparable'] is True
    assert compare(older).json()['comparable'] is False
    assert compare(other).status_code == 404
    response = api.get('/api/assessments', headers=api.alice, params={'days': 30})
    assert {record['id'] for record in response.json()['items']} == {first, second}
    day = datetime.now().date().isoformat()
    dated = api.get('/api/assessments', headers=api.alice, params={'date': day})
    assert [record['id'] for record in dated.json()['items']] == [first]


def test_care_is_persistent_private_and_exportable(api):
    profile = {'skin_type': '混合性', 'concerns': ['泛红']}
    entry = {'feelings': ['干燥'], 'note': '今天使用了保湿霜。'}
    assert api.put('/api/user/care/profile', headers=api.alice, json=profile).json() == profile
    saved = api.post('/api/user/care/diary', headers=api.alice, json=entry)
    assert saved.status_code == 201
    alice = api.get('/api/user/care', headers=api.alice).json()
    assert alice['profile'] == profile
    assert alice['entries'] == [saved.json()]
    bob = api.get('/api/user/care', headers=api.bob).json()
    assert bob['profile'] == {'skin_type': '', 'concerns': []}
    assert not bob['entries']
    exported = api.get('/api/export', headers=api.alice).json()
    assert exported['skin_profile'] == profile
    assert exported['care_entries'] == [saved.json()]


# ══════════════════════════════════════════════════════════
# 1. 五种状态
# ══════════════════════════════════════════════════════════
def test_empty(api):
    d = _trend(api)
    assert d['status'] == 'empty'
    assert d['points'] == []
    assert '先做一次检测' in d['reason']


def test_no_eligible(api):
    for i in range(2):
        _insert(api.dbp, api.alice_id, days_ago=i, quality='low_quality')
    d = _trend(api)
    assert d['status'] == 'no_eligible'
    assert d['counts']['total'] == 2
    assert d['counts']['eligible'] == 0
    assert '都不满足趋势条件' in d['reason']


def test_insufficient_data(api):
    """同口径只有 2 条 → 不够 3 条。"""
    for i in range(2):
        _insert(api.dbp, api.alice_id, days_ago=i)
    d = _trend(api)
    assert d['status'] == 'insufficient_data'
    assert d['counts']['same_protocol_all_time'] == 2
    assert d['min_points'] == 3
    assert '至少需要 3 条' in d['reason']


def test_window_too_narrow_is_distinct_from_insufficient(api):
    """够 3 条但都在 7 天窗外 → 必须说"调大时间范围"，不能说"记录不够"。

    这正是手机端原来的 bug：把这种情况答成
    "当前口径下只有 N 条记录，至少需要 2 条才能画线"（N≥2 自相矛盾）。
    """
    for d_ago in (0, 10, 20, 30):
        _insert(api.dbp, api.alice_id, days_ago=d_ago)

    full = _trend(api, days=3650)
    assert full['status'] == 'ok'
    assert full['counts']['same_protocol_all_time'] == 4

    narrow = _trend(api, days=7)
    assert narrow['status'] == 'window_too_narrow', narrow
    assert narrow['counts']['same_protocol_all_time'] == 4
    assert narrow['counts']['same_protocol_in_window'] == 1
    assert '时间范围' in narrow['reason'] or '把时间范围调大' in narrow['reason']
    # 关键：不能说"记录不够"，因为总共有 4 条
    assert '至少需要 3 条' not in narrow['reason']


def test_ok(api):
    # 越早的记录分数越低，这样"时间升序"与"分数升序"一致，断言更直白
    for days_ago in (3, 2, 1, 0):
        _insert(api.dbp, api.alice_id, days_ago=days_ago,
                score=60.0 + (3 - days_ago))
    d = _trend(api)
    assert d['status'] == 'ok'
    assert len(d['points']) == 4

    times = [p['create_time'] for p in d['points']]
    assert times == sorted(times), '趋势点必须按时间升序'
    scores = [p['skin_score'] for p in d['points']]
    assert scores == sorted(scores)
    assert d['protocol_label'].startswith('算法 cv-1.3.0')


# ══════════════════════════════════════════════════════════
# 2. 口径取自**最新**合格记录，且不同口径不混画
# ══════════════════════════════════════════════════════════
def test_protocol_follows_latest_eligible(api):
    # 3 条旧算法版本 + 3 条新算法版本（新的更近）
    for i in range(3):
        _insert(api.dbp, api.alice_id, days_ago=100 + i, version='cv-1.2.0')
    for i in range(3):
        _insert(api.dbp, api.alice_id, days_ago=i, version='cv-1.3.0')

    d = _trend(api, days=3650)
    assert d['status'] == 'ok'
    assert d['protocol']['algorithm_version'] == 'cv-1.3.0'
    assert d['counts']['same_protocol_all_time'] == 3
    assert d['counts']['other_protocol'] == 3
    assert all(p['algorithm_version'] == 'cv-1.3.0' for p in d['points'])


def test_explicit_version_selects_its_own_protocol(api):
    for days_ago in (8, 9, 10):
        _insert(api.dbp, api.alice_id, days_ago=days_ago, version='cv-old')
    _insert(api.dbp, api.alice_id, days_ago=11, version='cv-old', edge=1080)
    _insert(api.dbp, api.alice_id, version='cv-new')
    _insert(api.dbp, api.bob_id, version='cv-private')

    latest = _trend(api)
    assert latest['status'] == 'insufficient_data'
    assert latest['available_versions'] == ['cv-new', 'cv-old']

    older = _trend(api, algorithm_version='cv-old')
    assert older['status'] == 'ok'
    assert older['protocol']['algorithm_version'] == 'cv-old'
    assert len(older['points']) == 3
    assert all(p['algorithm_version'] == 'cv-old' and p['analysis_edge'] == 1200
               for p in older['points'])

    unavailable = _trend(api, algorithm_version='cv-private')
    assert unavailable['status'] == 'no_eligible'
    assert unavailable['points'] == []


def test_frame_count_splits_protocol(api):
    """单帧与 3 帧中位数是两个估计量，不能画在同一条线上。"""
    for i in range(3):
        _insert(api.dbp, api.alice_id, days_ago=i, frames=1)
    for i in range(3):
        _insert(api.dbp, api.alice_id, days_ago=i, frames=3)

    d = _trend(api, days=3650)
    assert d['protocol']['frame_count'] in (1, 3)
    assert len({p['frame_count'] for p in d['points']}) == 1


def test_edge_splits_protocol(api):
    for i in range(3):
        _insert(api.dbp, api.alice_id, days_ago=i, edge=1200)
    for i in range(2):
        _insert(api.dbp, api.alice_id, days_ago=i, edge=960)
    d = _trend(api, days=3650)
    assert len({p['analysis_edge'] for p in d['points']}) == 1


# ══════════════════════════════════════════════════════════
# 3. quality_flag = 'ok' 的严格口径
# ══════════════════════════════════════════════════════════
def test_partial_is_excluded(api):
    """`partial` 的总分被重归一化抬高了，不能进趋势。"""
    assert "quality_flag = 'ok'" in history_service.BASE_ELIGIBLE

    _insert(api.dbp, api.alice_id, days_ago=300, quality='ok')
    for i in range(3):
        _insert(api.dbp, api.alice_id, days_ago=i, quality='partial')

    d = _trend(api, days=3650)
    assert d['counts']['eligible'] == 1, 'partial 记录不该算作趋势合格'
    assert d['status'] == 'insufficient_data'


def test_records_missing_any_score_are_excluded(api):
    for field in ('skin_score', 'acne_score', 'pore_score', 'redness_score', 'uniform_score'):
        record_id = _insert(api.dbp, api.alice_id)
        db.execute(f'UPDATE assessments SET {field} = NULL WHERE id = ?', (record_id,), path=api.dbp)

    report = _trend(api)
    assert report['status'] == 'no_eligible'
    assert report['counts']['eligible'] == 0


def test_ai_failed_is_included(api):
    """AI 失败只影响建议文本，CV 指标完好 → 必须能进趋势。"""
    for i in range(3):
        _insert(api.dbp, api.alice_id, days_ago=i, data_status='ai_failed')
    d = _trend(api)
    assert d['status'] == 'ok'
    assert d['counts']['eligible'] == 3


def test_legacy_bad_is_excluded(api):
    for i in range(3):
        _insert(api.dbp, api.alice_id, days_ago=i, data_status='legacy_bad')
    d = _trend(api)
    assert d['counts']['eligible'] == 0
    assert d['status'] == 'no_eligible'


def test_demo_is_excluded(api):
    for i in range(3):
        _insert(api.dbp, api.alice_id, days_ago=i, is_demo=1)
    d = _trend(api)
    assert d['counts']['eligible'] == 0


# ══════════════════════════════════════════════════════════
# 4. 鉴权与归属
# ══════════════════════════════════════════════════════════
def test_requires_token(api):
    assert api.get('/api/trend').status_code == 401


def test_only_sees_own_records(api):
    for i in range(3):
        _insert(api.dbp, api.bob_id, days_ago=i)
    assert _trend(api, api.alice)['status'] == 'empty'
    assert _trend(api, api.bob)['status'] == 'ok'


# ══════════════════════════════════════════════════════════
# 5. 与服务层判定一致（避免又出现两套口径）
# ══════════════════════════════════════════════════════════
def test_endpoint_matches_service_layer(api):
    for i in range(4):
        _insert(api.dbp, api.alice_id, days_ago=i)
    direct = history_service.trend_report(api.alice_id, days=None)
    viaapi = _trend(api)
    assert direct['status'] == viaapi['status']
    assert [p['id'] for p in direct['points']] == [p['id'] for p in viaapi['points']]
    assert direct['protocol'] == viaapi['protocol']


def test_reason_always_present_when_not_ok(api):
    """非 ok 状态必须有可直接展示的 reason（客户端不该自己拼文案）。"""
    cases = []

    # empty
    cases.append(_trend(api))

    # no_eligible
    _insert(api.dbp, api.alice_id, days_ago=0, quality='low_quality')
    cases.append(_trend(api))

    # insufficient_data
    _insert(api.dbp, api.alice_id, days_ago=1)
    cases.append(_trend(api))

    for c in cases:
        assert c['status'] != 'ok'
        assert c['reason'].strip(), f'{c["status"]} 缺少 reason'

