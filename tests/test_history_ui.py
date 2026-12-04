"""桌面端「记录」页测试 — tests/test_history_ui.py

P5-9 新增的 `views/pages/history_page.py` 守卫。它补回的是 P5-5 裁掉的历史页，
所以重点测三件容易悄悄坏掉的事：

  1. **能看到自己的记录**（分页服务接对了、字段没取错）
  2. **详情真的填上了**（四区域表、口径行、AI 建议，不是空壳）
  3. **只看到自己的**（跨用户不泄露——这是服务层 `get_assessment_owned` 的契约，
     界面必须走它，不能自己写 SQL）

外加空态与"原图丢失"这两个必然会遇到的边界。

无显示环境也能跑（`QT_QPA_PLATFORM=offscreen`）。
"""

import json
import os
import sys

import pytest

from conftest import BASE_DIR

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

pytest.importorskip('PyQt6.QtWidgets')

from PyQt6.QtWidgets import QApplication   # noqa: E402

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

from scripts import create_tables           # noqa: E402
from models import db                       # noqa: E402

# 一份真实形状的 region_metrics（键名取自 cv-1.4.0 的落库格式）
REGION_METRICS = {
    'forehead': {
        'valid': True, 'name_cn': '额头',
        'acne_raw': 0.01, 'pore_raw': 2.27, 'red_raw': 13.0, 'even_raw': 40.33,
        'acne_score': 100.0, 'pore_score': 3.6, 'red_score': 59.1, 'even_score': 0.0,
        'total_score': 42.9, 'failed_metrics': [],
    },
    'right_cheek': {
        'valid': True, 'name_cn': '右脸颊',
        'acne_raw': 4.52, 'pore_raw': 0.74, 'red_raw': 16.86, 'even_raw': 18.11,
        'acne_score': 42.6, 'pore_score': 100.0, 'red_score': 24.0, 'even_score': 88.1,
        'total_score': 65.2, 'failed_metrics': [],
    },
    'left_cheek': {
        'valid': True, 'name_cn': '左脸颊',
        'acne_raw': 0.02, 'pore_raw': 0.86, 'red_raw': 9.52, 'even_raw': 17.81,
        'acne_score': 100.0, 'pore_score': 98.4, 'red_score': 90.6, 'even_score': 89.4,
        'total_score': 95.5, 'failed_metrics': [],
    },
    'chin': {
        'valid': False, 'name_cn': '下巴',
        'acne_raw': 9.45, 'pore_raw': 0.79, 'red_raw': 22.2, 'even_raw': 18.09,
        'acne_score': None, 'pore_score': None, 'red_score': None, 'even_score': None,
        'total_score': None, 'failed_metrics': ['acne'],
    },
}


@pytest.fixture(scope='session')
def qapp():
    """同 test_admin_ui：Qt 起不来就跳过，别让 CI 因为缺 headless 依赖变红。"""
    try:
        app = QApplication.instance() or QApplication([])
    except Exception as e:                                      # noqa: BLE001
        pytest.skip(f'Qt 平台插件不可用，跳过 UI 测试：{e}')
    yield app


@pytest.fixture()
def env(tmp_path, monkeypatch, qapp):
    """临时库 + 两个用户（u1 有 2 条记录，u2 有 1 条）。"""
    db_path = str(tmp_path / 'history_ui.db')
    create_tables.create_all(db_path)
    monkeypatch.setattr(db, 'DB_PATH', db_path)

    uid1 = db.execute(
        'INSERT INTO users (username, password, phone, role, status) '
        "VALUES ('u1', 'x', NULL, 'user', 'approved')")
    uid2 = db.execute(
        'INSERT INTO users (username, password, phone, role, status) '
        "VALUES ('u2', 'x', NULL, 'user', 'approved')")

    def add(uid, score, created, edge=580, frames=1, source='mobile',
            image_path='uploads/assessments/not_exists.jpg'):
        return db.execute(
            'INSERT INTO assessments (user_id, skin_score, acne_score, pore_score, '
            'redness_score, uniform_score, beauty_score, region_metrics, '
            'algorithm_version, analysis_edge, frame_count, capture_source, '
            'quality_flag, data_status, is_demo, image_path, create_time, suggestion, '
            'skin_type) '
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'cv-1.4.0', ?, ?, ?, 'ok', 'ok', 0, ?, ?, ?, ?)",
            (uid, score, 88.0, 70.0, 60.0, 75.0, score,
             json.dumps(REGION_METRICS, ensure_ascii=False),
             edge, frames, source, image_path, created,
             '### 日常护理\n- 做好防晒', '混合性肌肤'))

    r_new = add(uid1, 66.1, '2026-12-02 23:49:55')
    add(uid1, 58.3, '2026-12-01 23:37:00', source='pc', frames=3)
    add(uid2, 91.2, '2026-12-02 20:00:00')          # 别人的记录，不该出现在 u1 的列表里

    yield {'uid1': uid1, 'uid2': uid2, 'newest': r_new, 'db_path': db_path}


