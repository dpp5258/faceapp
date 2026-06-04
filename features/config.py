# ====================== 核心基准参数库 ======================
# 这里的数值是基于"完美皮肤"样本计算出的黄金标准

# --- 男性基准参数 (Male Baseline) ---
MALE_IDEAL_ACNE = 17.04   # 痘痘基准
MALE_IDEAL_PORE = 29.60   # 毛孔基准
MALE_IDEAL_RED = 5.92     # 泛红基准
MALE_IDEAL_EVEN = 47.11   # 均匀度基准

# --- 女性基准参数 (Female Baseline) ---
FEMALE_IDEAL_ACNE = 10.78 # 痘痘基准
FEMALE_IDEAL_PORE = 24.04 # 毛孔基准
FEMALE_IDEAL_RED = 6.91   # 泛红基准
FEMALE_IDEAL_EVEN = 45.47 # 均匀度基准

# ====================== 评分权重配置 ======================

# 单区域内四项指标的权重（痘痘、毛孔、泛红、均匀度 → 综合分）
WEIGHTS = {
    'acne': 0.3,
    'pore': 0.3,
    'red': 0.2,
    'even': 0.2,
}

# 面部四个区域汇总到整张面部总分的权重
# 两颊权重更高（面积大、视觉焦点），下巴权重最低
REGION_WEIGHTS = {
    'forehead': 0.25,
    'right_cheek': 0.30,
    'left_cheek': 0.30,
    'chin': 0.15,
}

# ====================== LLM 配置 ======================
DEFAULT_LLM_MODEL = "qwen-plus"
