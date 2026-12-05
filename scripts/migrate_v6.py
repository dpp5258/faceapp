"""数据库迁移 v6 — scripts/migrate_v6.py

修正 `assessments.analysis_edge`：把**连拍记录里存成"原图长边"的值**改回
"实际分析长边"。

## 为什么必须修

`analyze_burst()` 原来写的是：

    analysis_edge=max(first_image.shape[:2])     # 解码后的原图长边

而 `frame_raws()` 内部其实已经 `prepare_image()` 归一化过，真正跑在 1200。
于是 1600px 的连拍被记成 `analysis_edge=1600`。

手机端 `Assessment.protocol` 正是按这几个字段分组：

    ['algorithm_version', 'analysis_edge', 'frame_count', 'capture_source', 'quality_flag']

结果：**三帧连拍（1600）与单张拍照（1200）永远不在同一口径**，
趋势图各画各的 —— 而连拍恰恰是推荐路径（实测痘痘降噪 -53%）。

代码已在 `services/assessment_service.py` 修好；本脚本负责把**已经写错的
历史记录**改回来，否则那几条记录会一直卡在自己的口径里。

## 判定规则

`prepare_image()` 的规则是"长边超过 `NORMALIZE_LONG_EDGE` 就等比缩到该值"，
缩小后的长边恒等于 `NORMALIZE_LONG_EDGE`。因此：

    正确的 analysis_edge = min(原值, NORMALIZE_LONG_EDGE)

只有 `> NORMALIZE_LONG_EDGE` 的值才是错的（`<=` 的记录要么未触发归一化，
要么本来就是归一化后的值），所以只动越界的那部分，幂等可重跑。

用法：
    python scripts/migrate_v6.py
    python scripts/migrate_v6.py --db path.db
    python scripts/migrate_v6.py --dry-run
"""

# ⚠️ 本脚本**只用于升级老数据库**。
#    新环境请直接 `python scripts/create_tables.py` —— 它一步产出最新 schema，
#    不需要依次跑 v2…v7。详见 CONTRIBUTING「迁移脚本」一节。

from __future__ import annotations

import argparse
import os
import sqlite3
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(BASE_DIR, 'databases', 'face_system.db')
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)


def _limit() -> int:
    from features.skin_analysis.config import NORMALIZE_LONG_EDGE
    if not NORMALIZE_LONG_EDGE:
        raise SystemExit('❌ NORMALIZE_LONG_EDGE 为 0（未启用归一化），本迁移无意义')
    return int(NORMALIZE_LONG_EDGE)


def _s(v) -> str:
    """NULL 安全地转成可打印字符串（早期记录多列可能为空）。"""
    return 'NULL' if v is None else str(v)


def migrate(db_path: str | None = None, dry_run: bool = False) -> str:
    db_path = db_path or DEFAULT_DB
    if not os.path.exists(db_path):
        raise SystemExit(f'❌ 数据库不存在: {db_path}')

    limit = _limit()
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        cols = {r[1] for r in cur.execute('PRAGMA table_info(assessments)')}
        if 'analysis_edge' not in cols:
            print('⚠️ 无 analysis_edge 列（早于 v2 的库），跳过')
            return db_path

        bad = cur.execute(
            'SELECT id, analysis_edge, frame_count, capture_source, create_time '
            'FROM assessments WHERE analysis_edge > ? ORDER BY id', (limit,)
        ).fetchall()

        print(f'归一化上限 NORMALIZE_LONG_EDGE = {limit}')
        print(f'发现越界记录（analysis_edge > {limit}）：{len(bad)} 条')
        for rid, edge, frames, src, ct in bad:
            # 早期记录这些列可能是 NULL，格式化前必须兜底，
            # 否则脚本会在打印阶段崩掉（而此时还没写入任何改动）
            print(f'  id={rid:<5} edge={edge} frames={_s(frames)} '
                  f'src={_s(src)} {_s(ct)}  → 改为 {limit}')

        if not bad:
            print('\n✅ 无需修正（迁移已是幂等状态）')
            return db_path

        if dry_run:
            print('\n[dry-run] 未写入任何改动')
            return db_path

        cur.execute('UPDATE assessments SET analysis_edge = ? WHERE analysis_edge > ?',
                    (limit, limit))
        changed = cur.rowcount
        conn.commit()
        print(f'\n已修正 {changed} 条记录的 analysis_edge')

        print('\n──── 修正后：边缘 × 帧数分布 ────')
        for edge, frames, n in cur.execute(
            'SELECT analysis_edge, frame_count, COUNT(*) FROM assessments '
            'GROUP BY analysis_edge, frame_count ORDER BY analysis_edge'
        ):
            print(f'  edge={_s(edge):<6} frames={_s(frames):<3} {n} 条')

        print(f'\n✅ v6 迁移完成 ({db_path})')
    finally:
        conn.close()
    return db_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', default=None)
    ap.add_argument('--dry-run', action='store_true', help='只打印将要改动的内容')
    args = ap.parse_args()
    migrate(args.db, dry_run=args.dry_run)


if __name__ == '__main__':
    main()
