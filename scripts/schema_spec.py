"""数据库结构**校验规格** — scripts/schema_spec.py

这是"验收标准"，不是建表来源：
  · 建表由 `scripts/create_tables.py`（新库）
  · 增量升级由 `scripts/migrate_v2.py` / `migrate_v3.py`（老库）
  · 两者都必须满足本文件声明的结构，由 `scripts/schema_check.py` 校验

为什么单独放一份：之前 `create_tables.py` 与实际库**已经漂移**
（脚本里 `users.username` 有 `CHECK(length<=6)`，实库没有），
漂移会让"新环境能跑、老环境不能跑"这类问题拖到很晚才暴露。
"""

# 每张表要求的列（缺一列就算不合格）
#
# ⚠️ `users.face_vector` 仍保留在此：
#   面部匹配功能已裁掉、不再写入该列，但**不要从表里删**——
#   老库、老备份、以及任何还按 `SELECT *` + 位置取值的代码都会因删列而错位
#   （`role` 被当 `status` 读，静默错乱，比留个空列危险得多）。
#   2026-12-04 起项目内已无位置取值：`models/user_model.py` 已删除，
#   用户资料统一走 `services/user_service.py`（具名字段）。
REQUIRED_COLUMNS = {
    'users': [
        'id', 'username', 'password', 'phone', 'face_vector',
        'role', 'status', 'create_time',
        # v4：凭据版本（改密后让其他进程的令牌立即失效）
        'token_version',
    ],
    'assessments': [
        'id', 'user_id', 'beauty_score', 'skin_type', 'suggestion',
        'image_path', 'create_time',
        # v2：指标落库
        'skin_score', 'acne_score', 'pore_score', 'redness_score', 'uniform_score',
        'region_metrics', 'capture_source', 'algorithm_version', 'quality_flag',
        'image_width', 'image_height',
        # v3：契约收尾
        'analysis_edge', 'is_demo', 'data_status',
        # v4：幂等键
        'idempotency_key',
        # v5：多帧合成标记
        'frame_count',
    ],
    # 凭据变更加审计（改密/换手机号/改用户名）—— 与已删除的面部匹配无关，保留
    'security_logs': ['id', 'user_id', 'log_type', 'details', 'create_time'],
    # v8：令牌落库（原来存内存，后端一重启全员掉线）
    'sessions': [
        'token_hash', 'user_id', 'create_time', 'last_seen',
        'expires_at', 'token_version', 'ua', 'ip',
    ],
}

# 允许存在但不再使用的历史表（存在不加分，缺失也不报错）
#
# 2026-12-03 起：这两个表**已从实库删除**（`scripts/migrate_v7.py --apply --force`），
# 内容归档在 `backups/legacy_tables_archive_<时间戳>.json`。
# 名单保留是为了**识别尚未迁移的老库** —— `schema_check` 见到它们只提示一句、
# 不报错，这样拿旧备份恢复后仍能通过结构校验。
LEGACY_TABLES = ['announcements', 'user_posts']

# 必须存在的索引（缺一个就算不合格）
REQUIRED_INDEXES = {
    'assessments': ['idx_assessments_user_time', 'idx_assessments_version',
                    'uq_assessments_idem'],
    # v8：会话表的两条索引 —— 按用户删（改密）与清理过期都靠它们
    'sessions': ['idx_sessions_user', 'idx_sessions_exp'],
}

# quality_flag / data_status 的取值域
ENUM_VALUES = {
    'quality_flag': {'ok', 'partial', 'low_quality'},
    'data_status': {'ok', 'legacy_bad', 'ai_failed'},
}
