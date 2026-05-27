"""
认证控制器 (Auth Controller)
负责处理用户注册、登录以及与数据库模型层的交互
"""

import sys
import os
# 将项目根目录添加到路径，确保能导入 models
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.user_model import UserModel
from models.security_logs_model import SecurityLogModel
from PyQt6.QtWidgets import QMessageBox

class AuthController:
    
    @staticmethod
    def handle_register(username, phone, password, confirm_password):
        """
        处理注册逻辑
        :return: (bool, str) - 是否成功, 提示信息
        """
        # 1. 基础验证
        if not username or not password:
            return False, "用户名和密码为必填项！"
        
        if len(username) < 1 or len(username) > 6:
            return False, "用户名长度应为 1-6 个字符！"
        
        if len(password) < 6 or len(password) > 20:
            return False, "密码长度应为 6-20 位！"
        
        if password != confirm_password:
            return False, "两次输入的密码不一致！"

        # 2. 调用模型层写入数据库（phone 允许为空）
        success = UserModel.create_user(username, password, phone if phone else None)
        
        if success:
            # 3. 获取新创建的用户ID，记录安全日志
            user_data = UserModel.get_user_by_username(username)
            if user_data:
                user_id = user_data[0]
                SecurityLogModel.create_log(user_id, 'register', f'用户注册: {username}')
            
            return True, "注册成功！请登录。"
        else:
            return False, "注册失败：用户名已存在。"

    @staticmethod
    def handle_login(username, password):
        """
        处理登录逻辑
        :return: (bool, str, dict) - 是否成功, 提示信息, 用户信息字典
        """
        if not username or not password:
            return False, "请输入用户名和密码！", None

        # 1. 获取数据库中存储的密码
        stored_pwd = UserModel.get_password_by_username(username)
        
        if stored_pwd is None:
            return False, "用户不存在！", None
        
        # 2. 验证密码（实际项目中应使用哈希比对）
        if stored_pwd != password:
            return False, "密码错误！", None

        # 3. 获取完整用户信息
        user_data = UserModel.get_user_by_username(username)
        if user_data is None:
            return False, "用户信息获取失败！", None
        
        # 解析用户信息（表结构：id, username, password, phone, face_vector, role, status, create_time）
        user_info = {
            'id': user_data[0],
            'username': user_data[1],
            'phone': user_data[3],
            'role': user_data[5],
            'status': user_data[6]
        }
        
        # 4. 记录安全日志
        SecurityLogModel.create_log(user_info['id'], 'login', f'用户登录: {username}')
        
        return True, "登录成功！", user_info
