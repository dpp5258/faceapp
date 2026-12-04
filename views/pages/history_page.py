"""历史记录页 — views/pages/history_page.py

P5-9：把「翻自己的记录」这件事补回桌面端。

P5-5 裁剪时连原来的 `history_page.py`（261 行）一起删掉了，当时的判断是
"追踪与展示的主战场是手机端"。实际用起来这里留了个洞：普通用户在电脑上做完
检测，界面上只剩主页那一条「上次测评结果」，想找三天前那张对比一下就得掏手机。

本页只做三件事，全部**只读**：

    1. 分页列表      时间 / 综合分 / 四指标 / 质量 / 来源
    2. 选中一条看详情 四区域得分 + 拍摄口径 + AI 建议 + 原图预览
    3. 翻页与刷新

刻意不做：

  · **趋势曲线** —— 口径分组、点数不足的解释已经在
    `services/history_service.trend_report()` 里算好了，但画图留给手机端，
    电脑端只出数字。真要在这里画，等于把口径逻辑复制一份。
  · **删除记录** —— 服务层有 `delete_assessment()`，但删除不可逆，
    界面上先不给入口。
  · **任何 SQL** —— 一律走 `services/history_service.py`，本文件不碰数据库。
"""

from __future__ import annotations

import os

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTextEdit,
    QVBoxLayout, QWidget,
)

from services import history_service
from ..styles.style_manager import apply_global_style

# 项目根目录（`uploads/...` 这类相对路径以它为基准）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PAGE_SIZE = 20

# 区域展示顺序固定成"额头→右颊→左颊→下巴"，
# 与 `features/skin_analysis/config.py: REGION_WEIGHTS` 的键保持一致。
REGION_ORDER = ('forehead', 'right_cheek', 'left_cheek', 'chin')

QUALITY_TEXT = {
    'ok': '正常',
    'partial': '部分有效',
    'bad': '不合格',
}

SOURCE_TEXT = {'pc': '电脑', 'mobile': '手机'}


def _fmt(value, digits=1, dash='—'):
    """分数字段统一格式化；None/异常一律显示破折号，不抛异常。"""
    try:
        return f'{float(value):.{digits}f}'
    except (TypeError, ValueError):
        return dash


def _make_table(headers) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    header = table.horizontalHeader()
    for i in range(len(headers)):
        header.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch
                                    if i == 0 else QHeaderView.ResizeMode.ResizeToContents)
    return table


