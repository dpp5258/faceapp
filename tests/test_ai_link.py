"""P5-3 AI 链路 — tests/test_ai_link.py

覆盖 P5-3 的要求：
  1. **协议正确**：走 OpenAI 兼容的 `/chat/completions` + `stream=True`。
     OpenAI 协议规定 `delta.content` 就是**增量**，所以不再需要 DashScope
     那个 `incremental_output` 开关 —— 历史上正是因为漏了它，
     拼接出的文本重复几十倍（单条落库膨胀到 12~26 万字符）。
  2. 长输出截断：接收阶段中断 + 落库前再截一次
  3. SSE 推流：meta / chunk / done 三类事件
  4. 本地规则兜底：AI 失败也必须有可执行建议，不能空
  5. 失败标 `data_status='ai_failed'` 但**不影响 CV 指标与趋势资格**
  6. 多提供方：dashscope / deepseek 只是 base_url + model + key 变量名不同

外加：归属校验（越权 404）、幂等回放、force 重生成。

网络层用假的 `httpx` 替换，跑的是**真实的 agent / recommendation 代码**，
只把最外层 HTTP 调用换掉 —— 这样 URL、payload、SSE 解析、增量拼接、
截断、解析兜底全都能被测到。
"""

import json
import os
import sys

import pytest

from conftest import BASE_DIR

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))
sys.path.insert(0, BASE_DIR)

pytest.importorskip('httpx')
from fastapi.testclient import TestClient      # noqa: E402

from scripts import create_tables              # noqa: E402
from models import db                          # noqa: E402
from services import assessment_service as svc  # noqa: E402
from services import auth_service, history_service, recommendation_service  # noqa: E402
from backend import config                     # noqa: E402
import features.skin_analysis.agent as agent_mod   # noqa: E402


# ══════════════════════════════════════════════════════════
# 假的 httpx：把 provider 的流式响应变成可控的增量块
# ══════════════════════════════════════════════════════════
class _FakeResponse:
    def __init__(self, chunks, status=200, error_body=''):
        self.status_code = status
        self._chunks = chunks
        self._error_body = error_body

    def read(self):
        return self._error_body.encode('utf-8')

    def iter_lines(self):
        for c in self._chunks:
            yield 'data: ' + json.dumps(
                {'choices': [{'delta': {'content': c}}]}, ensure_ascii=False)
        yield 'data: [DONE]'

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeHttpX:
    """替身模块：只有 `stream()` 被用到。"""

    def __init__(self, chunks=(), status=200, error_body=''):
        self.response = _FakeResponse(chunks, status, error_body)
        self.calls = []

    def stream(self, method, url, **kwargs):
        self.calls.append({'method': method, 'url': url, **kwargs})
        return self.response


def _patch_http(monkeypatch, **kw):
    fake = _FakeHttpX(**kw)
    monkeypatch.setattr(agent_mod, 'httpx', fake)
    return fake


GOOD_CHUNKS = [
    '## core_summary\n',
    '精简护肤，重点控油与屏障修护。\n',
    '## skin_type\n',
    '混合偏油性，T 区油脂偏旺。\n',
    '## suggestion\n',
    '### 日常护理\n- 温和清洁\n- 每日防晒\n',
]

_AI_ENV_NAMES = ('AI_PROVIDER', 'AI_API_KEY', 'AI_BASE_URL', 'AI_MODEL',
                 'DEEPSEEK_API_KEY', 'DASHSCOPE_API_KEY')


def _isolate_env(monkeypatch):
    """清干净 AI 相关环境变量，并标记 .env 已加载。

    ⚠️ 必要：开发机上的 `.env` 里**真的**有 Key，如果测试依赖"没配 Key"
    的状态，断言会随各人 `.env` 内容飘。这里既删变量，又把 `_ENV_LOADED`
    打成 True，防止 `load_env()` 从 `.env` 再灌回来。
    """
    monkeypatch.setattr(agent_mod, '_ENV_LOADED', True)
    for name in _AI_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


