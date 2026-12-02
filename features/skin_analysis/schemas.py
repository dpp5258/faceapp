"""皮肤分析共享数据类型 — dataclass 定义 (RegionResult, AnalysisReport, AIAnalysisResult)"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class RegionResult:
    """单个面部区域的 CV 分析结果"""
    acne_raw: float = 0.0       # 痘痘原始检测值
    pore_raw: float = 0.0       # 毛孔原始检测值
    red_raw: float = 0.0        # 泛红原始检测值
    even_raw: float = 0.0       # 均匀度原始检测值
    acne_score: float = 0.0     # 痘痘评分 (0-100)
    pore_score: float = 0.0     # 毛孔评分 (0-100)
    red_score: float = 0.0      # 泛红评分 (0-100)
    even_score: float = 0.0     # 均匀度评分 (0-100)
    total_score: float = 0.0    # 该区域加权综合分
    detected: bool = False      # 该区域是否**成功检测**（与"得分高低"无关）
    failed_metrics: tuple = ()  # 计算失败的指标名，如 ('acne',)；空表示四项都成功
    pixel_count: int = 0        # 该区域有效像素数

    @property
    def is_valid(self) -> bool:
        """该区域是否可用于评分。

        ⚠️ 语义已修正：原实现用 `total_score > 0` 判断，会把
        「计算异常被吞→得分凑巧为 0」和「区域确实没检测到」混为一谈；
        现在只看显式的 `detected` 标记。
        """
        return bool(self.detected)


@dataclass
class AnalysisReport:
    """完整的面部 CV 分析报告"""
    forehead: Optional[RegionResult] = None
    right_cheek: Optional[RegionResult] = None
    left_cheek: Optional[RegionResult] = None
    chin: Optional[RegionResult] = None
    face_score: float = 0.0      # 整张面部加权综合分
    gender: str = "female"
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    error: str = ""              # 非空表示整体分析失败，调用方**不得**当成有效结果入库
    failed_regions: tuple = ()   # 整区失败的区域名（区域内指标计算全部失败）

    @property
    def is_valid(self) -> bool:
        """是否四个区域都检测成功且无整体错误"""
        if self.error:
            return False
        return all([
            self.forehead is not None,
            self.right_cheek is not None,
            self.left_cheek is not None,
            self.chin is not None,
        ])

    @property
    def valid_regions(self) -> list:
        """返回所有有效区域的 [(名称, RegionResult), ...]"""
        regions = []
        for name in ['forehead', 'right_cheek', 'left_cheek', 'chin']:
            rr = getattr(self, name)
            if rr is not None and rr.is_valid:
                regions.append((name, rr))
        return regions

    def to_display_dict(self) -> dict:
        """
        转换为 skin_agent._build_user_message() 兼容的 dict 格式
        保持与原始 analyze_skin() 返回格式一致
        """
        result = {}
        region_names_cn = {
            'forehead': 'forehead',
            'right_cheek': 'right_cheek',
            'left_cheek': 'left_cheek',
            'chin': 'chin',
        }
        for name in ['forehead', 'right_cheek', 'left_cheek', 'chin']:
            rr = getattr(self, name)
            if rr is None:
                result[name] = {"无效": "区域像素不足"}
            else:
                result[name] = {
                    "痘痘(越低越好)": round(rr.acne_raw, 2),
                    "毛孔(越低越好)": round(rr.pore_raw, 2),
                    "泛红(越低越好)": round(rr.red_raw, 2),
                    "均匀(越低越好)": round(rr.even_raw, 2),
                    "痘痘评分": rr.acne_score,
                    "毛孔评分": rr.pore_score,
                    "泛红评分": rr.red_score,
                    "均匀评分": rr.even_score,
                    "综合皮肤评分": rr.total_score,
                }
        return result


@dataclass
class AIAnalysisResult:
    """LLM 分析解析结果"""
    core_summary: str = ""       # 一句话核心建议（存入 JSON）
    skin_type: str = ""          # 皮肤类型总结（存入 JSON）
    suggestion_detail: str = ""  # 详细护肤建议（GUI 展示）
    raw: str = ""                # LLM 原始完整响应
