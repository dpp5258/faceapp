import sqlite3
from datetime import datetime
import os

# 获取当前脚本所在目录的上一级（即项目根目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 拼接数据库的绝对路径
DB_PATH = os.path.join(BASE_DIR, 'databases', 'face_system.db')

class AssessmentModel:
    """人脸测评记录数据模型层"""

    # 1. 创建新增测评记录
    @staticmethod
    def create_assessment(user_id, beauty_score, skin_type, suggestion, image_path):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO assessments
            (user_id, beauty_score, skin_type, suggestion, image_path, create_time)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (user_id, beauty_score, skin_type, suggestion, image_path, datetime.now()))
        conn.commit()
        conn.close()
        return True

    # 2. 根据用户ID查询该用户所有测评记录
    @staticmethod
    def get_all_assessments_by_user(user_id):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            SELECT * FROM assessments WHERE user_id = ? ORDER BY create_time DESC
        ''', (user_id,))
        data = cur.fetchall()
        conn.close()
        return data

    # 3. 根据测评id查询单条测评详情
    @staticmethod
    def get_assessment_detail_by_id(assess_id):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            SELECT * FROM assessments WHERE id = ?
        ''', (assess_id,))
        data = cur.fetchone()
        conn.close()
        return data

    # 4. 获取用户最新一条测评记录
    @staticmethod
    def get_latest_assessment_by_user(user_id):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            SELECT * FROM assessments
            WHERE user_id = ?
            ORDER BY create_time DESC
            LIMIT 1
        ''', (user_id,))
        data = cur.fetchone()
        conn.close()
        return data  # 返回 None 表示该用户尚无测评记录