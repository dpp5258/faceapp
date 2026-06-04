"""
屏幕防窥匹配模块 (F层 — 纯逻辑，无 Qt 依赖)

PrivacyMatcher: 从数据库加载授权用户的 face_vector（仅加载一次），
对摄像头帧进行人脸检测和身份比对。
"""

import os
import warnings

import numpy as np

# 稳定性处理：主入口 main.py 已设置 CUDA_VISIBLE_DEVICES=-1，
# 此处仅保留 pkg_resources 警告抑制
warnings.filterwarnings("ignore", message=".*pkg_resources is deprecated.*")

from features.face_matcher import text_to_encoding


class PrivacyMatcher:
    """
    防窥匹配器 —— 从 DB 加载授权用户的 128 维特征向量，
    常驻内存，对每一帧摄像头画面进行实时人脸检测 + 身份比对。
    """

    def __init__(self, user_id: int):
        """
        Args:
            user_id: 授权用户 ID（当前登录用户）
        """
        self.user_id = user_id
        self.authorized_encoding = None
        self._error_printed = set()  # 去重：同类型错误只打印一次
        self._load_authorized_encoding()

    # ── 内部：一次性加载 ──

    def _load_authorized_encoding(self):
        """从数据库加载授权用户的 face_vector（仅调用一次）"""
        try:
            from models.user_model import UserModel
            face_text = UserModel.get_user_face_vector(self.user_id)
            if face_text:
                vec = text_to_encoding(face_text)
                if vec is not None and vec.shape[0] == 128:
                    self.authorized_encoding = vec
                    print(f"[PrivacyMatcher] 授权用户 {self.user_id} 的向量已加载")
                    return
            print(f"[PrivacyMatcher] 警告: 用户 {self.user_id} 未录入人脸特征")
        except Exception as e:
            print(f"[PrivacyMatcher] 加载授权向量失败: {e}")

    @property
    def is_ready(self) -> bool:
        """授权向量是否已成功加载"""
        return self.authorized_encoding is not None

    # ── 核心：帧比对 ──

    def match_frame(self, frame: np.ndarray) -> dict:
        """
        对摄像头一帧进行人脸检测和身份比对。

        Args:
            frame: BGR 格式的摄像头帧 (numpy array, shape=(H, W, 3))

        Returns:
            {
                "face_count": int,        # 检测到的人脸数
                "is_authorized": bool,    # 第一张脸是否为授权用户
                "similarity": float,      # 相似度百分比 (0-100)，非本人时为近似值
            }
        """
        result = {"face_count": 0, "is_authorized": False, "similarity": 0.0}

        if not self.is_ready or frame is None:
            return result

        try:
            import face_recognition

            # BGR → RGB
            rgb = np.ascontiguousarray(frame[:, :, ::-1])

            # 检测人脸位置
            face_locations = face_recognition.face_locations(rgb)
            result["face_count"] = len(face_locations)

            if len(face_locations) == 0:
                return result

            # 提取第一张人脸的 encoding
            face_encodings = face_recognition.face_encodings(rgb, face_locations)
            if len(face_encodings) == 0:
                return result

            current_encoding = face_encodings[0]

            # 与授权用户比对
            matches = face_recognition.compare_faces(
                [self.authorized_encoding], current_encoding, tolerance=0.5
            )
            face_distances = face_recognition.face_distance(
                [self.authorized_encoding], current_encoding
            )

            result["is_authorized"] = bool(matches[0])
            result["similarity"] = round((1 - float(face_distances[0])) * 100, 2)

        except ImportError:
            if "import" not in self._error_printed:
                print("[PrivacyMatcher] face_recognition 未安装")
                self._error_printed.add("import")
        except Exception as e:
            err_key = str(e)[:80]  # 用前80字符做去重键
            if err_key not in self._error_printed:
                print(f"[PrivacyMatcher] 帧比对异常: {e}")
                self._error_printed.add(err_key)

        return result
