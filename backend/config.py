"""后端服务配置 — backend/config.py

注意：HOST 必须是 0.0.0.0，否则只有本机能访问，手机会连不上。
"""

import os
import sys

# ── 监听配置 ──
HOST = "0.0.0.0"
PORT = 8000

# ── 算法版本：唯一真源在 features/skin_analysis/config.py ──
_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BASE not in sys.path:
    sys.path.insert(0, _BASE)
from features.skin_analysis.config import ALGORITHM_VERSION   # noqa: E402,F401

LLM_MODEL = "qwen-plus"

# ── 项目路径 ──
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "databases", "face_system.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")

# ── 上传限制 ──
MAX_UPLOAD_BYTES = 8 * 1024 * 1024          # 8 MB
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
