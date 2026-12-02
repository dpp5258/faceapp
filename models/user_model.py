"""用户数据访问 — models/user_model.py

只保留**仍被调用**的 4 个方法：

    get_user_by_id            ← user_controller（取资料 / 改用户名 / 改手机号）
    get_user_by_username      ← user_controller（查重名）
    update_username_by_id     ← user_controller
    update_phone              ← user_controller

P5-7 清理时删掉的 15 个方法（均无外部调用，且部分带着隐患）：

| 方法 | 为什么删 |
|---|---|
| `create_user` / `get_password_by_username` / `get_role_by_username` | 账号创建与校验已统一到 `services/auth_service`（register/login） |
| `update_username`（按旧名） | 与 `update_username_by_id` 重复，且用户名变更会漏改日志主键 |
| `update_password` | 明文写库。改密已统一走 `auth_service.change_password`（PBKDF2 + token_version） |
| `update_avatar` | **写了一列 `avatar`，而 `users` 表根本没有这一列**，一调用就 `no such column` |
| `delete_user` | `security_logs.user_id` 的外键是 `ON DELETE NO ACTION`，有审计日志的用户删不掉；管理端因此只做「禁用」不做「删除」 |
| `update_user_status` / `approve_user` / `reject_user` / `ban_user` / `unban_user` | 审核流已裁掉；状态变更由 `Controllers/admin_controller.set_user_status` 统一处理（含三道保护 + 审计） |
| `get_all_users` / `get_users_by_status` / `get_user_phone` | 管理端改用 `models.db.query()` 拿 dict，不再用 `SELECT *` 裸元组 |

⚠️ 返回的仍是 **`SELECT *` 元组**，调用方按**位置**取值（`user[2]`=password、
`user[4]`=face_vector、`user[5]`=role）。所以 **不要删 `users.face_vector` 列** ——
删了整条元组会前移一位，`role` 会被当成 `status` 读。
新代码请走 `models.db.query()` 拿 dict，别再增加按位置取值的调用方。
"""

import os
import sqlite3

# 获取当前脚本所在目录的上一级（即项目根目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 拼接数据库的绝对路径
DB_PATH = os.path.join(BASE_DIR, 'databases', 'face_system.db')


class UserModel:

    # ==============================
    # 1. 根据ID查询用户（`SELECT *` 元组，调用方按下标取）
    # ==============================
    @staticmethod
    def get_user_by_id(user_id):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            return cursor.fetchone()
        finally:
            conn.close()

    # ==============================
    # 2. 根据用户名查询用户（改名前查重）
    # ==============================
    @staticmethod
    def get_user_by_username(username):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
            return cursor.fetchone()
        finally:
            conn.close()

    # ==============================
    # 3. 按ID更新用户名
    # ==============================
    @staticmethod
    def update_username_by_id(user_id, new_username):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        try:
            cursor.execute("UPDATE users SET username = ? WHERE id = ?",
                           (new_username, user_id))
            conn.commit()
            return True
        except Exception as e:                                # noqa: BLE001
            print(f"[ERROR] 更新用户名失败: {e}")
            return False
        finally:
            conn.close()

    # ==============================
    # 4. 更新手机号
    # ==============================
    @staticmethod
    def update_phone(user_id, new_phone):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        try:
            cursor.execute("UPDATE users SET phone = ? WHERE id = ?",
                           (new_phone, user_id))
            conn.commit()
            return True
        finally:
            conn.close()
