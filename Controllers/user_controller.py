"""
用户控制器 (User Controller)
负责处理用户信息管理、资料修改等业务逻辑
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
                'face_vector': user[4],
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
            # 获取旧用户名
            old_user = UserModel.get_user_by_id(user_id)
            if not old_user:
                return False, "用户不存在"
            
            old_username = old_user[1]
            
            # 检查用户名是否已存在
            existing_user = UserModel.get_user_by_username(new_username)
            if existing_user and existing_user[0] != user_id:  # 排除当前用户自己
                return False, "用户名已被占用"
            
            # 更新用户名（按ID更新）
            success = UserModel.update_username_by_id(user_id, new_username)
            
            if success:
                # 记录安全日志
                op_id = operator_id if operator_id else user_id  # 如果没有指定操作者ID，则默认为用户自己
                SecurityLogModel.create_log(
                    op_id,
                    'update_username',
                    f'修改用户 {user_id} 的用户名: {old_username} -> {new_username}'
                )
                return True, "用户名修改成功"
            else:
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
                # 记录安全日志
                op_id = operator_id if operator_id else user_id  # 如果没有指定操作者ID，则默认为用户自己
                phone_display = new_phone if new_phone else "空"
                SecurityLogModel.create_log(
                    op_id,
                    'update_phone',
                    f'修改用户 {user_id} 的手机号: {phone_display}'
                )
                return True, "手机号更新成功"
            else:
                return False, "手机号更新失败"
        except Exception as e:
            return False, f"更新失败: {str(e)}"

    @staticmethod
    def update_user_status(user_id, new_status, admin_id=None):
        """
        更新用户状态
        :param user_id: 用户ID
        :param new_status: 新状态 ('pending', 'approved', 'banned', 'rejected')
        :param admin_id: 管理员ID（用于日志记录）
        :return: (bool, str) - 是否成功, 提示信息
        """
        valid_statuses = ['pending', 'approved', 'banned', 'rejected']
        if new_status not in valid_statuses:
            return False, f"无效的状态值: {new_status}"
        
        try:
            success = UserModel.update_user_status(user_id, new_status)
            
            if success:
                # 记录安全日志
                if admin_id:
                    SecurityLogModel.create_log(
                        admin_id,
                        'update_user_status',
                        f'更新用户 {user_id} 状态为 {new_status}'
                    )
                return True, f"用户状态已更新为 {new_status}"
            else:
                return False, "用户状态更新失败"
        except Exception as e:
            return False, f"更新失败: {str(e)}"

    @staticmethod
    def get_users_by_status(status):
        """
        根据状态获取用户列表
        :param status: 用户状态
        :return: list - 用户列表
        """
        return UserModel.get_users_by_status(status)

    @staticmethod
    def get_all_users():
        """
        获取所有用户
        :return: list - 用户列表
        """
        return UserModel.get_all_users()

    @staticmethod
    def approve_user(user_id, admin_id=None):
        """
        批准用户注册
        :param user_id: 用户ID
        :param admin_id: 管理员ID
        :return: (bool, str) - 是否成功, 提示信息
        """
        try:
            success = UserModel.approve_user(user_id)
            
            if success:
                # 记录安全日志
                if admin_id:
                    SecurityLogModel.create_log(
                        admin_id,
                        'user_approved',
                        f'批准用户注册: {user_id}'
                    )
                return True, "用户已批准"
            else:
                return False, "批准用户失败"
        except Exception as e:
            return False, f"批准失败: {str(e)}"

    @staticmethod
    def reject_user(user_id, admin_id=None):
        """
        拒绝用户注册
        :param user_id: 用户ID
        :param admin_id: 管理员ID
        :return: (bool, str) - 是否成功, 提示信息
        """
        try:
            success = UserModel.reject_user(user_id)
            
            if success:
                # 记录安全日志
                if admin_id:
                    SecurityLogModel.create_log(
                        admin_id,
                        'user_rejected',
                        f'拒绝用户注册: {user_id}'
                    )
                return True, "用户已拒绝"
            else:
                return False, "拒绝用户失败"
        except Exception as e:
            return False, f"拒绝失败: {str(e)}"

    @staticmethod
    def ban_user(user_id, admin_id=None):
        """
        封禁用户
        :param user_id: 用户ID
        :param admin_id: 管理员ID
        :return: (bool, str) - 是否成功, 提示信息
        """
        try:
            success = UserModel.ban_user(user_id)
            
            if success:
                # 记录安全日志
                if admin_id:
                    SecurityLogModel.create_log(
                        admin_id,
                        'user_banned',
                        f'封禁用户: {user_id}'
                    )
                return True, "用户已封禁"
            else:
                return False, "封禁用户失败"
        except Exception as e:
            return False, f"封禁失败: {str(e)}"

    @staticmethod
    def unban_user(user_id, admin_id=None):
        """
        解封用户
        :param user_id: 用户ID
        :param admin_id: 管理员ID
        :return: (bool, str) - 是否成功, 提示信息
        """
        try:
            success = UserModel.unban_user(user_id)
            
            if success:
                # 记录安全日志
                if admin_id:
                    SecurityLogModel.create_log(
                        admin_id,
                        'user_unbanned',
                        f'解封用户: {user_id}'
                    )
                return True, "用户已解封"
            else:
                return False, "解封用户失败"
        except Exception as e:
            return False, f"解封失败: {str(e)}"

    @staticmethod
    def delete_user(user_id, admin_id=None):
        """
        删除用户
        :param user_id: 用户ID
        :param admin_id: 管理员ID
        :return: (bool, str) - 是否成功, 提示信息
        """
        try:
            success = UserModel.delete_user(user_id)
            
            if success:
                # 记录安全日志
                if admin_id:
                    SecurityLogModel.create_log(
                        admin_id,
                        'user_deleted',
                        f'删除用户: {user_id}'
                    )
                return True, "用户已删除"
            else:
                return False, "删除用户失败"
        except Exception as e:
            return False, f"删除失败: {str(e)}"

    @staticmethod
    def update_user_status(user_id, new_status, admin_id=None):
        """
        更新用户状态
        :param user_id: 用户ID
        :param new_status: 新状态 ('pending', 'approved', 'banned', 'rejected')
        :param admin_id: 管理员ID（用于日志记录）
        :return: (bool, str) - 是否成功, 提示信息
        """
        valid_statuses = ['pending', 'approved', 'banned', 'rejected']
        if new_status not in valid_statuses:
            return False, f"无效的状态值: {new_status}"
        
        try:
            success = UserModel.update_user_status(user_id, new_status)
            
            if success:
                # 记录安全日志
                if admin_id:
                    SecurityLogModel.create_log(
                        admin_id,
                        'update_user_status',
                        f'更新用户 {user_id} 状态为 {new_status}'
                    )
                return True, f"用户状态已更新为 {new_status}"
            else:
                return False, "用户状态更新失败"
        except Exception as e:
            return False, f"更新失败: {str(e)}"

    @staticmethod
    def get_users_by_status(status):
        """
        根据状态获取用户列表
        :param status: 用户状态
        :return: list - 用户列表
        """
        return UserModel.get_users_by_status(status)

    @staticmethod
    def get_all_users():
        """
        获取所有用户
        :return: list - 用户列表
        """
        return UserModel.get_all_users()

    @staticmethod
    def approve_user(user_id, admin_id=None):
        """
        批准用户注册
        :param user_id: 用户ID
        :param admin_id: 管理员ID
        :return: (bool, str) - 是否成功, 提示信息
        """
        try:
            success = UserModel.approve_user(user_id)
            
            if success:
                # 记录安全日志
                if admin_id:
                    SecurityLogModel.create_log(
                        admin_id,
                        'user_approved',
                        f'批准用户注册: {user_id}'
                    )
                return True, "用户已批准"
            else:
                return False, "批准用户失败"
        except Exception as e:
            return False, f"批准失败: {str(e)}"

    @staticmethod
    def reject_user(user_id, admin_id=None):
        """
        拒绝用户注册
        :param user_id: 用户ID
        :param admin_id: 管理员ID
        :return: (bool, str) - 是否成功, 提示信息
        """
        try:
            success = UserModel.reject_user(user_id)
            
            if success:
                # 记录安全日志
                if admin_id:
                    SecurityLogModel.create_log(
                        admin_id,
                        'user_rejected',
                        f'拒绝用户注册: {user_id}'
                    )
                return True, "用户已拒绝"
            else:
                return False, "拒绝用户失败"
        except Exception as e:
            return False, f"拒绝失败: {str(e)}"

    @staticmethod
    def ban_user(user_id, admin_id=None):
        """
        封禁用户
        :param user_id: 用户ID
        :param admin_id: 管理员ID
        :return: (bool, str) - 是否成功, 提示信息
        """
        try:
            success = UserModel.ban_user(user_id)
            
            if success:
                # 记录安全日志
                if admin_id:
                    SecurityLogModel.create_log(
                        admin_id,
                        'user_banned',
                        f'封禁用户: {user_id}'
                    )
                return True, "用户已封禁"
            else:
                return False, "封禁用户失败"
        except Exception as e:
            return False, f"封禁失败: {str(e)}"

    @staticmethod
    def unban_user(user_id, admin_id=None):
        """
        解封用户
        :param user_id: 用户ID
        :param admin_id: 管理员ID
        :return: (bool, str) - 是否成功, 提示信息
        """
        try:
            success = UserModel.unban_user(user_id)
            
            if success:
                # 记录安全日志
                if admin_id:
                    SecurityLogModel.create_log(
                        admin_id,
                        'user_unbanned',
                        f'解封用户: {user_id}'
                    )
                return True, "用户已解封"
            else:
                return False, "解封用户失败"
        except Exception as e:
            return False, f"解封失败: {str(e)}"

    @staticmethod
    def delete_user(user_id, admin_id=None):
        """
        删除用户
        :param user_id: 用户ID
        :param admin_id: 管理员ID
        :return: (bool, str) - 是否成功, 提示信息
        """
        try:
            success = UserModel.delete_user(user_id)
            
            if success:
                # 记录安全日志
                if admin_id:
                    SecurityLogModel.create_log(
                        admin_id,
                        'user_deleted',
                        f'删除用户: {user_id}'
                    )
                return True, "用户已删除"
            else:
                return False, "删除用户失败"
        except Exception as e:
            return False, f"删除失败: {str(e)}"
    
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
            # 验证旧密码
            user = UserModel.get_user_by_id(user_id)
            if not user:
                return False, "用户不存在"
            
            if user[2] != old_password:  # user[2] 是 password
                return False, "旧密码错误"
            
            # 更新密码
            success = UserModel.update_password(user_id, new_password)
            
            if success:
                # 记录安全日志
                SecurityLogModel.create_log(
                    user_id,
                    'change_password',
                    '修改密码'
                )
                return True, "密码修改成功"
            else:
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
                # 记录安全日志
                SecurityLogModel.create_log(
                    user_id,
                    'update_avatar',
                    f'更新头像: {avatar_path}'
                )
                return True, "头像更新成功"
            else:
                return False, "头像更新失败"
        except Exception as e:
            return False, f"更新失败: {str(e)}"
    
    @staticmethod
    def update_face_vector(user_id, face_vector):
        """
        更新人脸特征向量
        :param user_id: 用户ID
        :param face_vector: 人脸特征向量
        :return: (bool, str) - 是否成功, 提示信息
        """
        if not face_vector:
            return False, "人脸特征向量不能为空"
        
        try:
            success = UserModel.update_face_vector(user_id, face_vector)
            
            if success:
                # 记录安全日志
                SecurityLogModel.create_log(
                    user_id,
                    'update_face',
                    '更新人脸特征'
                )
                return True, "人脸信息更新成功"
            else:
                return False, "人脸信息更新失败"
        except Exception as e:
            return False, f"更新失败: {str(e)}"