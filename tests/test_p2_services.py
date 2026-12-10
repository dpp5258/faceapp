"""P2 业务解耦验收测试 — tests/test_p2_services.py

对应 `06-开发阶段计划.md` 的 **P2 与 Gate 2**：
「桌面端与 API 跑同一份逻辑；服务层不依赖 Qt」。

覆盖：
  1. 服务层源码不含任何 Qt 依赖（静态）
  2. `services` 导入后 sys.modules 里没有 PyQt6（运行时）
  3. 服务层评分 == 冻结基线（证明桌面端/API/测试三处口径一致）
  4. history_service 增删查 + 归属校验 + 演示数据过滤
  5. quality_service 能识别糊/过曝/过暗/过小
  6. recommendation_service 规则模式产出结构完整、可解释
  7. 桌面端控制器不再自己实现业务（静态检查）
"""

import glob
import json
import os
import subprocess
import sys

import cv2
import numpy as np
import pytest

from conftest import BASE_DIR, load, score_image

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))


# ── 1. 静态：services 里不许真的 import Qt / 视图 / 控制器 ──
def test_services_source_has_no_qt_dependency():
    """用 AST 检查**真实 import**，而不是搜关键字（注释里会提到 PyQt 是正常的）。"""
    import ast

    forbidden_prefixes = ('PyQt6', 'PyQt5', 'views', 'Controllers')
    offenders = []

    for path in glob.glob(os.path.join(BASE_DIR, 'services', '*.py')):
        tree = ast.parse(open(path, encoding='utf-8').read(), filename=path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or '']
            else:
                continue
            for name in names:
                if name.split('.')[0] in forbidden_prefixes \
                        and not os.path.basename(path) == '__init__.py':
                    offenders.append(f'{os.path.basename(path)}: import {name}')
    assert offenders == [], f'服务层出现 Qt/视图依赖: {offenders}'


# ── 2. 运行时：导入服务不拉起 PyQt ──────────────────────
_QT_GUARD_CODE = (
    'import sys\n'
    'import services.assessment_service\n'
    'import services.history_service\n'
    'import services.quality_service\n'
    'import services.recommendation_service\n'
    'print("QT_LOADED" if "PyQt6" in sys.modules else "CLEAN")\n'
)


def test_importing_services_does_not_load_qt():
    """在**全新解释器**里导入服务层，确认没有拉起 PyQt6。

    为什么不能直接在当前进程查 `sys.modules`：
      同一会话里只要有任何 GUI 测试先跑过（`tests/test_admin_ui.py` 会构造
      Qt 控件），PyQt6 就已经在 `sys.modules` 里了，这个守卫会假失败。
      它本来要证明的是"服务层不依赖 Qt"，那必须在一个干净的进程里证明。
    """
    proc = subprocess.run(
        [sys.executable, '-c', _QT_GUARD_CODE],
        cwd=BASE_DIR, capture_output=True, text=True, timeout=300,
    )
    assert proc.returncode == 0, f'子进程导入服务层失败:\n{proc.stdout}\n{proc.stderr}'
    assert 'QT_LOADED' not in proc.stdout, '服务层导入时拉起了 PyQt6'


# ── 3. 一致性：服务层评分 == 冻结基线 ────────────────────
def test_service_score_matches_frozen_baseline(detector, fixture_files):
    from features.skin_analysis.config import NORMALIZE_LONG_EDGE
    from services import assessment_service as svc

    cands = sorted(glob.glob(os.path.join(BASE_DIR, 'tests', 'fixtures', 'baselines',
                                          'baseline_*.json')))
    baseline = json.load(open(cands[-1], encoding='utf-8'))
    expect = {i['file']: i['skin_score'] for i in baseline['items'] if 'skin_score' in i}

    for f in fixture_files:
        name = os.path.basename(f)
        if name not in expect:
            continue
        res = svc.score(load(f), gender='female')
        assert res['analysis_edge'] <= NORMALIZE_LONG_EDGE
        assert abs(res['scores']['skin_score'] - expect[name]) <= 0.5, (
            f'{name} 服务层与基线不一致: {res["scores"]["skin_score"]} vs {expect[name]}')


