"""数据库迁移脚本 — scripts/migrate.py (创建默认管理员账号)"""

import sqlite3
from datetime import datetime
import os

# 确保操作项目根目录的数据库
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, 'databases', 'face_system.db')


def create_first_admin():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 插入管理员：用户名dpp，密码dpp5258，电话19968480938，角色admin
    cursor.execute('''
        INSERT OR IGNORE INTO users (username, password, phone, face_vector, role, status, create_time)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (
        'dpp',
        'dpp5258',
        '19968480938',
        '',          # 面部特征为空
        'admin',     # 管理员角色
        'pending',
        datetime.now()
    ))

    conn.commit()
    conn.close()
    print("✅ 管理员账号创建成功：用户名 dpp，密码 dpp5258")

if __name__ == '__main__':
    create_first_admin()