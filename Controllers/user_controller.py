"""用户控制器 (User Controller) — Controllers/user_controller.py

P5-5 裁剪后**只保留仍被界面调用的 5 个方法**：

    get_user_info      ← profile_page / edit_profile_dialog
    update_username    ← edit_profile_dialog
    update_phone       ← edit_profile_dialog
    update_password    ← change_password_dialog
    update_avatar      ← 个人页头像

原文 551 行里有：
  · 8 个管理端方法（approve/reject/ban/unban/delete/update_status/get_all/
    get_users_by_status）—— 对应管理/审核界面已删除，且这 8 个函数在原文件里
    **每一个都定义了两遍**（约 148 行纯死代码）
  · `update_face_vector` —— 面部匹配功能已裁掉

⚠️ 字段仍按**位置**取用（user[0..7]）。这是因为 `models.user_model.get_user_by_id`
返回的是 `SELECT *` 的元组。**不要删 users.face_vector 列**，否则整条元组前移，
role 会被当成 status 读。
"""

import sys
import os

# 将项目根目录添加到路径，确保能导入 models
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.user_model import UserModel
from models.security_logs_model import SecurityLogModel


class UserController:

    @staticmethod
    def get_user_info(user_id):
        """
        获取用户详细信息
        :param user_id: 用户ID
        :return: dict - 用户信息字典，如果不存在返回None
        """
        user = UserModel.get_user_by_id(user_id)

        if user:
            # user 结构: (id, username, password, phone, face_vector, role, status, create_time)
            return {
                'id': user[0],
                'username': user[1],
                'password': user[2],  # 注意：实际使用时不应直接暴露密码
                'phone': user[3],
                'face_vector': user[4],   # 已不再写入，保留仅为让上面的下标不位移
                'role': user[5],
                'status': user[6],
                'create_time': user[7]
            }
        return None

    @staticmethod
    def update_username(user_id, new_username, operator_id=None):
        """
        更新用户名/昵称
        :param user_id: 用户ID
        :param new_username: 新用户名
        :param operator_id: 操作者ID（用于日志记录，默认为被修改用户自己）
        :return: (bool, str) - 是否成功, 提示信息
        """
        if not new_username or len(new_username) < 2:
            return False, "用户名至少需要2个字符"

        if len(new_username) > 20:
            return False, "用户名不能超过20个字符"

        try:
            old_user = UserModel.get_user_by_id(user_id)
            if not old_user:
                return False, "用户不存在"

            old_username = old_user[1]

            existing_user = UserModel.get_user_by_username(new_username)
            if existing_user and existing_user[0] != user_id:  # 排除当前用户自己
                return False, "用户名已被占用"

            success = UserModel.update_username_by_id(user_id, new_username)

            if success:
                op_id = operator_id if operator_id else user_id
                SecurityLogModel.create_log(
                    op_id,
                    'update_username',
                    f'修改用户 {user_id} 的用户名: {old_username} -> {new_username}'
                )
                return True, "用户名修改成功"
            return False, "用户名修改失败"
        except Exception as e:
            return False, f"修改失败: {str(e)}"

    @staticmethod
    def update_phone(user_id, new_phone, operator_id=None):
        """
        更新手机号
        :param user_id: 用户ID
        :param new_phone: 新手机号
        :param operator_id: 操作者ID（用于日志记录，默认为被修改用户自己）
        :return: (bool, str) - 是否成功, 提示信息
        """
        if new_phone and len(new_phone) != 11:
            return False, "手机号格式不正确"

        try:
            success = UserModel.update_phone(user_id, new_phone)

            if success:
                op_id = operator_id if operator_id else user_id
                phone_display = new_phone if new_phone else "空"
                SecurityLogModel.create_log(
                    op_id,
                    'update_phone',
                    f'修改用户 {user_id} 的手机号: {phone_display}'
                )
                return True, "手机号更新成功"
            return False, "手机号更新失败"
        except Exception as e:
            return False, f"更新失败: {str(e)}"

    @staticmethod
    def update_password(user_id, old_password, new_password):
        """
        修改密码
        :param user_id: 用户ID
        :param old_password: 旧密码
        :param new_password: 新密码
        :return: (bool, str) - 是否成功, 提示信息
        """
        if not old_password or not new_password:
            return False, "密码不能为空"

        if len(new_password) < 6:
            return False, "新密码至少需要6个字符"

        try:
            user = UserModel.get_user_by_id(user_id)
            if not user:
                return False, "用户不存在"

            if user[2] != old_password:  # user[2] 是 password
                return False, "旧密码错误"

            success = UserModel.update_password(user_id, new_password)

            if success:
                SecurityLogModel.create_log(user_id, 'change_password', '修改密码')
                return True, "密码修改成功"
            return False, "密码修改失败"
        except Exception as e:
            return False, f"修改失败: {str(e)}"

    @staticmethod
    def update_avatar(user_id, avatar_path):
        """
        更新头像
        :param user_id: 用户ID
        :param avatar_path: 头像路径
        :return: (bool, str) - 是否成功, 提示信息
        """
        if not avatar_path:
            return False, "请选择头像图片"

        try:
            success = UserModel.update_avatar(user_id, avatar_path)

            if success:
                SecurityLogModel.create_log(
                    user_id,
                    'update_avatar',
                    f'更新头像: {avatar_path}'
                )
                return True, "头像更新成功"
            return False, "头像更新失败"
        except Exception as e:
            return False, f"更新失败: {str(e)}"
