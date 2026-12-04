"""管理端界面冒烟 — tests/test_admin_ui.py

P5-5 裁剪时踩过一个坑：`git rm -r` 之后残留的 `__pycache__` 让被删目录
仍然能被 import（Python 把它当命名空间包），"导入成功"其实文件早没了。
所以桌面端需要有**真正构造控件**的守卫，光跑服务层测试不够。

本文件在 offscreen 平台下构造 `AdminWindow`，断言：
  · 四个页签都在
  · 三个表格能真的填上数据（不是空壳）
  · 系统状态能读到算法版本 / 数据库完整性

无显示环境也能跑（`QT_QPA_PLATFORM=offscreen`）。
"""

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


@pytest.fixture(scope='session')
def qapp():
    """Qt 平台插件不可用时跳过，而不是弄红整个测试套件。

    CI（ubuntu-latest）若缺 headless 依赖（libEGL / libxkbcommon 等），
    构造 QApplication 会抛 RuntimeError。那种环境里 UI 测试本来就没法跑，
    跳过 + 写明原因，比报一堆看不出所以然的失败更有用。
    """
    try:
        app = QApplication.instance() or QApplication([])
    except Exception as e:                                      # noqa: BLE001
        pytest.skip(f'Qt 平台插件不可用，跳过 UI 测试：{e}')
    yield app


@pytest.fixture()
def admin_env(tmp_path, monkeypatch, qapp):
    """临时库 + 一个有数据的管理员窗口。"""
    db_path = str(tmp_path / 'admin_ui.db')
    create_tables.create_all(db_path)
    monkeypatch.setattr(db, 'DB_PATH', db_path)

    db.execute(
        'INSERT INTO users (username, password, phone, role, status) '
        "VALUES ('root', 'x', NULL, 'admin', 'approved')")
    db.execute(
        'INSERT INTO assessments (user_id, beauty_score, algorithm_version, '
        'quality_flag, data_status) '
        "VALUES (1, 77.5, 'cv-1.4.0', 'ok', 'ok')")
    db.execute(
        "INSERT INTO security_logs (user_id, log_type, details) "
        "VALUES (1, 'login', '测试日志')")

    from views.admin_window import AdminWindow
    window = AdminWindow({'id': 1, 'username': 'root', 'role': 'admin',
                          'status': 'approved'})
    yield window
    window.close()


def test_admin_window_has_four_tabs(admin_env):
    titles = [admin_env.tabs.tabText(i) for i in range(admin_env.tabs.count())]
    assert titles == ['用户管理', '全站记录', '安全日志', '系统状态']


def test_admin_window_tables_are_populated(admin_env):
    assert admin_env.users_table.rowCount() == 1
    assert admin_env.records_table.rowCount() == 1
    assert admin_env.logs_table.rowCount() == 1
    # 用户表的列数固定，防止有人改表头忘了同步
    assert admin_env.users_table.columnCount() == 7


def test_admin_window_system_status_reads_real_config(admin_env):
    pairs = {}
    for r in range(admin_env.system_table.rowCount()):
        key = admin_env.system_table.item(r, 0)
        value = admin_env.system_table.item(r, 1)
        pairs[key.text() if key else ''] = value.text() if value else ''

    assert pairs.get('算法版本'), '必须能读到当前算法版本'
    assert pairs.get('完整性检查') == 'ok'


def test_admin_window_has_logout_signal(admin_env):
    # login_window 依赖这个信号把窗口接回登录页
    assert hasattr(admin_env, 'logout_signal')