# ══════════════════════════════════════════════════════════
# 1. 协议：OpenAI 兼容 + 真增量
# ══════════════════════════════════════════════════════════
def test_agent_uses_openai_compatible_endpoint(monkeypatch):
    fake = _patch_http(monkeypatch, chunks=GOOD_CHUNKS)
    agent = agent_mod.SkinAnalysisAgent(api_key='k', provider='deepseek')

    agent.analyze_stream({'forehead': {'痘痘评分': 80}})

    call = fake.calls[0]
    assert call['method'] == 'POST'
    assert call['url'].endswith('/chat/completions'), call['url']
    assert 'api.deepseek.com' in call['url']
    assert call['json']['stream'] is True, 'stream 未开启就不是真流式'
    assert call['headers']['Authorization'] == 'Bearer k'
    # OpenAI 协议没有 incremental_output 这个概念；确认我们没在发无意义参数
    assert 'incremental_output' not in call['json']


def test_provider_dashscope_base_url(monkeypatch):
    fake = _patch_http(monkeypatch, chunks=GOOD_CHUNKS)
    agent_mod.SkinAnalysisAgent(api_key='k', provider='dashscope').analyze_stream({})
    assert 'dashscope.aliyuncs.com' in fake.calls[0]['url']
    assert 'compatible-mode' in fake.calls[0]['url']


def test_provider_defaults(monkeypatch):
    _isolate_env(monkeypatch)
    cfg = agent_mod.resolve_ai_config(api_key='k')
    assert cfg['provider'] == 'dashscope'
    assert cfg['model'] == 'qwen-plus'

    monkeypatch.setenv('AI_PROVIDER', 'deepseek')
    cfg = agent_mod.resolve_ai_config(api_key='k')
    assert cfg['provider'] == 'deepseek'
    assert cfg['model'] == 'deepseek-chat'
    assert 'api.deepseek.com' in cfg['base_url']


def test_custom_base_url_and_model(monkeypatch):
    _isolate_env(monkeypatch)
    monkeypatch.setenv('AI_BASE_URL', 'https://api.example.com/v1')
    monkeypatch.setenv('AI_MODEL', 'my-model')
    cfg = agent_mod.resolve_ai_config(api_key='k', provider='deepseek')
    assert cfg['base_url'] == 'https://api.example.com/v1'
    assert cfg['model'] == 'my-model'


def test_key_env_mapping_per_provider(monkeypatch):
    _isolate_env(monkeypatch)
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'ds-key')
    monkeypatch.setenv('DASHSCOPE_API_KEY', 'ali-key')
    assert agent_mod.resolve_ai_config(provider='deepseek')['api_key'] == 'ds-key'
    assert agent_mod.resolve_ai_config(provider='dashscope')['api_key'] == 'ali-key'

    # 通用名优先
    monkeypatch.setenv('AI_API_KEY', 'generic')
    assert agent_mod.resolve_ai_config(provider='deepseek')['api_key'] == 'generic'


def test_agent_requires_key(monkeypatch):
    _isolate_env(monkeypatch)
    with pytest.raises(ValueError):
        agent_mod.SkinAnalysisAgent(api_key='', provider='deepseek')


def test_provider_inferred_from_key_when_unset(monkeypatch):
    """没写 `AI_PROVIDER` 时按"哪个 Key 有值"反推提供方。

    这是最容易静默失效的一步：用户把 `DEEPSEEK_API_KEY` 填进 `.env`、
    没写 `AI_PROVIDER`，如果默认还是 dashscope 就会去读 `DASHSCOPE_API_KEY`
    拿到空串 → `ai_enabled=False` → 全程静默走规则模式，看起来"什么都没发生"。
    """
    _isolate_env(monkeypatch)

    # 只有 DeepSeek Key → 自动用 deepseek
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'ds')
    cfg = agent_mod.resolve_ai_config()
    assert cfg['provider'] == 'deepseek'
    assert 'api.deepseek.com' in cfg['base_url']
    assert cfg['api_key'] == 'ds'

    # 只有 DashScope Key → 自动用 dashscope
    monkeypatch.delenv('DEEPSEEK_API_KEY', raising=False)
    monkeypatch.setenv('DASHSCOPE_API_KEY', 'ali')
    cfg = agent_mod.resolve_ai_config()
    assert cfg['provider'] == 'dashscope'
    assert 'dashscope.aliyuncs.com' in cfg['base_url']

    # 两个都有 → 保持 dashscope（不改变既有行为）
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'ds')
    assert agent_mod.resolve_ai_config()['provider'] == 'dashscope'

    # 显式 AI_PROVIDER 永远优先
    monkeypatch.setenv('AI_PROVIDER', 'deepseek')
    assert agent_mod.resolve_ai_config()['provider'] == 'deepseek'


