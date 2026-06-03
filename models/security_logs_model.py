import sqlite3
from datetime import datetime
import os

# 获取当前脚本所在目录的上一级（即项目根目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 拼接数据库的绝对路径
DB_PATH = os.path.join(BASE_DIR, 'databases', 'face_system.db')

class SecurityLogModel:
    """系统安全日志数据模型层"""

    # 1. 新增插入一条操作日志
    @staticmethod
    def create_log(user_id, log_type, details):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO security_logs (user_id, log_type, details, create_time)
            VALUES (?, ?, ?, ?)
        ''', (user_id, log_type, details, datetime.now()))
        conn.commit()
        conn.close()
        return True

    # 2. 查询系统全部日志（按时间倒序）
    @staticmethod
    def get_all_logs():
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            SELECT * FROM security_logs ORDER BY create_time DESC
        ''')
        data = cur.fetchall()
        conn.close()
        return data

    # 3. 根据用户ID查询该用户所有操作日志
    @staticmethod
    def get_logs_by_user(user_id):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            SELECT * FROM security_logs WHERE user_id = ? ORDER BY create_time DESC
        ''', (user_id,))
        data = cur.fetchall()
        conn.close()
        return data