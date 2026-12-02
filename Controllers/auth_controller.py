"""认证控制器（桌面端）— Controllers/auth_controller.py

P3 改造：密码校验与哈希升级统一走 `services.auth_service`，
后端 API 与桌面端**共用同一套账号逻辑**（PBKDF2 哈希、状态校验、日志）。
"""

from __future__ import annotations

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from services import auth_service                # noqa: E402


class AuthController:

    @staticmethod
    def handle_register(username, phone, password, confirm_password):
        """注册。

        Returns:
            (bool, str)
        """
        if password != confirm_password:
            return False, '两次输入的密码不一致！'
        try:
            auth_service.register(username, password, phone or None)
            return True, '注册成功！请登录。'
        except auth_service.AuthError as e:
            return False, e.message
        except Exception as e:                                    # noqa: BLE001
            return False, f'注册失败：{e}'

    @staticmethod
    def handle_login(username, password):
        """登录。

        Returns:
            (bool, str, dict | None)
        """
        try:
            user = auth_service.login(username, password)
        except auth_service.AuthError as e:
            return False, e.message, None
        except Exception as e:                                    # noqa: BLE001
            return False, f'登录失败：{e}', None

        msg = '登录成功！'
        if user.get('status_warning'):
            msg += f"（{user['status_warning']}）"
        return True, msg, user

    @staticmethod
    def handle_change_password(user_id, old_password, new_password, confirm_password):
        if new_password != confirm_password:
            return False, '两次输入的新密码不一致！'
        try:
            auth_service.change_password(user_id, old_password, new_password)
            return True, '密码已修改，请重新登录。'
        except auth_service.AuthError as e:
            return False, e.message
