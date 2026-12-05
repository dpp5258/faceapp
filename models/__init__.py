"""数据层 — 唯一 SQL 出口与项目路径

  db.py            所有 SQLite 连接的唯一入口（WAL / busy_timeout / 短事务）
  assessments_model.py  检测记录的读写细节
  paths.py         项目路径的唯一真源（不依赖任何项目内模块）
"""