def make_page(env):
    from views.pages.history_page import HistoryPage
    return HistoryPage({'id': env['uid1'], 'username': 'u1', 'role': 'user'})


# ── 1. 列表 ────────────────────────────────────────────────────────────
def test_lists_only_own_records(env):
    page = make_page(env)
    assert page.table.rowCount() == 2, '应只列出 u1 自己的 2 条记录'
    assert page.total == 2
    assert '共 2 条' in page.lbl_total.text()

    scores = {page.table.item(r, 1).text() for r in range(page.table.rowCount())}
    assert scores == {'66.1', '58.3'}, f'综合分列不对: {scores}'


def test_newest_record_first(env):
    from PyQt6.QtCore import Qt

    page = make_page(env)
    assert page.table.item(0, 1).text() == '66.1', '最新一条应排在第一行'
    first_id = page.table.item(0, 0).data(Qt.ItemDataRole.UserRole)
    assert first_id == env['newest'], f'第一列必须挂记录 id（UserRole），实际 {first_id!r}'


# ── 2. 详情 ────────────────────────────────────────────────────────────
def test_detail_is_filled_not_empty(env):
    page = make_page(env)
    assert page.lbl_detail_title.text().startswith('记录 #')
    meta = page.lbl_meta.text()
    assert '综合分 66.1' in meta
    assert '算法 cv-1.4.0' in meta, f'口径行缺失: {meta}'
    assert '580' in meta and '手机' in meta

    assert page.region_table.rowCount() == 4, '四区域应各占一行'
    names = [page.region_table.item(r, 0).text() for r in range(4)]
    assert names[:3] == ['额头', '右脸颊', '左脸颊'], names
    assert names[3].startswith('下巴'), names

    # 额头综合分 42.9
    assert page.region_table.item(0, 1).text() == '42.9'
    # 下巴 valid=False → 行首标「无效」，分数位全部显示占位符
    assert '无效' in names[3]
    assert page.region_table.item(3, 1).text() == '—'


def test_suggestion_rendered(env):
    page = make_page(env)
    text = page.txt_suggestion.toPlainText()
    assert '混合性肌肤' in text, '肤质判断没渲染出来'
    assert '防晒' in text, 'AI 建议正文没渲染出来'


def test_missing_image_degrades(env):
    page = make_page(env)                       # image_path 指向不存在的文件
    assert '原图' in page.lbl_image.text(), '原图缺失应给出可读提示而不是空白'
    assert page.lbl_image.pixmap().isNull()


# ── 3. 边界 ────────────────────────────────────────────────────────────
def test_empty_state(env):
    from views.pages.history_page import HistoryPage
    page = HistoryPage({'id': 999999, 'username': 'nobody'})
    assert page.table.rowCount() == 0
    assert '还没有记录' in page.lbl_meta.text()
    assert not page.btn_prev.isEnabled()
    assert not page.btn_next.isEnabled()


def test_pager_disabled_on_single_page(env):
    page = make_page(env)
    assert not page.btn_prev.isEnabled()
    assert not page.btn_next.isEnabled()
    assert '/ 1 页' in page.lbl_page.text()


def test_pagination_splits_pages(env, monkeypatch):
    """把页大小改成 1，验证翻页真的换了内容。"""
    page = make_page(env)
    page.size = 1
    page.reload()
    assert page.lbl_page.text() == '第 1 / 2 页'
    assert page.table.rowCount() == 1
    assert page.btn_next.isEnabled()

    page._turn_page(1)
    assert page.lbl_page.text() == '第 2 / 2 页'
    assert page.table.rowCount() == 1
    assert page.btn_prev.isEnabled()
    assert page.btn_next.isEnabled() is False


# ── 4. 接进主窗口 ──────────────────────────────────────────────────────
def test_main_window_has_three_pages(env, monkeypatch):
    """主页 / 记录 / 个人 —— 记录页必须真的挂在主窗口里，而不是只有个文件。"""
    import utils.bgm_manager as bgm

    monkeypatch.setattr(bgm.BGMManager, 'is_enabled', lambda self: False)

    from views.main_window import MainWindow
    win = MainWindow({'id': env['uid1'], 'username': 'u1', 'role': 'user'})
    try:
        assert win.stacked_widget.count() == 3
        assert win.btn_history.text() == '记录'

        win.btn_history.click()
        assert win.stacked_widget.currentIndex() == 1
        assert win.history_page.table.rowCount() == 2

        win.btn_profile.click()
        assert win.stacked_widget.currentIndex() == 2
    finally:
        win.close()
