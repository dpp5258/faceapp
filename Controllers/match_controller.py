"""
面部匹配控制器 (Match Controller)
负责编排 查库 → 向量比对 的完整流程（纯数据操作，无图片 I/O）
"""

import os
import sys
from typing import Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from features.face_matcher import find_similar_users
from models.user_model import UserModel


class FaceMatchController:
    """面部匹配控制器 — 单次匹配的生命周期管理"""

    def __init__(self, user_id: int):
        """
        Args:
            user_id: 当前登录用户的 ID
        """
        self.user_id = user_id

    def run_match(self) -> tuple[list[dict], Optional[str]]:
        """
        执行完整匹配流程:

        1. 从 DB 获取当前用户的 face_vector
        2. 从 DB 获取所有已录入特征的用户
        3. 排除自己
        4. 调用 find_similar_users() 执行余弦相似度匹配
        5. 返回结果

        Returns:
            (匹配结果列表, 错误信息或None)
            匹配结果格式:
            [{"user_id": 3, "username": "张三", "score": 0.87, "phone": "138xxxx"}, ...]
        """
        # ── 1. 获取当前用户的 face_vector ──
        try:
            my_vector = UserModel.get_user_face_vector(self.user_id)
        except Exception as e:
            return [], f"数据库查询失败: {e}"

        if not my_vector:
            return [], "你尚未录入人脸特征，请先在主页完成一次面部测评"

        # ── 2. 获取所有已录入特征的用户 ──
        try:
            all_users = UserModel.get_users_with_face_vectors()
        except Exception as e:
            return [], f"数据库查询失败: {e}"

        if not all_users:
            return [], "暂无其他用户数据"

        # ── 3. 排除自己 ──
        candidates = [u for u in all_users if u[0] != self.user_id]

        if len(candidates) == 0:
            return [], "暂无其他用户的人脸数据，快去邀请好友完成面部测评吧"

        # ── 4. 执行匹配 ──
        results = find_similar_users(my_vector, candidates)

        if len(results) == 0:
            return [], "未找到相似用户（相似度均低于阈值）"

        return results, None
