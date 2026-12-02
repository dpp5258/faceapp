"""业务服务层（零 Qt 依赖）— services

所有业务逻辑的唯一真源：桌面端（PyQt6）与后端（FastAPI）共用。
禁止在本层 import PyQt6 / views / Controllers。
"""
