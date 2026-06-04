#FAISS 
import numpy as np

def match_faces(template_vec, candidate_vecs, threshold=0.5):
    """
    将模板人脸向量与候选向量列表进行比对，返回相似度大于阈值的匹配结果。
    
    参数:
        template_vec (list or np.ndarray): 模板人脸特征向量 (128维)
        candidate_vecs (list of lists or np.ndarray): 候选特征向量列表 (N x 128维)
        threshold (float): 相似度阈值，默认为 0.5
        
    返回:
        list of dict: 包含匹配成功的索引(index)和相似度分数(score)的字典列表
    """
    # 1. 将输入转换为 NumPy 数组，并指定为 float32 以提升计算速度
    query = np.array(template_vec, dtype=np.float32).reshape(1, -1)
    candidates = np.array(candidate_vecs, dtype=np.float32)
    
    # 2. 核心步骤：L2 归一化
    # 归一化后，向量的模长变为 1。此时计算“内积(IP)”在数学上等价于计算“余弦相似度”
    query_norm = query / np.linalg.norm(query, axis=1, keepdims=True)
    candidates_norm = candidates / np.linalg.norm(candidates, axis=1, keepdims=True, keepdims=False)
    
    # 3. 批量计算余弦相似度 (矩阵乘法，速度极快)
    # 结果是一个形状为 (1, N) 的数组，包含所有候选向量的相似度分数
    scores = np.dot(candidates_norm, query_norm.T).flatten()
    
    # 4. 根据设定的阈值 (0.5) 进行过滤
    # np.where 会返回所有满足条件的索引
    matched_indices = np.where(scores >= threshold)[0]
    
    # 5. 整理并返回结果
    results = []
    for idx in matched_indices:
        results.append({
            "index": int(idx),          # 匹配成功的向量在列表中的位置
            "score": float(scores[idx]) # 具体的相似度分数
        })
        
    # 按照相似度从高到低排序
    results.sort(key=lambda x: x["score"], reverse=True)
    
    return results

# ================= 测试示例 =================
if __name__ == "__main__":
    # 模拟一个 128 维的模板向量
    template = np.random.rand(128)
    
    # 模拟 5 个 128 维的候选向量
    candidates = np.random.rand(5, 128)
    # 故意让第 2 个向量(索引1)和模板非常相似
    candidates[1] = template + np.random.rand(128) * 0.01 
    
    # 调用函数，默认阈值为 0.5
    matches = match_faces(template, candidates, threshold=0.5)
    
    # 打印结果
    if matches:
        print(f"找到 {len(matches)} 个匹配项:")
        for match in matches:
            print(f"  - 索引: {match['index']}, 相似度: {match['score']:.4f}")
    else:
        print("未找到相似度 >= 0.5 的匹配项。")