class HistoryPage(QWidget):
    """普通用户的记录列表 + 详情。只读。"""

    def __init__(self, user_info=None):
        super().__init__()
        self.user_info = user_info or {}
        self.user_id = self.user_info.get('id')

        self.page = 1
        self.size = PAGE_SIZE
        self.total = 0
        self._current_record_id = None

        apply_global_style(self)
        self._build_ui()
        self.reload()

    # ---------------------------------------------------------------- 构建

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(10)

        # ── 顶部：标题 + 统计 + 刷新 ──
        top = QHBoxLayout()
        title = QLabel('📜 我的记录')
        title.setStyleSheet('font-size: 18px; font-weight: bold; color: #B89BFF;')
        top.addWidget(title)

        self.lbl_total = QLabel('')
        self.lbl_total.setStyleSheet('color: #888;')
        top.addWidget(self.lbl_total)
        top.addStretch()

        self.btn_refresh = QPushButton('🔄 刷新')
        self.btn_refresh.clicked.connect(self.reload)
        top.addWidget(self.btn_refresh)
        root.addLayout(top)

        # ── 主体：左列表 + 右详情 ──
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # 左：记录表 + 翻页
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(6)

        self.table = _make_table(['时间', '综合分', '痘痘', '毛孔', '泛红', '均匀', '来源'])
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        left_layout.addWidget(self.table, 1)

        pager = QHBoxLayout()
        self.btn_prev = QPushButton('上一页')
        self.btn_prev.clicked.connect(lambda: self._turn_page(-1))
        self.lbl_page = QLabel('第 1 / 1 页')
        self.lbl_page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_page.setStyleSheet('color: #888;')
        self.btn_next = QPushButton('下一页')
        self.btn_next.clicked.connect(lambda: self._turn_page(1))
        pager.addWidget(self.btn_prev)
        pager.addWidget(self.lbl_page, 1)
        pager.addWidget(self.btn_next)
        left_layout.addLayout(pager)

        splitter.addWidget(left)

        # 右：详情
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        self.lbl_detail_title = QLabel('选一条记录看详情')
        self.lbl_detail_title.setStyleSheet('font-weight: bold; color: #B89BFF;')
        right_layout.addWidget(self.lbl_detail_title)

        self.lbl_meta = QLabel('')
        self.lbl_meta.setStyleSheet('color: #888; font-size: 12px;')
        self.lbl_meta.setWordWrap(True)
        right_layout.addWidget(self.lbl_meta)

        # 原图预览
        self.lbl_image = QLabel('（无原图）')
        self.lbl_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_image.setMinimumHeight(150)
        self.lbl_image.setMaximumHeight(200)
        self.lbl_image.setStyleSheet(
            'border: 1px dashed #444; border-radius: 6px; color: #666;')
        right_layout.addWidget(self.lbl_image)

        # 四区域得分
        region_box = QGroupBox('区域得分')
        region_layout = QVBoxLayout(region_box)
        region_layout.setContentsMargins(8, 8, 8, 8)
        self.region_table = _make_table(['区域', '综合', '痘痘', '毛孔', '泛红', '均匀'])
        self.region_table.setMinimumHeight(150)
        region_layout.addWidget(self.region_table)
        right_layout.addWidget(region_box)

        # AI 建议
        suggest_box = QGroupBox('护肤建议')
        suggest_layout = QVBoxLayout(suggest_box)
        suggest_layout.setContentsMargins(8, 8, 8, 8)
        self.txt_suggestion = QTextEdit()
        self.txt_suggestion.setReadOnly(True)
        self.txt_suggestion.setMinimumHeight(120)
        suggest_layout.addWidget(self.txt_suggestion)
        right_layout.addWidget(suggest_box, 1)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 5)
        splitter.setSizes([420, 520])
        root.addWidget(splitter, 1)

    # ---------------------------------------------------------------- 数据

    def reload(self):
        """重新拉当前页（外部改了数据、或刚做完一次检测后调用）。"""
        self._load_page(self.page)

    def _load_page(self, page: int):
        if not self.user_id:
            self.table.setRowCount(0)
            self.lbl_total.setText('未登录')
            self.lbl_page.setText('第 1 / 1 页')
            self._set_buttons(False, False)
            self._clear_detail('请先登录')
            return

        page = max(1, int(page))
        try:
            result = history_service.list_assessments(self.user_id, page=page, size=self.size)
        except Exception as e:                                  # noqa: BLE001
            # 读失败不能让整页崩掉：给出可读提示，表格留空
            self.table.setRowCount(0)
            self.lbl_total.setText('')
            self.lbl_page.setText('第 1 / 1 页')
            self._set_buttons(False, False)
            self._clear_detail(f'读取记录失败：{e}')
            return

        self.page = result.get('page', page)
        self.total = result.get('total', 0)
        items = result.get('items', [])
        pages = max(1, (self.total + self.size - 1) // self.size)

        self._fill_rows(items)
        self.lbl_total.setText(f'共 {self.total} 条')
        self.lbl_page.setText(f'第 {self.page} / {pages} 页')
        self._set_buttons(self.page > 1, self.page < pages)

        if items:
            self.table.selectRow(0)
            self._show_detail(items[0]['id'])
        else:
            self._clear_detail('还没有记录 —— 去「主页」拍一张试试')

    def _fill_rows(self, items):
        self.table.setRowCount(0)
        self.table.setRowCount(len(items))
        for r, row in enumerate(items):
            cells = [
                str(row.get('create_time') or ''),
                _fmt(row.get('skin_score')),
                _fmt(row.get('acne_score')),
                _fmt(row.get('pore_score')),
                _fmt(row.get('redness_score')),
                _fmt(row.get('uniform_score')),
                SOURCE_TEXT.get(str(row.get('capture_source') or ''), row.get('capture_source') or '—'),
            ]
            for c, value in enumerate(cells):
                item = QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                if c == 0:
                    # 记录 id 挂在第一列，翻页/刷新后仍能取回
                    item.setData(Qt.ItemDataRole.UserRole, row.get('id'))
                self.table.setItem(r, c, item)

    def _on_selection_changed(self):
        items = self.table.selectedItems()
        if not items:
            return
        record_id = self.table.item(items[0].row(), 0).data(Qt.ItemDataRole.UserRole)
        if record_id is None:
            return
        if record_id == self._current_record_id:
            return
        self._show_detail(record_id)

    def _turn_page(self, delta: int):
        target = self.page + delta
        pages = max(1, (self.total + self.size - 1) // self.size)
        if 1 <= target <= pages:
            self._load_page(target)

    def _set_buttons(self, prev_on: bool, next_on: bool):
        self.btn_prev.setEnabled(bool(prev_on))
        self.btn_next.setEnabled(bool(next_on))

    # ---------------------------------------------------------------- 详情

    def _clear_detail(self, hint: str):
        self._current_record_id = None
        self.lbl_detail_title.setText('选一条记录看详情')
        self.lbl_meta.setText(hint)
        self._set_image(None)
        self.region_table.setRowCount(0)
        self.txt_suggestion.setPlainText('')

    def _show_detail(self, record_id):
        if not self.user_id:
            return
        try:
            record = history_service.get_assessment_owned(record_id, self.user_id)
        except Exception as e:                                  # noqa: BLE001
            self._clear_detail(f'读取详情失败：{e}')
            return

        if record is None:
            self._clear_detail('这条记录不存在或不属于你')
            return

        self._current_record_id = record_id
        self.lbl_detail_title.setText(f'记录 #{record_id}')
        self.lbl_meta.setText(self._meta_text(record))
        self._set_image(record.get('image_path'))
        self._fill_regions(record.get('region_metrics'))
        self._set_suggestion(record.get('suggestion'), record.get('skin_type'))

    @staticmethod
    def _meta_text(record) -> str:
        parts = [
            f"时间 {record.get('create_time') or '—'}",
            f"综合分 {_fmt(record.get('skin_score'))}",
            f"质量 {QUALITY_TEXT.get(str(record.get('quality_flag') or ''), record.get('quality_flag') or '—')}",
            f"来源 {SOURCE_TEXT.get(str(record.get('capture_source') or ''), record.get('capture_source') or '—')}",
        ]
        edge = record.get('analysis_edge')
        frames = record.get('frame_count')
        parts.append(
            f"口径 算法 {record.get('algorithm_version') or '—'} · "
            f"分析长边 {edge if edge is not None else '—'} · "
            f"{frames if frames is not None else 1} 帧")
        if record.get('data_status') and record.get('data_status') != 'ok':
            parts.append(f"⚠️ 数据状态 {record['data_status']}")
        return '　|　'.join(parts)

    def _fill_regions(self, region_metrics):
        self.region_table.setRowCount(0)
        if not isinstance(region_metrics, dict):
            self.region_table.setRowCount(1)
            self.region_table.setItem(0, 0, QTableWidgetItem('（无区域数据）'))
            return

        rows = []
        for key in REGION_ORDER:
            cell = region_metrics.get(key)
            if not isinstance(cell, dict):
                continue
            rows.append(cell)
        # 兼容旧数据里可能出现的未知区域键（不丢信息，排在最后）
        for key, cell in region_metrics.items():
            if key not in REGION_ORDER and isinstance(cell, dict):
                rows.append(cell)

        self.region_table.setRowCount(len(rows))
        for r, cell in enumerate(rows):
            name = cell.get('name_cn') or '区域'
            if cell.get('valid') is False:
                values = [f'{name}（无效）', '—', '—', '—', '—', '—']
            else:
                values = [
                    name,
                    _fmt(cell.get('total_score')),
                    _fmt(cell.get('acne_score')),
                    _fmt(cell.get('pore_score')),
                    _fmt(cell.get('red_score')),
                    _fmt(cell.get('even_score')),
                ]
            for c, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                self.region_table.setItem(r, c, item)

    def _set_suggestion(self, suggestion, skin_type):
        text = (suggestion or '').strip()
        head = (skin_type or '').strip()
        if head:
            text = f'【肤质判断】{head}\n\n{text}' if text else f'【肤质判断】{head}'
        if not text:
            text = '（这条记录没有生成护肤建议）'
        try:
            self.txt_suggestion.setMarkdown(text)
        except Exception:                                       # noqa: BLE001
            self.txt_suggestion.setPlainText(text)

    def _set_image(self, image_path):
        if not image_path:
            self._empty_image('（无原图）')
            return
        path = str(image_path)
        if not os.path.isabs(path):
            path = os.path.join(BASE_DIR, path.replace('\\', os.sep).replace('/', os.sep))
        if not os.path.exists(path):
            self._empty_image('（原图已不在磁盘上）')
            return
        pix = QPixmap(path)
        if pix.isNull():
            self._empty_image('（原图无法解码）')
            return
        self.lbl_image.setPixmap(pix.scaled(
            self.lbl_image.width() or 360, self.lbl_image.maximumHeight(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))
        self.lbl_image.setStyleSheet('border: 1px solid #444; border-radius: 6px;')

    def _empty_image(self, text):
        self.lbl_image.clear()
        self.lbl_image.setText(text)
        self.lbl_image.setStyleSheet(
            'border: 1px dashed #444; border-radius: 6px; color: #666;')
