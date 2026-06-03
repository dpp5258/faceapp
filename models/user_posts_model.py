import sqlite3
from datetime import datetime
import os

# 获取当前脚本所在目录的上一级（即项目根目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 拼接数据库的绝对路径
DB_PATH = os.path.join(BASE_DIR, 'databases', 'face_system.db')

class UserPostModel:
    """用户发言/广场动态模型层（字段完全匹配）"""

    # 1. 创建帖子（用户发布）
    @staticmethod
    def create_post(user_id, content, image_path=None):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO user_posts
            (user_id, content, image_path, create_time, status)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, content, image_path, datetime.now(), "pending"))
        conn.commit()
        conn.close()
        return True

    # 2. 查询所有【已批准】的帖子（广场展示）
    @staticmethod
    def get_approved_posts():
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            SELECT * FROM user_posts
            WHERE status = 'approved'
            ORDER BY create_time DESC
        ''')
        data = cur.fetchall()
        conn.close()
        return data

    # 3. 查询所有【待审核】的帖子（管理员审核）
    @staticmethod
    def get_pending_posts():
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            SELECT * FROM user_posts
            WHERE status = 'pending'
            ORDER BY create_time DESC
        ''')
        data = cur.fetchall()
        conn.close()
        return data

    # 4. 管理员更新帖子状态（批准/驳回）
    @staticmethod
    def update_post_status(post_id, status):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            UPDATE user_posts
            SET status = ?
            WHERE id = ?
        ''', (status, post_id))
        conn.commit()
        conn.close()
        return True

    # 5. 用户修改自己的帖子（内容 + 图片）
    @staticmethod
    def update_post(post_id, content, image_path=None):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        # 修改内容和图片，并将状态重置为"待审核"
        cur.execute('''
            UPDATE user_posts
            SET content = ?, image_path = ?, status = 'pending'
            WHERE id = ?
        ''', (content, image_path, post_id))
        conn.commit()
        conn.close()
        return True

    # 6. 删除帖子
    @staticmethod
    def delete_post(post_id):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("DELETE FROM user_posts WHERE id = ?", (post_id,))
        conn.commit()
        conn.close()
        return True

    # 辅助：根据ID查询单条帖子
    @staticmethod
    def get_post_by_id(post_id):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT * FROM user_posts WHERE id = ?", (post_id,))
        res = cur.fetchone()
        conn.close()
        return res
    
    # 7. 根据用户ID查询该用户的所有帖子
    @staticmethod
    def get_posts_by_user(user_id):
        """
        查询指定用户的所有帖子（包括待审核和已批准）
        :param user_id: 用户ID
        :return: list - 帖子列表，按时间倒序
        """
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute('''
            SELECT * FROM user_posts
            WHERE user_id = ?
            ORDER BY create_time DESC
        ''', (user_id,))
        data = cur.fetchall()
        conn.close()
        return data
