"""管理端窗口 — views/admin_window.py

P5-5 裁剪时把原来的管理端一并删掉了（`admin_window.py`、用户审核、内容审核、公告管理）。
后来确认需要"**电脑端保留管理员，手机端登录不了**"，于是按最小范围重建：

    页签 1  用户管理    全部账号 + 禁用/启用（唯一写操作）
    页签 2  全站记录    跨用户的分析记录（只读）
    页签 3  安全日志    改密 / 换手机号 / 管理动作审计（只读）
    页签 4  系统状态    算法版本、评分标定、AI 配置、数据库连通（只读）

刻意**没有**恢复：公告管理、内容审核（`announcements` / `user_posts`）。
这两块正是 P5-5 决定裁掉的社交功能，复活它们等于把裁剪白做。

## 安全边界在哪

不在这个文件里。真正的边界是：

  · 桌面端登录 = 本地直连 SQLite，不经网络 → 管理员只能用电脑
  · 手机端登录 = `POST /api/user/login` → 后端拒签管理员令牌（403 ADMIN_LOCAL_ONLY）
  · 每次鉴权 `backend/auth.py: current_user()` 再拦一次（让旧令牌立即失效）

所以本窗口里的跨用户查询天然不可从局域网访问。这里的 `role` 检查只是
**界面层的防呆**（避免普通用户窗口被误构造），不要把它当成权限控制。
"""

from __future__ import annotations

import traceback

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QMainWindow,
    QMessageBox, QPushButton, QTabWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from Controllers import admin_controller
from .styles.style_manager import apply_global_style

# 状态显示：颜色只是辅助，文字本身必须能读懂（色弱/黑白打印也要能用）
_STATUS_STYLE = {
    'approved': ('#2E7D32', '正常'),
    'pending': ('#B26A00', '待定'),
    'banned': ('#C62828', '已禁用'),
    'rejected': ('#C62828', '已拒绝'),
}

_ROLE_TEXT = {'admin': '管理员', 'user': '普通用户'}


def _make_table(headers, stretch_last=False) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    header = table.horizontalHeader()
    for i in range(len(headers)):
        is_last = (i == len(headers) - 1)
        header.setSectionResizeMode(
            i, QHeaderView.ResizeMode.Stretch if (stretch_last and is_last)
            else QHeaderView.ResizeMode.ResizeToContents)
    return table


def _fill_table(table: QTableWidget, rows) -> None:
    table.setRowCount(0)
    table.setRowCount(len(rows))
    for r, cells in enumerate(rows):
        for c, value in enumerate(cells):
            item = QTableWidgetItem('' if value is None else str(value))
            item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            table.setItem(r, c, item)


def _section_label(text) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet('font-weight: bold; color: #B89BFF; margin-top: 6px;')
    return label


def _hint_label(text) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet('color: #888; font-size: 12px;')
    label.setWordWrap(True)
    return label


