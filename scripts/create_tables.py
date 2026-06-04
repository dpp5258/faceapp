"""数据库建表脚本 — scripts/create_tables.py (创建 face_system.db 及全部 5 张表)"""

import sqlite3
import os

# 确保数据库文件创建在项目根目录
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, 'databases', 'face_system.db')
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

# 连接/创建 face_system.db
conn = sqlite3.connect(DB_PATH)
# 开启外键约束生效
conn.execute("PRAGMA foreign_keys = ON")
cursor = conn.cursor()

# 1. 用户表 users
cursor.execute('''
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE CHECK(length(username) > 0 AND length(username) <= 6),
    password TEXT NOT NULL,
    phone TEXT,
    face_vector TEXT,
    role TEXT DEFAULT 'user',
    status TEXT DEFAULT 'pending',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP
)
''')

# 2. 人脸测评记录表 assessments
cursor.execute('''
CREATE TABLE IF NOT EXISTS assessments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    beauty_score REAL,
    skin_type TEXT,
    suggestion TEXT,
    image_path TEXT,
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id)
)
''')

# 3. 系统公告表 announcements
cursor.execute('''
CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP
)
''')

# 4. 安全日志表 security_logs
cursor.execute('''
CREATE TABLE IF NOT EXISTS security_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    log_type TEXT NOT NULL,
    details TEXT,
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id)
)
''')

# 5. 用户发帖表 user_posts（严格按你要求：user_id 必填）
cursor.execute('''
CREATE TABLE IF NOT EXISTS user_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    image_path TEXT,
    status TEXT DEFAULT 'pending',
    create_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id)
)
''')

conn.commit()
conn.close()
print("✅ face_system.db 数据库及所有数据表创建完成")