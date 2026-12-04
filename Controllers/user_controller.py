"""用户控制器 (User Controller) — Controllers/user_controller.py

**这一层只做「表皮」**：把服务层的异常翻译成界面习惯的 `(成功, 提示语)` 元组。
真正的校验、查重、审计已下沉到 `services/user_service.py`（见 CONTRIBUTING 第 1 节），
这样后端 HTTP 接口用的是**同一份**实现，不会出现"桌面能改、手机改不了"这类分叉。

    方法              实际逻辑在哪
    ────────────────  ─────────────────────────────
    get_user_info     services.user_service.get_profile
    update_username   services.user_service.update_username
    update_phone      services.user_service.update_phone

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
"""

import os
import sys

# 将项目根目录添加到路径，确保能导入 models
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import user_service


class UserController:

    @staticmethod
    def get_user_info(user_id):
        """获取用户信息（**不含密码哈希**）。不存在返回 None。"""
        try:
            return user_service.get_profile(user_id)
        except user_service.UserError:
            return None

    @staticmethod
    def update_username(user_id, new_username, operator_id=None):
        """改用户名。返回 (是否成功, 提示语)，与旧界面契约保持一致。"""
        try:
            user_service.update_username(user_id, new_username, operator_id=operator_id)
            return True, "用户名修改成功"
        except user_service.UserError as e:
            return False, e.message
        except Exception as e:                                # noqa: BLE001
            return False, f"修改失败: {e}"

    @staticmethod
    def update_phone(user_id, new_phone, operator_id=None):
        """改手机号。空值表示清空。返回 (是否成功, 提示语)。"""
        try:
            user_service.update_phone(user_id, new_phone, operator_id=operator_id)
            return True, "手机号更新成功"
        except user_service.UserError as e:
            return False, e.message
        except Exception as e:                                # noqa: BLE001
            return False, f"更新失败: {e}"