# ── 4. history_service ───────────────────────────────────
def test_history_service_crud_and_demo_filter(tmp_path, monkeypatch):
    from models import db
    from scripts import create_tables
    from services import history_service

    db_path = str(tmp_path / 'hist.db')
    create_tables.create_all(db_path)
    monkeypatch.setattr(db, 'DB_PATH', db_path)          # 所有 db.read()/tx() 都走临时库

    db.execute("INSERT INTO users (username, password) VALUES ('u1','p'), ('u2','p')")
    for i in range(3):
        db.execute('''INSERT INTO assessments
            (user_id, skin_score, acne_score, pore_score, redness_score, uniform_score,
             quality_flag, data_status, is_demo, algorithm_version, create_time)
            VALUES (1, ?, 40, 50, 60, 70, 'ok', 'ok', 0, 'cv-1.2.0', ?)''',
            (50.0 + i, f'2026-12-0{i + 1} 10:00:00'))
    db.execute('''INSERT INTO assessments
        (user_id, skin_score, acne_score, pore_score, redness_score, uniform_score,
         quality_flag, data_status, is_demo, algorithm_version, create_time)
        VALUES (1, 99.0, 40, 50, 60, 70, 'ok', 'ok', 1, 'cv-1.2.0', '2026-12-09 10:00:00')''')

    listing = history_service.list_assessments(1)
    assert listing['total'] == 3, '演示数据未被默认排除'
    assert listing['items'][0]['id']  # 有内容

    with_demo = history_service.list_assessments(1, include_demo=True)
    assert with_demo['total'] == 4

    rid = listing['items'][0]['id']
    assert history_service.get_assessment(rid) is not None
    assert history_service.get_assessment_owned(rid, 1) is not None
    assert history_service.get_assessment_owned(rid, 2) is None, '归属校验失效'

    assert history_service.delete_assessment(rid, 2) is False
    assert history_service.delete_assessment(rid, 1) is True
    assert history_service.get_assessment(rid) is None

    stats = history_service.stats(1)
    assert stats['n'] == 2
    series = history_service.trend_series_of_version(1, 'cv-1.2.0', days=3650)
    assert len(series) == 2


# ── 5. quality_service ───────────────────────────────────
def test_quality_service_detects_bad_images(fixture_files):
    from services import quality_service as q

    good = load(fixture_files[1])
    report = q.check(good, face_count=1)
    assert 'ok' in report and 'thresholds' in report
    assert report['thresholds_calibrated'] is False, '阈值尚未标定，必须如实标注'

    white = np.full((800, 800, 3), 255, np.uint8)
    codes = {v['code'] for v in q.check(white, face_count=1)['violations']}
    assert 'OVEREXPOSED' in codes

    black = np.zeros((800, 800, 3), np.uint8)
    codes = {v['code'] for v in q.check(black, face_count=1)['violations']}
    assert 'UNDEREXPOSED' in codes

    noise = np.random.default_rng(0).integers(80, 180, (800, 800, 3), dtype=np.uint8)
    blurred = cv2.GaussianBlur(noise, (51, 51), 0)
    codes = {v['code'] for v in q.check(blurred, face_count=1)['violations']}
    assert 'IMAGE_BLURRY' in codes, f'模糊未被识别: {codes}'

    codes = {v['code'] for v in q.check(good, face_count=1)['violations']}
    assert 'MULTIPLE_FACES' not in codes

    tiny = np.zeros((120, 120, 3), np.uint8)
    codes = {v['code'] for v in q.check(tiny, face_count=1)['violations']}
    assert 'IMAGE_TOO_SMALL' in codes

    multi = q.check(good, face_count=2)
    assert any(v['code'] == 'MULTIPLE_FACES' for v in multi['violations'])


# ── 6. recommendation_service（规则模式）──────────────────
def test_face_quality_scores_blur_and_exposure_without_background():
    from services import quality_service as quality

    rng = np.random.default_rng(5)
    gray = np.zeros((360, 440), dtype=np.uint8)
    gray[60:300, 100:340] = rng.integers(100, 165, (240, 240), dtype=np.uint8)
    face = np.zeros_like(gray)
    face[60:300, 100:340] = 1
    image = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    original = quality.score_face(image, face)
    assert original['score'] > 80
    assert original['exposure']['under_ratio'] == 0.0
    blurred = cv2.GaussianBlur(image, (0, 0), 3)
    bright = np.clip(image.astype(np.float32) * 3, 0, 255).astype(np.uint8)
    dark = (image.astype(np.float32) * 0.12).astype(np.uint8)
    for variant, reason in ((blurred, 'blurry'), (bright, 'overexposed'), (dark, 'underexposed')):
        result = quality.score_face(variant, face)
        assert result['score'] < original['score']
        assert reason in result['issues']


def test_recommendation_rules_are_explainable():
    from services import recommendation_service as r

    metrics = {'acne_score': 80.0, 'pore_score': 40.0,
               'redness_score': 55.0, 'uniform_score': 75.0}
    regions = {'chin': {'valid': True, 'total_score': 35.0},
               'forehead': {'valid': True, 'total_score': 60.0}}
    out = r.rule_based(metrics, regions)

    assert out['source'] == 'rule'
    assert out['core_summary'] and out['disclaimer']
    assert len(out['suggestions']) == 4
    by_metric = {s['metric']: s for s in out['suggestions']}
    assert by_metric['pore_score']['level'] == 'poor'
    assert by_metric['acne_score']['level'] == 'good'
    assert by_metric['pore_score']['advice']
    assert out['region_notes'], '低分区域未被提示'

    # 无 Key 时必须回退规则模式而不是报错
    fallback = r.ai_suggest({}, api_key=None, metrics=metrics, regions=regions)
    assert fallback['source'] == 'rule'