def test_agent_concatenates_deltas_without_duplication(monkeypatch):
    _patch_http(monkeypatch, chunks=GOOD_CHUNKS)
    res = agent_mod.SkinAnalysisAgent(api_key='k').analyze_stream(
        {'forehead': {'痘痘评分': 80}})

    assert '精简护肤' in res.core_summary
    assert '混合偏油' in res.skin_type
    assert '温和清洁' in res.suggestion_detail
    assert res.raw.count('## core_summary') == 1, '增量拼接出现了重复'


def test_agent_truncates_oversized_output(monkeypatch):
    _patch_http(monkeypatch, chunks=['x' * 500] * 20)      # 10000 字符
    res = agent_mod.SkinAnalysisAgent(api_key='k').analyze_stream({})
    assert len(res.raw) <= agent_mod.MAX_OUTPUT_CHARS + len(agent_mod.TRUNCATED_SUFFIX)
    assert '已截断' in res.raw


def test_agent_falls_back_when_format_missing(monkeypatch):
    _patch_http(monkeypatch, chunks=['就是一段没有分节的普通文字，关于护肤。'])
    res = agent_mod.SkinAnalysisAgent(api_key='k').analyze_stream({})
    assert res.suggestion_detail.strip(), '未匹配分段时应回退为整段原文'


def test_agent_surfaces_error_body(monkeypatch):
    """401 时要把响应体带出来，否则看不出是 Key 的问题。"""
    _patch_http(monkeypatch, status=401,
                error_body='{"error":{"message":"Invalid API-key provided."}}')
    with pytest.raises(RuntimeError) as ei:
        agent_mod.SkinAnalysisAgent(api_key='bad').analyze_stream({})
    msg = str(ei.value)
    assert '401' in msg and 'Invalid API-key' in msg


# ══════════════════════════════════════════════════════════
# 2. AI 输入形状与桌面端一致
# ══════════════════════════════════════════════════════════
REGION_METRICS = {
    name: {
        'valid': True, 'name_cn': name,
        'acne_raw': 1.0, 'pore_raw': 1.2, 'red_raw': 10.0, 'even_raw': 20.0,
        'acne_score': 80.0, 'pore_score': 70.0, 'red_score': 60.0,
        'even_score': 55.0, 'total_score': 68.0, 'failed_metrics': [],
    }
    for name in ('forehead', 'right_cheek', 'left_cheek', 'chin')
}


def test_ai_input_matches_desktop_keys():
    data = svc.ai_input_from_record({'region_metrics': REGION_METRICS})
    assert set(data) == {'forehead', 'right_cheek', 'left_cheek', 'chin'}
    assert data['forehead']['痘痘(越低越好)'] == 1.0
    assert data['forehead']['综合皮肤评分'] == 68.0


def test_advice_uses_nose_scores_when_present():
    regions = {**REGION_METRICS, 'nose': {'valid': True, 'total_score': 42.0}}
    data = svc.ai_input_from_record({'region_metrics': regions})
    assert data['nose']['综合皮肤评分'] == 42.0

    advice = recommendation_service.rule_based({}, regions)
    assert any('鼻部' in note for note in advice['region_notes'])


def test_ai_input_marks_invalid_region():
    data = svc.ai_input_from_record({'region_metrics': {
        'forehead': {'valid': False}, 'right_cheek': None,
        'left_cheek': None, 'chin': None}})
    assert data['forehead'] == {'无效': '区域像素不足'}


def test_ai_input_accepts_json_string():
    data = svc.ai_input_from_record(
        {'region_metrics': json.dumps(REGION_METRICS, ensure_ascii=False)})
    assert data['chin']['泛红评分'] == 60.0


# ══════════════════════════════════════════════════════════
# 3. SSE 端点
# ══════════════════════════════════════════════════════════
def _new_record(dbp, user_id, *, suggestion=None, data_status='ok'):
    return db.execute(
        '''INSERT INTO assessments
           (user_id, skin_score, acne_score, pore_score, redness_score, uniform_score,
            region_metrics, quality_flag, data_status, is_demo, algorithm_version,
            analysis_edge, frame_count, capture_source, skin_type, suggestion)
           VALUES (?,?,?,?,?,?,?,?,?,0,?,?,?,?,?,?)''',
        (user_id, 68.0, 80.0, 70.0, 60.0, 55.0,
         json.dumps(REGION_METRICS, ensure_ascii=False),
         'ok', data_status, 'cv-1.3.0', 1200, 1, 'mobile', None, suggestion),
        path=dbp)


