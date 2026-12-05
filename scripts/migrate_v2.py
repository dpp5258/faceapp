"""数据库迁移 v2 — scripts/migrate_v2.py

作用（幂等，可重复运行）：
  1. 备份当前库到 databases/backups/
  2. 给 assessments 表补齐 11 个字段（四指标 / 四区域 JSON / 来源 / 算法版本 / 质量标记 / 图片尺寸）
  3. 建 2 个索引（user_id + create_time）
  4. 把历史脏数据（AI 文本长度 > 8000 的旧记录）标记为 quality_flag='legacy_bad'

跑法：
    python scripts/migrate_v2.py
"""

# ⚠️ 本脚本**只用于升级老数据库**。
#    新环境请直接 `python scripts/create_tables.py` —— 它一步产出最新 schema，
#    不需要依次跑 v2…v7。详见 CONTRIBUTING「迁移脚本」一节。

import os
import shutil
import sqlite3
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, 'databases', 'face_system.db')
BACKUP_DIR = os.path.join(BASE_DIR, 'databases', 'backups')


def _backup_dir() -> str:
    """备份放在**被迁移的那个库**旁边，而不是仓库里的固定目录。

    之前 `backup_db()` 直接用模块常量 `BACKUP_DIR`，于是测试迁移临时库时
    （`mod.DB_PATH = tmp_path`，但 `BACKUP_DIR` 没跟着变），每个测试都会往
    项目的 `databases/backups/` 里丢一份 **0 行的小库副本**。
    结果攒了 93 个这种垃圾文件，且它们看着像"正式备份"，极易误判。

    现在按 `DB_PATH` 现算：迁移真实库 → `databases/backups/`（行为不变）；
    迁移临时库 → 临时目录下的 `backups/`，不再污染仓库。
    """
    base = os.path.dirname(os.path.abspath(DB_PATH))
    return os.path.join(base, 'backups')

# 要补的列： (列名, 类型, 说明)
NEW_COLUMNS = [
    ('skin_score', 'REAL', '综合皮肤评分（替代 beauty_score，新代码只写这个）'),
    ('acne_score', 'REAL', '痘痘评分（全脸加权）'),
    ('pore_score', 'REAL', '毛孔评分（全脸加权）'),
    ('redness_score', 'REAL', '泛红评分（全脸加权）'),
    ('uniform_score', 'REAL', '均匀度评分（全脸加权）'),
    ('region_metrics', 'TEXT', '四区域 raw + score 的 JSON'),
    ('capture_source', 'TEXT', 'pc / mobile'),
    ('algorithm_version', 'TEXT', '算法版本，跨版本可比性依据'),
    ('quality_flag', 'TEXT', 'ok / partial / low_quality / legacy_bad'),
    ('image_width', 'INTEGER', '原图宽'),
    ('image_height', 'INTEGER', '原图高'),
]

INDEXES = [
    ('idx_assessments_user_time', 'assessments(user_id, create_time DESC)'),
    ('idx_assessments_version', 'assessments(algorithm_version)'),
]

LEGACY_BAD_LEN = 8000   # 正常 AI 建议 1500~4000 字；超过此值属于历史重复拼接脏数据


def backup_db() -> str:
    target_dir = _backup_dir()
    os.makedirs(target_dir, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    dst = os.path.join(target_dir, f'face_system_{stamp}.db')
    src = sqlite3.connect(DB_PATH)
    dst_conn = sqlite3.connect(dst)
    with dst_conn:
        src.backup(dst_conn)          # 用官方 backup API，运行中也安全
    dst_conn.close()
    src.close()
    return dst


def main():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f'❌ 数据库不存在: {DB_PATH}')

    print(f'[1/4] 备份数据库...')
    backup = backup_db()
    print(f'      → {os.path.relpath(backup, BASE_DIR)}')

    conn = sqlite3.connect(DB_PATH)
    conn.execute('PRAGMA foreign_keys = ON')
    cur = conn.cursor()

    # ── 2. 补列 ──
    existing = {row[1] for row in cur.execute('PRAGMA table_info(assessments)')}
    added = []
    for name, col_type, desc in NEW_COLUMNS:
        if name in existing:
            print(f'[2/4] 跳过已存在列: {name}')
            continue
        cur.execute(f'ALTER TABLE assessments ADD COLUMN {name} {col_type}')
        added.append(name)
        print(f'[2/4] 新增列: {name:<18} {col_type:<8} — {desc}')
    if not added:
        print('[2/4] 所有列均已存在，无需新增')

    # ── 3. 索引 ──
    for idx_name, target in INDEXES:
        cur.execute(f'CREATE INDEX IF NOT EXISTS {idx_name} ON {target}')
        print(f'[3/4] 索引就绪: {idx_name}')

    # ── 4. 历史脏数据标记 + 老记录回填 skin_score ──
    cur.execute('''
        UPDATE assessments
           SET skin_score = beauty_score
         WHERE skin_score IS NULL AND beauty_score IS NOT NULL
    ''')
    backfilled = cur.rowcount
    print(f'[4/4] 回填 skin_score: {backfilled} 条')

    cur.execute('''
        UPDATE assessments
           SET quality_flag = 'legacy_bad'
         WHERE quality_flag IS NULL
           AND suggestion IS NOT NULL
           AND length(suggestion) > ?
    ''', (LEGACY_BAD_LEN,))
    flagged = cur.rowcount
    print(f'[4/4] 标记 legacy_bad（AI 文本异常膨胀）: {flagged} 条')

    cur.execute("UPDATE assessments SET quality_flag = 'ok' WHERE quality_flag IS NULL")
    print(f'[4/4] 其余标记 ok: {cur.rowcount} 条')

    conn.commit()

    # ── 结果汇总 ──
    print('\n──── 迁移后状态 ────')
    cols = [row[1] for row in cur.execute('PRAGMA table_info(assessments)')]
    print(f'assessments 字段({len(cols)}): {", ".join(cols)}')
    for row in cur.execute(
            'SELECT quality_flag, COUNT(*) FROM assessments GROUP BY quality_flag'):
        print(f'  quality_flag={row[0]:<12} {row[1]} 条')
    print(f'journal_mode = {cur.execute("PRAGMA journal_mode").fetchone()[0]}')
    conn.close()
    print('\n✅ 迁移完成')


if __name__ == '__main__':
    main()
