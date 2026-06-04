"""皮肤分析评分基准参数 & 权重配置 & LLM 模型设置"""

# ── 男性基准参数 (Male Baseline) ──
MALE_IDEAL_ACNE = 17.04   # 痘痘基准
MALE_IDEAL_PORE = 29.60   # 毛孔基准
MALE_IDEAL_RED = 5.92     # 泛红基准
MALE_IDEAL_EVEN = 47.11   # 均匀度基准

# ── 女性基准参数 (Female Baseline) ──
FEMALE_IDEAL_ACNE = 10.78 # 痘痘基准
FEMALE_IDEAL_PORE = 24.04 # 毛孔基准
FEMALE_IDEAL_RED = 6.91   # 泛红基准
FEMALE_IDEAL_EVEN = 45.47 # 均匀度基准

# ── 单区域内四项指标权重（痘痘、毛孔、泛红、均匀度 → 综合分）─
WEIGHTS = {
    'acne': 0.3,
    'pore': 0.3,
    'red': 0.2,
    'even': 0.2,
}

# ── 面部四个区域汇总权重（两颊更高：面积大、视觉焦点；下巴最低）─
REGION_WEIGHTS = {
    'forehead': 0.25,
    'right_cheek': 0.30,
    'left_cheek': 0.30,
    'chin': 0.15,
}

# ── LLM 模型配置 ──
DEFAULT_LLM_MODEL = "qwen-plus"
