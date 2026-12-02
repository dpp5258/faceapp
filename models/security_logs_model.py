"""安全审计日志 — models/security_logs_model.py

`security_logs` 这张表在 P5-5 裁剪时**特意保留**：它记录改密、换手机号、
改用户名、登录、以及管理端动作，是独立于已删功能的安全审计需求。

P5-7 清理时删掉了 `get_all_logs()` / `get_logs_by_user()`：
管理端的「安全日志」页签改用 `Controllers/admin_controller.list_security_logs()`
（`models.db.query()` + 关联用户名 + 上限），不再需要这两个返回裸元组的方法。

⚠️ 本文件仍自带一份 `sqlite3.connect(DB_PATH)`，不跟随 `models.db.DB_PATH`。
在测试里 monkeypatch 临时库时，通过本模块写入会落到**真实库**。
写新代码请用 `models.db.execute()`（`admin_controller` 已改为这样做）。
"""

import os
import sqlite3
from datetime import datetime

# 获取当前脚本所在目录的上一级（即项目根目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 拼接数据库的绝对路径
DB_PATH = os.path.join(BASE_DIR, 'databases', 'face_system.db')


class SecurityLogModel:
    """系统安全日志数据模型层"""

    @staticmethod
    def create_log(user_id, log_type, details):
        """新增一条操作日志。"""
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        try:
            cur.execute('''
                INSERT INTO security_logs (user_id, log_type, details, create_time)
                VALUES (?, ?, ?, ?)
            ''', (user_id, log_type, details, datetime.now()))
            conn.commit()
            return True
        finally:
            conn.close()
