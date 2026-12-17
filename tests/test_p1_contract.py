"""P1 数据契约验收测试 — tests/test_p1_contract.py

对应 `06-开发阶段计划.md` 的 **P1 与 Gate 1**：
「干净环境执行 建表 → 迁移 → 备份 → 恢复到新目录 → 启动 全流程成功」。

包含：
  1. 新建库满足 schema_spec
  2. 迁移幂等（跑两遍结果一致、不破坏数据）
  3. 备份 → 恢复 往返一致（含 uploads 照片）
  4. 写入契约：is_demo / data_status / analysis_edge / algorithm_version 正确落库
"""

import os
import shutil
import sqlite3
import sys

import pytest

from conftest import BASE_DIR

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

from scripts import create_tables, migrate_all, migrate_v2, migrate_v3, schema_check  # noqa: E402
from services import backup_service                                                  # noqa: E402


# ── 1. 新建库结构 ──────────────────────────────────────────
def test_fresh_database_matches_spec(tmp_path):
    db = str(tmp_path / 'fresh.db')
    create_tables.create_all(db)
    problems = schema_check.check(db)
    assert problems == [], f'新建库不符合 schema_spec: {problems}'


# ── 2. 迁移幂等 ───────────────────────────────────────────
def test_migration_is_idempotent(tmp_path, monkeypatch):
    db = str(tmp_path / 'old.db')
    create_tables.create_all(db)

    # 模拟缺失双模式扩展表的旧环境。
    missing = ('care_diary_images', 'care_diary', 'office_cards', 'lighthouse_preferences',
               'sessions', 'assessment_visuals', 'care_plan_tasks')
    # 造一条"老库"形态的数据（只填 v1 字段）
    conn = sqlite3.connect(db)
    for table in missing:
        conn.execute(f'DROP TABLE {table}')
    conn.execute("INSERT INTO users (username, password) VALUES ('u1', 'p1')")
    conn.execute("""INSERT INTO assessments
        (user_id, beauty_score, skin_type, suggestion, image_path)
        VALUES (1, 61.5, '混合偏油', ?, 'uploads/x.jpg')""", ('健' * 50,))
    conn.commit()
    conn.close()

    monkeypatch.setattr(sys, 'argv', ['migrate_all', '--db', db, '--check'])
    for mod in (migrate_v2, migrate_v3):
        monkeypatch.setattr(mod, 'DB_PATH', db)
    for _ in range(2):
        assert migrate_all.main() == 0
    assert len(list((tmp_path / 'backups').glob('*.db'))) == 2

    assert schema_check.check(db) == []

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    assert set(missing) <= {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    row = dict(conn.execute('SELECT * FROM assessments').fetchone())
    conn.close()

    assert row['skin_score'] == 61.5, '老数据未回填 skin_score'
    assert row['data_status'] == 'ok'
    assert row['is_demo'] == 0 or row['is_demo'] is None
    assert row['suggestion'].startswith('健'), '迁移破坏了原有字段内容'


# ── 3. 备份 / 恢复 往返 ────────────────────────────────────
def test_backup_restore_roundtrip(tmp_path):
    work = tmp_path / 'work'
    (work / 'uploads' / 'assessments').mkdir(parents=True)
    (work / 'backups').mkdir()

    db = str(work / 'face_system.db')
    create_tables.create_all(db)
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO users (username, password) VALUES ('u1', 'p1')")
    for i in range(3):
        conn.execute("""INSERT INTO assessments
            (user_id, skin_score, acne_score, image_path, quality_flag, data_status, is_demo)
            VALUES (1, ?, 40.0, ?, 'ok', 'ok', 0)""", (50.0 + i, f'uploads/assessments/a{i}.jpg'))
    conn.commit()
    conn.close()

    for i in range(3):
        (work / 'uploads' / 'assessments' / f'a{i}.jpg').write_bytes(b'\xff\xd8fakejpeg' + bytes([i]))

    uploads = str(work / 'uploads')
    zip_path = backup_service.create_backup(dest_dir=str(work / 'backups'),
                                            db_path=db, uploads_dir=uploads)
    assert os.path.exists(zip_path)

    # 破坏现状，然后恢复
    os.remove(db)
    shutil.rmtree(uploads)
    assert not os.path.exists(db)

    result = backup_service.restore_backup(zip_path, db_path=db, uploads_dir=uploads,
                                           backup_dir=str(work / 'backups'))

    conn = sqlite3.connect(db)
    rows = conn.execute('SELECT COUNT(*) FROM assessments').fetchone()[0]
    conn.close()
    assert rows == 3, f'恢复后行数不对: {rows}'
    assert result['restored_rows']['assessments'] == 3

    files = sorted(os.listdir(os.path.join(uploads, 'assessments')))
    assert files == ['a0.jpg', 'a1.jpg', 'a2.jpg'], f'照片未完整恢复: {files}'
    assert (work / 'uploads' / 'assessments' / 'a1.jpg').read_bytes().endswith(b'\x01')

    problems = schema_check.check(db)
    assert problems == [], f'恢复后的库结构不合格: {problems}'


# ── 4. 写入契约 ───────────────────────────────────────────
def test_insert_record_respects_contract(tmp_path, monkeypatch):
    """is_demo / data_status / analysis_edge / algorithm_version 必须按契约落库。"""
    from features.skin_analysis import calibration
    from services import assessment_service as svc

    db = str(tmp_path / 'contract.db')
    create_tables.create_all(db)
    monkeypatch.setattr(svc, 'DB_PATH', db)

    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO users (username, password) VALUES ('u1', 'p1')")
    conn.commit()
    conn.close()

    scores = {
        'skin_score': 55.5, 'acne_score': 50.0, 'pore_score': 60.0,
        'redness_score': 45.0, 'uniform_score': 65.0,
        'region_metrics': {'forehead': {'valid': True}},
        'quality_flag': 'ok',
    }
    committed = svc.commit_record(
        user_id=1, scores=scores, image_bytes=b'fake', filename='x.jpg',
        width=800, height=1000, source='demo', analysis_edge=1200,
        save_image=False)
    rid = committed['record_id']

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    row = dict(conn.execute('SELECT * FROM assessments WHERE id=?', (rid,)).fetchone())
    conn.close()

    assert row['is_demo'] == 1, '演示数据未标记'
    assert row['data_status'] == 'ok'
    assert row['analysis_edge'] == 1200
    assert row['algorithm_version'] == calibration.effective_algorithm_version()
    assert row['quality_flag'] in {'ok', 'partial', 'low_quality'}
    assert row['capture_source'] == 'demo'
    assert row['skin_score'] == 55.5 and row['beauty_score'] == 55.5


def test_enum_values_in_spec_cover_what_service_writes():
    from scripts.schema_spec import ENUM_VALUES
    # 服务层会写入的取值必须都在规格的允许集合内
    service_writes_quality = {'ok', 'partial', 'low_quality'}
    service_writes_status = {'ok'}
    assert service_writes_quality <= ENUM_VALUES['quality_flag']
    assert service_writes_status <= ENUM_VALUES['data_status']
