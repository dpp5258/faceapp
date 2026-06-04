"""吃苹果面部体感游戏 — 纯逻辑层"""
from .detector import FivePointExtractor
from .engine import GameEngine, GameConfig
from .renderer import GameRenderer
from .collision import point_to_segment_dist, overlay_png