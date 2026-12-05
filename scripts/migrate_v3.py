"""数据库迁移 v3 — scripts/migrate_v3.py

作用（幂等，可重复运行）：补 P0/P1 需要的 3 个字段
  - analysis_edge  实际参与分析的长边（分辨率归一化后），跨分辨率可比性依据
  - is_demo        1 = 演示/模拟数据，UI 必须标注，趋势可一键排除
  - data_status    ok / legacy_bad / ai_failed —— 数据链路健康度，与 quality_flag 分开
                   （quality_flag 只表达拍摄/区域质量，趋势只看它）

同时把此前的 quality_flag='legacy_bad' 迁移到 data_status，避免两种语义混在一列。

跑法：
    python scripts/migrate_v3.py
"""

# ⚠️ 本脚本**只用于升级老数据库**。
#    新环境请直接 `python scripts/create_tables.py` —— 它一步产出最新 schema，
#    不需要依次跑 v2…v7。详见 CONTRIBUTING「迁移脚本」一节。

import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, 'databases', 'face_system.db')

NEW_COLUMNS = [
    ('analysis_edge', 'INTEGER', '实际分析用的长边（归一化后）'),
    ('is_demo', 'INTEGER DEFAULT 0', '1=演示数据'),
    ('data_status', 'TEXT', 'ok / legacy_bad / ai_failed'),
]


def main():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f'❌ 数据库不存在: {DB_PATH}')

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    existing = {row[1] for row in cur.execute('PRAGMA table_info(assessments)')}
    for name, col_type, desc in NEW_COLUMNS:
        if name in existing:
            print(f'跳过已存在列: {name}')
            continue
        cur.execute(f'ALTER TABLE assessments ADD COLUMN {name} {col_type}')
        print(f'新增列: {name:<15} {col_type:<22} — {desc}')

    # quality_flag 里的 legacy_bad 迁到 data_status（语义拆分）
    cur.execute("UPDATE assessments SET data_status='legacy_bad' "
                "WHERE data_status IS NULL AND quality_flag='legacy_bad'")
    moved = cur.rowcount
    if moved:
        cur.execute("UPDATE assessments SET quality_flag='low_quality' "
                    "WHERE quality_flag='legacy_bad'")
    print(f'迁移 legacy_bad → data_status: {moved} 条')

    cur.execute("UPDATE assessments SET data_status='ok' WHERE data_status IS NULL")
    cur.execute("UPDATE assessments SET is_demo=0 WHERE is_demo IS NULL")
    conn.commit()

    print('\n──── 迁移后 ────')
    for row in cur.execute('SELECT quality_flag, data_status, COUNT(*) '
                           'FROM assessments GROUP BY quality_flag, data_status'):
        print(f'  quality={row[0]:<12} data={row[1]:<12} {row[2]} 条')
    conn.close()
    print('\n✅ v3 迁移完成')


if __name__ == '__main__':
    main()
