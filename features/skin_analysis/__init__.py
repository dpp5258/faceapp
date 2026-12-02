"""面部皮肤分析子包 — CV 引擎 + LLM Agent + 配置 + 数据类型定义"""
from .schemas import RegionResult, AnalysisReport, AIAnalysisResult
from .analyzer import (
    get_landmarks, detect_faces, create_face_region_masks, build_analysis_report,
)
from .agent import SkinAnalysisAgent
from .config import (
    MALE_IDEAL_ACNE, MALE_IDEAL_PORE, MALE_IDEAL_RED, MALE_IDEAL_EVEN,
    FEMALE_IDEAL_ACNE, FEMALE_IDEAL_PORE, FEMALE_IDEAL_RED, FEMALE_IDEAL_EVEN,
    WEIGHTS, REGION_WEIGHTS, DEFAULT_LLM_MODEL,
)
