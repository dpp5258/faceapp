"""
128 维人脸特征向量提取模块 (F层 — 纯函数，无 Qt 依赖)

基于 face_recognition 库（dlib）提取人脸 128 维 encoding 向量，
用于后续人脸比对 / 识别功能。

与 MediaPipe 方案完全独立，不共享任何状态。
"""

from __future__ import annotations

import os
import warnings

import numpy as np


# ── 稳定性处理：屏蔽 dlib 在 Windows 上的常见问题 ──
warnings.filterwarnings("ignore", message=".*pkg_resources is deprecated.*")
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "-1")


def extract_face_encoding(img: np.ndarray) -> list | None:
    """
    从 BGR numpy 图片中提取第一张人脸的 128 维特征向量。

    Args:
        img: OpenCV 读取的 BGR 图片 (numpy ndarray, shape=(H, W, 3))

    Returns:
        128 个 float 的 list —— 成功时
        None —— 未检测到人脸或提取失败时
    """
    try:
        import face_recognition
    except ImportError:
        print("[face_encoder] face_recognition 未安装，跳过特征提取")
        return None

    if img is None or img.size == 0:
        print("[face_encoder] 输入图片为空")
        return None

    try:
        # BGR → RGB（face_recognition 要求 RGB 输入）
        if len(img.shape) != 3 or img.shape[2] != 3:
            print("[face_encoder] 图片格式异常，需要 3 通道图片")
            return None
        rgb = np.ascontiguousarray(img[:, :, ::-1])  # BGR → RGB（必须连续内存，否则 dlib pybind11 报错）

        # 检测人脸位置
        face_locations = face_recognition.face_locations(rgb)

        if len(face_locations) == 0:
            print("[face_encoder] 未检测到人脸")
            return None

        if len(face_locations) > 1:
            print(f"[face_encoder] 检测到 {len(face_locations)} 张人脸，提取第一张")

        # 提取 128 维特征编码
        face_encodings = face_recognition.face_encodings(rgb, face_locations)

        if len(face_encodings) == 0:
            print("[face_encoder] 特征提取失败：无法从人脸区域生成 encoding")
            return None

        encoding = face_encodings[0].tolist()
        print(f"[face_encoder] 成功提取 128 维特征向量，前 5 维: {encoding[:5]}")
        return encoding

    except Exception as e:
        print(f"[face_encoder] 特征提取异常: {e}")
        return None
