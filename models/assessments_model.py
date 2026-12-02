"""人脸测评记录数据模型层 — models/assessments_model.py

P2 改造：统一走 `models.db`（WAL / busy_timeout / 短事务），并返回 `sqlite3.Row`。

为什么返回 Row 而不是 tuple：老代码用 `SELECT *` + 位置索引读取
（`record[2]`=颜值分、`record[3]`=肤质、`record[6]`=时间），一旦列顺序变化就串位。
Row 同时支持 `row[2]` 与 `row['beauty_score']`，是**加列也不容易炸**的折中：
老代码不用改，新代码可以用名字读。
"""

from __future__ import annotations

import json
from datetime import datetime

from models import db

# 显式列顺序（= v1 建表 + 迁移追加的顺序），保证 SELECT 结果位置稳定
COLUMNS = (
    'id', 'user_id', 'beauty_score', 'skin_type', 'suggestion', 'image_path',
    'create_time', 'skin_score', 'acne_score', 'pore_score', 'redness_score',
    'uniform_score', 'region_metrics', 'capture_source', 'algorithm_version',
    'quality_flag', 'image_width', 'image_height', 'analysis_edge', 'is_demo',
    'data_status',
)
_SELECT = ', '.join(COLUMNS)


class AssessmentModel:
    """人脸测评记录数据模型层"""

    @staticmethod
    def create_assessment(user_id, beauty_score, skin_type=None, suggestion=None,
                          image_path=None):
        """插入一条测评记录（兼容旧调用；新代码请用 services.assessment_service.commit_record）"""
        return db.execute('''
            INSERT INTO assessments
            (user_id, beauty_score, skin_score, skin_type, suggestion, image_path, create_time)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (user_id, beauty_score, beauty_score, skin_type, suggestion, image_path,
              datetime.now()))

    @staticmethod
    def get_all_assessments_by_user(user_id):
        return db.query(
            f'SELECT {_SELECT} FROM assessments WHERE user_id = ? '
            'ORDER BY create_time DESC, id DESC', (user_id,))

    @staticmethod
    def get_assessment_detail_by_id(assess_id):
        return db.query_one(
            f'SELECT {_SELECT} FROM assessments WHERE id = ?', (assess_id,))

    @staticmethod
    def get_latest_assessment_by_user(user_id):
        """该用户最新一条（返回 Row，可同时按位置/名字访问）。"""
        return db.query_one(
            f'SELECT {_SELECT} FROM assessments WHERE user_id = ? '
            'ORDER BY create_time DESC, id DESC LIMIT 1', (user_id,))

    # ── P2 新增：AI 文本后补（桌面端先存 CV，再补 AI）──
    @staticmethod
    def update_ai_content(record_id, skin_type=None, suggestion=None):
        db.execute('''
            UPDATE assessments SET skin_type = ?, suggestion = ? WHERE id = ?
        ''', (skin_type, suggestion, record_id))
        return True

    # ── P5-3 新增：AI 链路状态标记 ──
    @staticmethod
    def update_data_status(record_id, status):
        """只改数据运维状态，**不碰任何 CV 指标**。

        AI 失败绝不能污染检测数据：acne_score 等字段一个都不许动，
        否则一次模型超时就会让用户的趋势出现断点。
        """
        db.execute('UPDATE assessments SET data_status = ? WHERE id = ?',
                   (status, record_id))
        return True

    @staticmethod
    def parse_regions(record):
        """把 region_metrics JSON 解析出来（失败返回 None）。"""
        if record is None:
            return None
        raw = record['region_metrics'] if 'region_metrics' in record.keys() else None
        try:
            return json.loads(raw) if raw else None
        except (json.JSONDecodeError, TypeError):
            return None
