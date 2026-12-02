"""用户控制器 (User Controller) — Controllers/user_controller.py

只保留**仍被界面调用**的 3 个方法：

    get_user_info      ← profile_page / edit_profile_dialog / change_password_dialog
    update_username    ← edit_profile_dialog
    update_phone       ← edit_profile_dialog

## 删掉的两个方法（P5-7 清理）

| 方法 | 为什么删 |
|---|---|
| `update_password` | 直接拿 `user[2] != old_password` 做**明文比对**。密码早已是 PBKDF2 哈希，哈希账号即使输对旧密码也会提示「旧密码错误」。Q4 起界面已改走 `AuthController.handle_change_password` → `auth_service.change_password`（哈希校验 + `token_version` 自增让旧令牌失效）。留着只会让人再踩一次 |
| `update_avatar` | 全项目 0 处调用，且它依赖的 `UserModel.update_avatar` 会写**不存在的 `avatar` 列**，一调就 `no such column`。个人页也没有头像控件 |

## 历史（P5-5 裁剪）

原文 551 行里还有 8 个管理端方法（approve/reject/ban/unban/delete/
update_status/get_all/get_users_by_status），对应界面已删除，且**每个都定义了两遍**
（约 148 行纯死代码）。管理端在 P5-6 按最小范围重建，
数据访问走 `Controllers/admin_controller.py`，不回到这里。

⚠️ 字段仍按**位置**取用（`user[0..7]`），因为 `UserModel.get_user_by_id`
返回 `SELECT *` 元组。**不要删 `users.face_vector` 列**，否则整条元组前移，
`role` 会被当成 `status` 读。
"""

import os
import sys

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
        except Exception as e:                                # noqa: BLE001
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
        except Exception as e:                                # noqa: BLE001
            return False, f"更新失败: {str(e)}"
