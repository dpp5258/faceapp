import sqlite3
from datetime import datetime
import os

# 获取当前脚本所在目录的上一级（即项目根目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 拼接数据库的绝对路径
DB_PATH = os.path.join(BASE_DIR, 'datebases', 'face_system.db')

class UserModel:

    # ==============================
    # 1. 创建用户（注册）
    # ==============================
    @staticmethod
    def create_user(username, password, phone=None, face_vector=None):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        try:
            cursor.execute('''
                INSERT INTO users (username, password, phone, face_vector, role, status, create_time)
                VALUES (?, ?, ?, ?, 'user', 'pending', ?)
            ''', (username, password, phone, face_vector, datetime.now()))
            conn.commit()
        except sqlite3.IntegrityError:
            return False  # 用户名重复
        finally:
            conn.close()
        return True

    # ==============================
    # 2. 根据用户名查询用户（全部信息）
    # ==============================
    @staticmethod
    def get_user_by_username(username):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        conn.close()
        return user

    # ==============================
    # 3. 根据用户名查询密码（验证登录）
    # ==============================
    @staticmethod
    def get_password_by_username(username):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT password FROM users WHERE username = ?", (username,))
        res = cursor.fetchone()
        conn.close()
        return res[0] if res else None

    # ==============================
    # 4. 查询用户角色（admin / user）
    # ==============================
    @staticmethod
    def get_role_by_username(username):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT role FROM users WHERE username = ?", (username,))
        res = cursor.fetchone()
        conn.close()
        return res[0] if res else None

    # ==============================
    # 5. 更新昵称（你表中写的：昵称）
    # ==============================
    @staticmethod
    def update_username(old_username, new_username):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET username = ? WHERE username = ?", (new_username, old_username))
        conn.commit()
        conn.close()
        return True

    # ==============================
    # 6. 更新头像（本地路径）
    # ==============================
    @staticmethod
    def update_avatar(user_id, avatar_path):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET avatar = ? WHERE id = ?", (avatar_path, user_id))
        conn.commit()
        conn.close()
        return True

    # ==============================
    # 7. 更新密码
    # ==============================
    @staticmethod
    def update_password(user_id, new_password):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET password = ? WHERE id = ?", (new_password, user_id))
        conn.commit()
        conn.close()
        return True

    # ==============================
    # 8. 更新手机号
    # ==============================
    @staticmethod
    def update_phone(user_id, new_phone):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET phone = ? WHERE id = ?", (new_phone, user_id))
        conn.commit()
        conn.close()
        return True

    # ==============================
    # 9. 更新人脸特征向量
    # ==============================
    @staticmethod
    def update_face_vector(user_id, face_vector):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET face_vector = ? WHERE id = ?", (face_vector, user_id))
        conn.commit()
        conn.close()
        return True

    # ==============================
    # 10. 删除用户（管理员封禁）
    # ==============================
    @staticmethod
    def delete_user(user_id):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        conn.close()
        return True


    # 获取用户手机号
    @staticmethod
    def get_user_phone(user_id):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT phone FROM users WHERE id=?", (user_id,))
        res = cur.fetchone()
        conn.close()
        return res[0] if res else None

    # 获取用户人脸特征向量
    @staticmethod
    def get_user_face_vector(user_id):
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT face_vector FROM users WHERE id=?", (user_id,))
        res = cur.fetchone()
        conn.close()
        return res[0] if res else None

    # ==============================
    # 辅助：根据ID查用户
    # ==============================
    @staticmethod
    def get_user_by_id(user_id):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        user = cursor.fetchone()
        conn.close()
        return user

    # ==============================
    # 11. 更新用户状态
    # ==============================
    @staticmethod
    def update_user_status(user_id, new_status):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET status = ? WHERE id = ?", (new_status, user_id))
        conn.commit()
        conn.close()
        return True

    # ==============================
    # 12. 根据状态查询用户
    # ==============================
    @staticmethod
    def get_users_by_status(status):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE status = ? ORDER BY create_time DESC", (status,))
        users = cursor.fetchall()
        conn.close()
        return users

    # ==============================
    # 13. 获取所有用户（管理员功能）
    # ==============================
    @staticmethod
    def get_all_users():
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users ORDER BY create_time DESC")
        users = cursor.fetchall()
        conn.close()
        return users

    # ==============================
    # 14. 批准用户注册
    # ==============================
    @staticmethod
    def approve_user(user_id):
        return UserModel.update_user_status(user_id, 'approved')

    # ==============================
    # 15. 拒绝用户注册
    # ==============================
    @staticmethod
    def reject_user(user_id):
        return UserModel.update_user_status(user_id, 'rejected')

    # ==============================
    # 16. 封禁用户
    # ==============================
    @staticmethod
    def ban_user(user_id):
        return UserModel.update_user_status(user_id, 'banned')

    # ==============================
    # 17. 解封用户
    # ==============================
    @staticmethod
    def unban_user(user_id):
        return UserModel.update_user_status(user_id, 'approved')

    # ==============================
    # 18. 按ID更新用户名
    # ==============================
    @staticmethod
    def update_username_by_id(user_id, new_username):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        try:
            cursor.execute("UPDATE users SET username = ? WHERE id = ?", (new_username, user_id))
            conn.commit()
            return True
        except Exception as e:
            print(f"[ERROR] 更新用户名失败: {e}")
            return False
        finally:
            conn.close()

    # ==============================
    # 11. 更新用户状态
    # ==============================
    @staticmethod
    def update_user_status(user_id, new_status):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET status = ? WHERE id = ?", (new_status, user_id))
        conn.commit()
        conn.close()
        return True

    # ==============================
    # 12. 根据状态查询用户
    # ==============================
    @staticmethod
    def get_users_by_status(status):
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE status = ? ORDER BY create_time DESC", (status,))
        users = cursor.fetchall()
        conn.close()
        return users

    # ==============================
    # 13. 获取所有用户（管理员功能）
    # ==============================
    @staticmethod
    def get_all_users():
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users ORDER BY create_time DESC")
        users = cursor.fetchall()
        conn.close()
        return users

    # ==============================
    # 14. 批准用户注册
    # ==============================
    @staticmethod
    def approve_user(user_id):
        return UserModel.update_user_status(user_id, 'approved')

    # ==============================
    # 15. 拒绝用户注册
    # ==============================
    @staticmethod
    def reject_user(user_id):
        return UserModel.update_user_status(user_id, 'rejected')

    # ==============================
    # 16. 封禁用户
    # ==============================
    @staticmethod
    def ban_user(user_id):
        return UserModel.update_user_status(user_id, 'banned')

    # ==============================
    # 17. 解封用户
    # ==============================
    @staticmethod
    def unban_user(user_id):
        return UserModel.update_user_status(user_id, 'approved')