@pytest.fixture()
def api(tmp_path, monkeypatch):
    dbp = str(tmp_path / 'ai.db')
    create_tables.create_all(dbp)
    monkeypatch.setattr(db, 'DB_PATH', dbp)
    monkeypatch.setattr(svc, 'DB_PATH', dbp)
    monkeypatch.setattr(svc, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    auth_service.reset_tokens()

    # 让路由认为"已配置 Key"，避免走"未配置 → 纯规则"分支
    settings = {'provider': 'deepseek', 'model': 'deepseek-chat',
                'base_url': 'https://api.deepseek.com/v1', 'api_key': 'test-key'}
    monkeypatch.setattr(config, 'ai_settings', lambda: settings)
    monkeypatch.setattr(config, 'api_key', lambda: 'test-key')

    from backend.main import app

    auth_service.register('alice', 'alice123456')
    auth_service.register('bob', 'bob123456')
    client = TestClient(app)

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


def _events(text):
    """把 SSE 原始文本解析成 [(event, data_dict), ...]。"""
    out = []
    for block in text.split('\n\n'):
        block = block.strip()
        if not block or block.startswith(':'):
            continue
        ev = data = None
        for line in block.split('\n'):
            if line.startswith('event: '):
                ev = line[7:].strip()
            elif line.startswith('data: '):
                data = json.loads(line[6:])
        if ev:
            out.append((ev, data))
    return out


def test_ai_requires_token(api):
    rid = _new_record(api.dbp, api.alice_id)
    assert api.post(f'/api/assessments/{rid}/ai').status_code == 401


def test_ai_404_for_other_users_record(api):
    rid = _new_record(api.dbp, api.bob_id)
    r = api.post(f'/api/assessments/{rid}/ai', headers=api.alice)
    assert r.status_code == 404, '越权必须 404，不能 403 泄露记录存在性'


def test_ai_404_for_missing_record(api):
    assert api.post('/api/assessments/99999/ai',
                    headers=api.alice).status_code == 404


def test_ai_streams_chunks_and_persists(api, monkeypatch):
    _patch_http(monkeypatch, chunks=GOOD_CHUNKS)
    rid = _new_record(api.dbp, api.alice_id)

    r = api.post(f'/api/assessments/{rid}/ai', headers=api.alice)
    assert r.status_code == 200, r.text
    assert 'text/event-stream' in r.headers['content-type']

    evs = _events(r.text)
    names = [e for e, _ in evs]
    assert names[0] == 'meta'
    assert 'chunk' in names, 'SSE 没有推增量块，手机端只能干等'
    assert names[-1] == 'done'
    assert evs[0][1]['provider'] == 'deepseek'

    chunks = [d['text'] for e, d in evs if e == 'chunk']
    assert ''.join(chunks).count('温和清洁') == 1

    done = evs[-1][1]
    assert done['source'] == 'ai'
    assert done['persisted'] is True
    assert done['data_status'] == 'ok'

    row = db.query_one('SELECT skin_type, suggestion, data_status FROM assessments '
                       'WHERE id = ?', (rid,), path=api.dbp)
    assert '混合偏油' in row['skin_type']
    assert '温和清洁' in row['suggestion']
    assert row['data_status'] == 'ok'


def test_ai_uses_photo_quality_without_sending_original(api, monkeypatch):
    fake = _patch_http(monkeypatch, chunks=GOOD_CHUNKS)
    rid = _new_record(api.dbp, api.alice_id)
    monkeypatch.setattr(db, 'load_assessment_visuals', lambda _: {
        'photo_quality': {'score': 42, 'issues': ['blurry']},
        'capture_quality': {'violations': [{'code': 'UNDEREXPOSED'}]},
        'texture': {'path': 'private-photo.png'},
    })
    response = api.post(f'/api/assessments/{rid}/ai', headers=api.alice)
    assert response.status_code == 200
    message = fake.calls[0]['json']['messages'][1]['content']
    assert '照片质量参考分: 42' in message
    assert 'blurry' in message
    assert 'UNDEREXPOSED' in message
    assert 'private-photo.png' not in message


def test_ai_failure_falls_back_to_rule_and_marks_ai_failed(api, monkeypatch):
    """AI 401 → 规则兜底 + 标 ai_failed + CV 指标一字不动。"""
    _patch_http(monkeypatch, status=401,
                error_body='{"error":{"message":"Invalid API-key provided."}}')
    rid = _new_record(api.dbp, api.alice_id)

    fields = ('skin_score', 'acne_score', 'pore_score', 'redness_score',
              'uniform_score', 'quality_flag')
    before = db.query_one(
        f'SELECT {", ".join(fields)} FROM assessments WHERE id = ?',
        (rid,), path=api.dbp)

    r = api.post(f'/api/assessments/{rid}/ai', headers=api.alice)
    assert r.status_code == 200, r.text
    done = _events(r.text)[-1][1]

    assert done['source'] == 'rule', '失败必须降级到规则模式'
    assert done['detail'].strip(), '降级后必须有可执行建议，不能空'
    assert done['data_status'] == 'ai_failed'
    assert '401' in (done['ai_error'] or '')

    after = db.query_one(
        f'SELECT {", ".join(fields)}, suggestion, data_status '
        'FROM assessments WHERE id = ?', (rid,), path=api.dbp)

    assert after['data_status'] == 'ai_failed'
    assert after['suggestion'].strip(), '降级建议也要落库，否则重看还是空'
    for k in fields:
        assert after[k] == before[k], f'AI 失败污染了 CV 字段 {k}'


def test_ai_failed_record_keeps_trend_eligibility(api, monkeypatch):
    """`ai_failed` 只表示 AI 没生成出来，**不得**把记录踢出趋势。"""
    _patch_http(monkeypatch, status=500, error_body='boom')
    rid = _new_record(api.dbp, api.alice_id)
    api.post(f'/api/assessments/{rid}/ai', headers=api.alice)

    series = history_service.trend_series(api.alice_id, days=3650)
    assert rid in [p['id'] for p in series], 'ai_failed 记录被错误地排除出趋势'


def test_ai_cached_replay_skips_model(api, monkeypatch):
    fake = _patch_http(monkeypatch, chunks=GOOD_CHUNKS)
    rid = _new_record(api.dbp, api.alice_id)

    api.post(f'/api/assessments/{rid}/ai', headers=api.alice)
    assert len(fake.calls) == 1

    r = api.post(f'/api/assessments/{rid}/ai', headers=api.alice)
    assert _events(r.text)[-1][1]['cached'] is True
    assert len(fake.calls) == 1, '已有建议时又调了一次模型，白烧 token'

    r = api.post(f'/api/assessments/{rid}/ai?force=1', headers=api.alice)
    assert _events(r.text)[-1][1]['cached'] is False
    assert len(fake.calls) == 2


def test_ai_failed_force_regeneration_keeps_previous_good_advice(api, monkeypatch):
    """`force=1` 重生成**失败**时，不能把库里那条好建议换成规则兜底文本。

    覆盖是不可撤销的：旧文本一个字都不留。所以这次 AI 挂了就应该一个字段都
    不写，原样回传旧文本并置 `kept_previous: True`，前端据此告诉用户
    "重新生成失败，已保留原有建议"。
    """
    old = '## suggestion\n原来的建议：温和清洁，注意防晒。'
    rid = _new_record(api.dbp, api.alice_id, suggestion=old, data_status='ok')
    _patch_http(monkeypatch, status=503, error_body='upstream busy')

    r = api.post(f'/api/assessments/{rid}/ai?force=1', headers=api.alice)
    assert r.status_code == 200, r.text
    done = _events(r.text)[-1][1]

    assert done['kept_previous'] is True
    assert done['source'] == 'rule', '本次尝试确实降级了，别谎报成功'
    assert done['detail'] == old, '回传的必须是库里那条旧文本'
    assert done['data_status'] == 'ok', '旧建议没被换掉，状态也不该降级'
    assert done['ai_error'], '失败原因要带出来，别让用户以为点了没反应'

    row = db.query_one('SELECT suggestion, data_status FROM assessments WHERE id = ?',
                       (rid,), path=api.dbp)
    assert row['suggestion'] == old, '好建议被规则兜底覆盖了，用户无法恢复'
    assert row['data_status'] == 'ok'


def test_ai_force_regeneration_still_overwrites_bad_previous_advice(api, monkeypatch):
    """旧文本本身是坏的（legacy_bad 的 26 万字符 / 上次的规则兜底）→ 照常覆盖。

    不这样做的话那批异常记录永远修不好：每次都"保留原有建议"就永远是垃圾。
    """
    _patch_http(monkeypatch, status=500, error_body='boom')

    for status, old in (('legacy_bad', '垃圾' * 100000), ('ai_failed', '上次的规则兜底')):
        rid = _new_record(api.dbp, api.alice_id, suggestion=old, data_status=status)
        done = _events(
            api.post(f'/api/assessments/{rid}/ai?force=1', headers=api.alice).text)[-1][1]

        assert done.get('kept_previous') is not True, f'{status} 不该保留'
        row = db.query_one('SELECT suggestion, data_status FROM assessments WHERE id = ?',
                           (rid,), path=api.dbp)
        assert row['suggestion'] != old, f'{status} 的旧文本必须被换掉'
        assert row['data_status'] == 'ai_failed'


def test_ai_force_regeneration_success_overwrites_good_advice(api, monkeypatch):
    """正常路径：`force=1` 且这次真的生成了 → 新文本覆盖旧的，不搞「保留」。"""
    old = '## suggestion\n旧建议：多喝水。'
    rid = _new_record(api.dbp, api.alice_id, suggestion=old, data_status='ok')
    fake = _patch_http(monkeypatch, chunks=GOOD_CHUNKS)

    done = _events(
        api.post(f'/api/assessments/{rid}/ai?force=1', headers=api.alice).text)[-1][1]

    assert len(fake.calls) == 1, 'force 必须真的重新调模型'
    assert done['source'] == 'ai'
    assert done.get('kept_previous') is not True
    assert '温和清洁' in done['detail'] and done['detail'] != old

    row = db.query_one('SELECT suggestion, data_status FROM assessments WHERE id = ?',
                       (rid,), path=api.dbp)
    assert '温和清洁' in row['suggestion']
    assert row['data_status'] == 'ok'


def test_ai_retries_when_previous_attempt_failed(api, monkeypatch):
    """上次标了 ai_failed 的记录，再点一次应真的重试。"""
    _patch_http(monkeypatch, status=500, error_body='第一次失败')
    rid = _new_record(api.dbp, api.alice_id)
    api.post(f'/api/assessments/{rid}/ai', headers=api.alice)

    _patch_http(monkeypatch, chunks=GOOD_CHUNKS)
    r = api.post(f'/api/assessments/{rid}/ai', headers=api.alice)
    done = _events(r.text)[-1][1]

    assert done['cached'] is False
    assert done['source'] == 'ai'
    assert done['data_status'] == 'ok'

    row = db.query_one('SELECT data_status, suggestion FROM assessments WHERE id = ?',
                       (rid,), path=api.dbp)
    assert row['data_status'] == 'ok'
    assert '温和清洁' in row['suggestion']


def test_ai_without_key_returns_rule_immediately(api, monkeypatch):
    monkeypatch.setattr(config, 'api_key', lambda: '')
    rid = _new_record(api.dbp, api.alice_id)

    evs = _events(api.post(f'/api/assessments/{rid}/ai',
                           headers=api.alice).text)
    assert evs[0][1]['ai_enabled'] is False
    done = evs[-1][1]
    assert done['source'] == 'rule'
    assert done['detail'].strip()


def test_ai_persisted_suggestion_is_length_capped(api, monkeypatch):
    _patch_http(monkeypatch, chunks=['## suggestion\n'] + ['长' * 500] * 20)
    rid = _new_record(api.dbp, api.alice_id)

    api.post(f'/api/assessments/{rid}/ai', headers=api.alice)
    row = db.query_one('SELECT suggestion FROM assessments WHERE id = ?',
                       (rid,), path=api.dbp)

    limit = config.AI_MAX_CHARS + len(agent_mod.TRUNCATED_SUFFIX) + 50
    assert len(row['suggestion']) <= limit, (
        f'落库建议长度 {len(row["suggestion"])} 超过上限 {limit}')


# ══════════════════════════════════════════════════════════
# 4. 规则模式与 AI 模式的字段必须一致
# ══════════════════════════════════════════════════════════
def test_rule_based_exposes_detail_field():
    """规则模式原来只有 `suggestions`（列表），没有 `detail`。
    两条路径字段不一致，调用方就得写分支，一不留神把兜底存成空字符串。"""
    r = recommendation_service.rule_based(
        {'acne_score': 40, 'pore_score': 55, 'redness_score': 75,
         'uniform_score': 90})
    assert isinstance(r.get('detail'), str) and r['detail'].strip()
    assert '痘痘' in r['detail']
    assert r['source'] == 'rule'