class AdminWindow(QMainWindow):
    """电脑端管理端。构造由 `views/login_window.py` 按 role 分流。"""

    logout_signal = pyqtSignal()

    def __init__(self, user_info=None):
        super().__init__()
        self.user_info = user_info or {}
        self._build_ui()
        self.reload_all()

    # ---------------------------------------------------------------- 构建

    def _build_ui(self):
        self.setWindowTitle('AI 肌肤管理 · 管理端（仅电脑端）')
        self.resize(1080, 720)
        apply_global_style(self)

        role = (self.user_info.get('role') or 'user').lower()
        if role != 'admin':
            # 不是硬失败：这里只是界面防呆，真正的权限边界在网络层（见模块 docstring）
            print(f'[WARN] AdminWindow 被非管理员构造（username='
                  f'{self.user_info.get("username")!r}，role={role}）')

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)

        # ---- 顶部栏
        top_bar = QWidget()
        top_bar.setObjectName('top_bar')
        top_bar.setFixedHeight(60)
        top_layout = QHBoxLayout(top_bar)

        username = self.user_info.get('username', '管理员')
        user_label = QLabel(f'🛠️ {username}（管理员）')
        user_label.setStyleSheet('color: #B89BFF; font-weight: bold;')
        top_layout.addWidget(user_label)
        top_layout.addStretch()

        self.btn_refresh = QPushButton('刷新')
        self.btn_logout = QPushButton('退出登录')
        self.btn_logout.setObjectName('success_btn')
        top_layout.addWidget(self.btn_refresh)
        top_layout.addWidget(self.btn_logout)

        # ---- 页签
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_users_tab(), '用户管理')
        self.tabs.addTab(self._build_records_tab(), '全站记录')
        self.tabs.addTab(self._build_logs_tab(), '安全日志')
        self.tabs.addTab(self._build_system_tab(), '系统状态')

        # ---- 底部状态
        self.status_label = QLabel('就绪')
        self.status_label.setStyleSheet('color: #666; padding: 4px 10px;')

        root.addWidget(top_bar)
        root.addWidget(self.tabs)
        root.addWidget(self.status_label)

        self.btn_refresh.clicked.connect(self.reload_all)
        self.btn_logout.clicked.connect(self.logout)

    def _build_users_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        self.users_summary = _section_label('—')
        layout.addWidget(self.users_summary)
        layout.addWidget(_hint_label(
            '「禁用」会让该账号在桌面端与手机端都无法登录（后端鉴权同样拦截）。'
            '不能禁用自己，也不能禁用最后一个管理员。'))

        bar = QHBoxLayout()
        self.btn_block = QPushButton('禁用选中账号')
        self.btn_unblock = QPushButton('恢复为正常')
        self.btn_pending = QPushButton('置为待定')
        bar.addWidget(self.btn_block)
        bar.addWidget(self.btn_unblock)
        bar.addWidget(self.btn_pending)
        bar.addStretch()
        layout.addLayout(bar)

        self.users_table = _make_table(
            ['ID', '用户名', '角色', '状态', '记录数', '手机', '创建时间'])
        layout.addWidget(self.users_table)

        self.btn_block.clicked.connect(lambda: self._set_selected_status('banned'))
        self.btn_unblock.clicked.connect(lambda: self._set_selected_status('approved'))
        self.btn_pending.clicked.connect(lambda: self._set_selected_status('pending'))
        return page

    def _build_records_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        self.records_summary = _section_label('—')
        self.versions_summary = _hint_label('—')
        layout.addWidget(self.records_summary)
        layout.addWidget(self.versions_summary)
        layout.addWidget(_hint_label(
            f'只读，最多显示最近 {admin_controller.DEFAULT_LIMIT} 条。'
            '不同 algorithm_version 的分数不可横向比较（版本隔离）。'))

        self.records_table = _make_table(
            ['ID', '用户', '总分', '肤色', '痘痘', '毛孔', '泛红', '均匀',
             '肤质', '算法版本', '质控', '数据状态', '帧数', '时间'],
            stretch_last=True)
        layout.addWidget(self.records_table)
        return page

    def _build_logs_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        self.logs_summary = _section_label('—')
        self.log_types_summary = _hint_label('—')
        layout.addWidget(self.logs_summary)
        layout.addWidget(self.log_types_summary)
        layout.addWidget(_hint_label(
            f'只读，最多显示最近 {admin_controller.DEFAULT_LIMIT} 条。'
            '含改密、换手机号、登录、以及管理端自身的操作。'))

        self.logs_table = _make_table(
            ['ID', '用户', '类型', '详情', '时间'], stretch_last=True)
        layout.addWidget(self.logs_table)
        return page

    def _build_system_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        layout.addWidget(_section_label('运行配置'))
        self.system_table = _make_table(['项目', '值'], stretch_last=True)
        layout.addWidget(self.system_table)

        self.btn_recheck = QPushButton('重新检查')
        row = QHBoxLayout()
        row.addWidget(self.btn_recheck)
        row.addStretch()
        layout.addLayout(row)
        self.btn_recheck.clicked.connect(self.load_system)
        return page

    # ---------------------------------------------------------------- 刷新

    def reload_all(self):
        for loader in (self.load_users, self.load_records,
                       self.load_logs, self.load_system):
            try:
                loader()
            except Exception as e:                            # noqa: BLE001
                traceback.print_exc()
                self.status_label.setText(f'{loader.__name__} 失败：{e}')

        try:
            c = admin_controller.counts()
            self.status_label.setText(
                f'账号 {c["users"]} · 记录 {c["assessments"]} · 日志 {c["logs"]}')
        except Exception:                                     # noqa: BLE001
            pass

    def load_users(self):
        rows = admin_controller.list_users()
        summary = admin_controller.user_summary()
        self.users_summary.setText(
            f'共 {summary.get("total", 0)} 个账号：'
            f'正常 {summary.get("approved", 0)} · '
            f'待定 {summary.get("pending", 0)} · '
            f'已禁用 {summary.get("blocked", 0)} · '
            f'管理员 {summary.get("admins", 0)}')

        _fill_table(self.users_table, [
            [r['id'], r['username'], _ROLE_TEXT.get((r['role'] or 'user').lower(), r['role']),
             _STATUS_STYLE.get((r['status'] or '').lower(),
                               ('#666', r['status'] or '未知'))[1],
             r['records'], r['phone'] or '未绑定', r['create_time']]
            for r in rows
        ])

        # 上色：只给"状态"列
        for i, r in enumerate(rows):
            color, _ = _STATUS_STYLE.get((r['status'] or '').lower(), ('#666', ''))
            item = self.users_table.item(i, 3)
            if item is not None:
                item.setForeground(QColor(color))

    def load_records(self):
        rows = admin_controller.list_assessments()
        summary = admin_controller.assessment_summary()
        self.records_summary.setText(
            f'共 {summary.get("total", 0)} 条记录：'
            f'质控通过 {summary.get("ok_quality", 0)} · '
            f'可进趋势 {summary.get("eligible", 0)}')

        versions = admin_controller.algorithm_versions()
        self.versions_summary.setText(
            '算法版本分布：' + ' · '.join(
                f'{v["version"]} {v["n"]} 条' for v in versions))

        _fill_table(self.records_table, [
            [r['id'], r['username'], r['beauty_score'], r['skin_score'],
             r['acne_score'], r['pore_score'], r['redness_score'], r['uniform_score'],
             r['skin_type'] or '—', r['algorithm_version'] or '—',
             r['quality_flag'] or '—', r['data_status'] or '—',
             r['frame_count'] if r['frame_count'] is not None else '—',
             r['create_time']]
            for r in rows
        ])

    def load_logs(self):
        rows = admin_controller.list_security_logs()
        types = admin_controller.log_type_summary()
        self.logs_summary.setText(f'共 {len(rows)} 条（最近 {admin_controller.DEFAULT_LIMIT} 条上限）')
        self.log_types_summary.setText(
            '类型分布：' + ' · '.join(f'{t["log_type"]} {t["n"]}' for t in types))

        _fill_table(self.logs_table, [
            [r['id'], r['username'], r['log_type'], r['details'], r['create_time']]
            for r in rows
        ])

    def load_system(self):
        info = admin_controller.system_status()
        calib = info.get('calibration') or {}

        rows = [
            ['算法版本', info.get('algorithm_version') or '—'],
            ['同时检测人脸数', info.get('detect_num_faces')],
            ['归一化长边', info.get('normalize_long_edge')],
            ['评分锚点样本数', calib.get('sample_count') if isinstance(calib, dict) else '—'],
            ['锚点校验', ('匹配' if calib.get('matched') else '不匹配')
             if isinstance(calib, dict) and 'matched' in calib else '—'],
            ['AI 供应商', info.get('ai_provider') or '—'],
            ['AI 模型', info.get('ai_model') or '—'],
            ['AI 是否已配置 Key', '是' if info.get('ai_enabled') else '否'],
            ['数据库路径', info.get('db_path')],
            ['数据库大小', f'{info["db_size_mb"]} MB' if info.get('db_size_mb') else '—'],
            ['完整性检查', info.get('integrity') or '—'],
            ['日志模式', info.get('journal_mode') or '—'],
            ['Python', info.get('python') or '—'],
        ]
        for err in (info.get('errors') or []):
            rows.append(['⚠️ 读取失败', err])

        _fill_table(self.system_table, rows)
        self.system_table.resizeRowsToContents()

    # ---------------------------------------------------------------- 动作

    def _selected_user_id(self):
        row = self.users_table.currentRow()
        if row < 0:
            QMessageBox.information(self, '提示', '请先在表格里选中一个账号')
            return None
        item = self.users_table.item(row, 0)
        return int(item.text()) if item is not None else None

    def _set_selected_status(self, status):
        target_id = self._selected_user_id()
        if target_id is None:
            return

        name_item = self.users_table.item(self.users_table.currentRow(), 1)
        name = name_item.text() if name_item is not None else f'#{target_id}'

        if status != 'approved':
            label = '禁用' if status == 'banned' else '置为待定'
            reply = QMessageBox.question(
                self, '确认', f'确定要把 {name}（#{target_id}）{label}？',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes:
                return

        ok, message = admin_controller.set_user_status(
            self.user_info.get('id'), target_id, status)
        if ok:
            self.status_label.setText(message)
            QMessageBox.information(self, '完成', message)
        else:
            QMessageBox.warning(self, '未执行', message)

        # 无论成功失败都刷新：失败时表格可能已经和库不一致
        self.reload_all()

    def logout(self):
        reply = QMessageBox.question(
            self, '确认退出', '确定要退出登录吗？',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            self.user_info = {}
            self.logout_signal.emit()
            self.close()
