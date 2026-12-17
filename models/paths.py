"""项目路径的唯一真源 — models/paths.py

所有目录与关键文件路径都在这里算**一次**，其他模块只引用，不再自己拼。

## 为什么要有这个文件

审计时发现同一批路径被算了三份，而且导致了层违规：

| 位置 | 自己算的 | 后果 |
|---|---|---|
| `backend/config.py` | BASE_DIR / DB_PATH / UPLOAD_DIR | — |
| `models/db.py` | BASE_DIR / DB_PATH | 与上面**值相同但两处定义** |
| `services/backup_service.py` | BASE_DIR / DEFAULT_DB / DEFAULT_UPLOADS / DEFAULT_BACKUP_DIR | **第三份** |
| `services/assessment_service.py` | 为了拿 `UPLOAD_DIR` **反向 import 了 `backend.config`** | 违反分层铁律 |

改一个目录名要改好几处，漏一处就是"两处指向不同库"这类极难排查的事故；
而 `services → backend` 的依赖让 services 不再"宿主无关"。

## 约定

1. 本模块**只依赖 `os`**，不 import 任何项目内模块 —— 它是依赖图最底层，
   所以 `models` / `services` / `backend` / `scripts` 都可以安全 import 它。
2. 想改路径，**只改这里**。
3. ⚠️ `scripts/*.py` 里仍各自保留 `DEFAULT_DB = ...`：那些是独立 CLI 工具，
   允许用 `--db` 指向任意数据库，默认值暂时保留自己的算法（改动收益小、
   回归面大，留作后续单独处理）。
"""

import os

# 仓库根目录（models/paths.py 往上两级）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── 数据 ──
DB_DIR = os.path.join(BASE_DIR, 'databases')
DB_PATH = os.path.join(DB_DIR, 'face_system.db')
UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads')
BACKUP_DIR = os.path.join(BASE_DIR, 'backups')

# ── 临时目录与模型资产 ──
TEMP_DIR = os.path.join(BASE_DIR, 'temp')
MODEL_ASSET_DIR = os.path.join(BASE_DIR, 'features', 'model_assets')
FACE_LANDMARKER_PATH = os.path.join(MODEL_ASSET_DIR, 'face_landmarker.task')


def project_path(path: str, base: str) -> str:
    """优先返回相对路径，Windows 跨盘符时保留绝对路径。"""
    try:
        return os.path.relpath(path, base)
    except ValueError:
        if os.path.splitdrive(os.path.abspath(path))[0] == os.path.splitdrive(os.path.abspath(base))[0]:
            raise
        return os.path.abspath(path)
