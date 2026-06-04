"""
面部匹配算法模块 (F层 — 纯函数，无 Qt 依赖)

基于 128 维人脸特征向量进行 1:1 和 1:N 的余弦相似度匹配。
向量存储格式为逗号分隔文本（与 face_encoder.py 一致）。
"""

from typing import Optional

import numpy as np


def text_to_encoding(face_vector_str: str) -> Optional[np.ndarray]:
    """
    将数据库 TEXT 字段还原为 shape=(128,) 的 float64 数组。

    Args:
        face_vector_str: 逗号分隔的 128 个浮点数字符串

    Returns:
        shape=(128,) 的 numpy 数组，解析失败返回 None
    """
    if not face_vector_str or not isinstance(face_vector_str, str):
        return None
    try:
        vec = np.fromstring(face_vector_str.strip(), sep=',')
        if vec.shape[0] != 128:
            return None
        return vec
    except (ValueError, TypeError):
        return None


def cosine_similarity(vec1: np.ndarray, vec2: np.ndarray) -> float:
    """
    两个 128 维向量的余弦相似度。

    Args:
        vec1, vec2: shape=(128,) 的 numpy 数组

    Returns:
        余弦相似度 [-1, 1]，1 表示完全相同
    """
    v1 = vec1.astype(np.float32).flatten()
    v2 = vec2.astype(np.float32).flatten()
    dot = np.dot(v1, v2)
    norm = np.linalg.norm(v1) * np.linalg.norm(v2)
    if norm == 0:
        return 0.0
    return float(dot / norm)


def match_faces(
    template_vec: np.ndarray,
    candidates: list[dict],
    threshold: float = 0.5,
) -> list[dict]:
    """
    1:N 人脸匹配 —— 将模板向量与候选向量列表逐一比对。

    基于余弦相似度：对每个候选向量做 L2 归一化后计算内积，
    等价于余弦相似度，值域 [-1, 1]，越接近 1 越相似。

    Args:
        template_vec: 当前用户的 128 维向量 (shape=(128,))
        candidates: 候选用户列表，每项格式:
            {"user_id": int, "username": str, "phone": str,
             "encoding": np.ndarray}
        threshold: 相似度阈值，默认 0.5（≈60° 夹角）

    Returns:
        匹配结果列表，按相似度降序排列:
        [{"user_id": 3, "username": "张三", "score": 0.87, "phone": "138xxxx"},
         ...]
    """
    if template_vec is None or len(candidates) == 0:
        return []

    query = np.array(template_vec, dtype=np.float32).reshape(1, -1)
    query_norm = query / (np.linalg.norm(query) + 1e-8)

    results = []
    for c in candidates:
        enc = c.get("encoding")
        if enc is None:
            continue
        cand = np.array(enc, dtype=np.float32).flatten()
        cand_norm = cand / (np.linalg.norm(cand) + 1e-8)
        score = float(np.dot(cand_norm, query_norm.T).flatten()[0])

        if score >= threshold:
            results.append({
                "user_id": c["user_id"],
                "username": c.get("username", "未知"),
                "phone": c.get("phone", ""),
                "score": round(score, 4),
            })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results


def find_similar_users(
    my_vector_text: str,
    candidates: list[tuple],
    threshold: float = 0.5,
) -> list[dict]:
    """
    一站式高层匹配函数 —— 当前用户特征向量文本 vs 候选用户列表。

    封装了 文本还原 → 过滤 → 匹配 的完整流程，
    Controller 只需调这一个函数即可。

    Args:
        my_vector_text: 当前用户 face_vector 的逗号分隔文本
        candidates: 候选用户列表，每项为 DB 查询结果:
            (id, username, phone, face_vector_text)
        threshold: 余弦相似度阈值，默认 0.5

    Returns:
        匹配结果，按相似度降序:
        [{"user_id": 3, "username": "张三", "score": 0.87, "phone": "138xxxx"}, ...]
    """
    # 1. 还原自己的向量
    my_vec = text_to_encoding(my_vector_text)
    if my_vec is None:
        return []

    # 2. 构建候选列表（文本→向量）
    candidate_list = []
    for uid, username, phone, face_text in candidates:
        vec = text_to_encoding(face_text)
        if vec is not None:
            candidate_list.append({
                "user_id": uid,
                "username": username,
                "phone": phone or "",
                "encoding": vec,
            })

    # 3. 执行匹配
    return match_faces(my_vec, candidate_list, threshold)
