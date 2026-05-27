import sqlite3
from datetime import datetime
import os

# 获取当前脚本所在目录的上一级（即项目根目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 拼接数据库的绝对路径
DB_PATH = os.path.join(BASE_DIR, 'datebases', 'face_system.db')

class AnnouncementModel:
    """系统公告数据模型层"""

    # 1. 发布新增公告
    @staticmethod
    def create_announcement(title, content):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO announcements (title, content, create_time)
            VALUES (?, ?, ?)
        ''', (title, content, datetime.now()))
        conn.commit()
        conn.close()
        return True

    # 2. 查询所有公告 按发布时间倒序
    @staticmethod
    def get_all_announcements():
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            SELECT * FROM announcements ORDER BY create_time DESC
        ''')
        res = cur.fetchall()
        conn.close()
        return res

    # 3. 修改公告标题与内容
    @staticmethod
    def update_announcement(ann_id, new_title, new_content):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            UPDATE announcements SET title=?, content=? WHERE id=?
        ''', (new_title, new_content, ann_id))
        conn.commit()
        conn.close()
        return True

    # 4. 删除指定公告
    @staticmethod
    def delete_announcement(ann_id):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("DELETE FROM announcements WHERE id=?", (ann_id,))
        conn.commit()
        conn.close()
        return True

    # 辅助：根据id单查公告
    @staticmethod
    def get_announcement_by_id(ann_id):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT * FROM announcements WHERE id=?", (ann_id,))
        res = cur.fetchone()
        conn.close()
        return res