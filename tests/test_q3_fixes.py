"""Q3 复核修复的验收测试 — tests/test_q3_fixes.py

覆盖 Q3 提出的 7 条（每条一个测试，失败即回归）：

  1. 恢复失败必须回滚，不能留下"数据库换了、照片没了"的半吊子状态
  2. 照片缺失的归档必须**拒绝恢复**（不能出现备份库 + 当前旧照片）
  3. 并发保存照片不得互相覆盖；文件名必须唯一
  4. 新建库与迁移库的列顺序必须一致（否则 `SELECT *` + 位置索引会串位）
  5. 同一秒内的两次备份不得互相覆盖
  6. 桌面端 CV 结果先落库，不依赖 AI 成功
  7. 桌面端落库的是**原图**尺寸，不是归一化后的尺寸
"""

import os
import shutil
import sqlite3
import sys
import threading
import time
import zipfile

import pytest

from conftest import BASE_DIR

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

from scripts import create_tables                       # noqa: E402
from services import backup_service                     # noqa: E402


# ── 4. 新建库与迁移库列顺序一致 ─────────────────────────────
def test_fresh_and_migrated_column_order_match(tmp_path):
    """新环境（create_tables）与老库升级（migrate_v2+v3）必须得到**完全相同的列顺序**。

    否则 `SELECT *` + `record[2]/[3]/[6]` 这类位置读取会串位
    （实测新库首页显示"肤质：40.0"，时间字段按浮点切片报错）。
    """
    from scripts import migrate_v2, migrate_v3, migrate_v4, migrate_v5

    fresh = str(tmp_path / 'fresh.db')
    create_tables.create_all(fresh)

    old = str(tmp_path / 'old.db')
    # 模拟一张 v1 老表
    conn = sqlite3.connect(old)
    conn.execute('''CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE, password TEXT NOT NULL, phone TEXT,
        face_vector TEXT, role TEXT DEFAULT 'user', status TEXT DEFAULT 'pending',
        create_time DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    conn.execute('''CREATE TABLE assessments (id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL, beauty_score REAL, skin_type TEXT, suggestion TEXT,
        image_path TEXT, create_time DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    conn.execute('''CREATE TABLE security_logs (id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, log_type TEXT NOT NULL, details TEXT,
        create_time DATETIME DEFAULT CURRENT_TIMESTAMP)''')
    conn.commit()
    conn.close()
    for mod in (migrate_v2, migrate_v3):
        mod.DB_PATH = old
        mod.main()
    migrate_v4.migrate(old)
    migrate_v5.migrate(old)

    def cols(p, t):
        c = sqlite3.connect(p)
        try:
            return [r[1] for r in c.execute(f'PRAGMA table_info({t})')]
        finally:
            c.close()

    assert cols(fresh, 'assessments') == cols(old, 'assessments'), \
        '新库与迁移库的 assessments 列顺序不一致（位置读取会串位）'
    assert cols(fresh, 'users') == cols(old, 'users')
    assert cols(fresh, 'security_logs') == cols(old, 'security_logs')


def test_fresh_db_has_tables_needed_by_startup(tmp_path):
    """新库必须包含**当前**启动链路会查的表，否则一启动就报 no such table。

    P5-5 裁剪后启动链路变成：登录（users）+ 检测（assessments）+ 凭据变更审计
    （security_logs）。公告/帖子两张表对应的界面已删除，新库**不再创建**它们，
    但老库里残留的表仍然无害（`schema_spec.LEGACY_TABLES` 明确允许）。
    """
    from scripts import schema_check
    db = str(tmp_path / 'startup.db')
    create_tables.create_all(db)
    tables = {r[0] for r in sqlite3.connect(db).execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {'users', 'assessments', 'security_logs'} <= tables
    # 已裁掉的界面不再需要这两张表
    assert not ({'announcements', 'user_posts'} & tables), \
        '公告/帖子表已随 P5-5 裁剪移除，新库不该再创建'
    assert schema_check.check(db) == []


# ── 5. 备份文件名唯一 ───────────────────────────────────────
def test_backups_within_same_second_are_unique(tmp_path):
    db = str(tmp_path / 'b.db')
    create_tables.create_all(db)
    d = str(tmp_path / 'bk')
    paths = [backup_service.create_backup(dest_dir=d, db_path=db,
                                          uploads_dir=str(tmp_path / 'nope'))
             for _ in range(3)]
    assert len(set(paths)) == 3, f'同一秒内备份互相覆盖: {paths}'
    assert all(os.path.exists(p) for p in paths)
    assert len(backup_service.list_backups(d)) == 3


# ── 3. 并发保存照片唯一 ─────────────────────────────────────
def test_concurrent_image_saves_are_unique(tmp_path, monkeypatch):
    from services import assessment_service as svc
    monkeypatch.setattr(svc, 'UPLOAD_DIR', str(tmp_path))

    results, errors = [], []

    def worker(i):
        try:
            results.append(svc._save_image(b'jpeg-bytes-%d' % i, '.jpg'))
        except Exception as e:                              # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(40)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f'并发保存抛错: {errors[:3]}'
    assert len(results) == 40
    assert len(set(results)) == 40, '并发保存出现覆盖（路径重复）'
    # 内容也要一一对应
    contents = {open(os.path.join(BASE_DIR, r), 'rb').read() for r in results}
    assert len(contents) == 40, '内容被覆盖'


# ── 2. 不完整归档必须拒绝恢复 ───────────────────────────────
def test_restore_rejects_archive_with_missing_photos(tmp_path):
    work = tmp_path / 'w'
    (work / 'uploads' / 'assessments').mkdir(parents=True)
    db = str(work / 'face_system.db')
    create_tables.create_all(db)
    for i in range(3):
        (work / 'uploads' / 'assessments' / f'a{i}.jpg').write_bytes(b'jpg%d' % i)

    zip_path = backup_service.create_backup(
        dest_dir=str(work / 'bk'), db_path=db,
        uploads_dir=str(work / 'uploads'))

    # 抹掉归档里的照片，但保留 manifest
    broken = str(work / 'broken.zip')
    with zipfile.ZipFile(zip_path) as src, zipfile.ZipFile(broken, 'w') as dst:
        for item in src.infolist():
            if item.filename.startswith('uploads/'):
                continue
            dst.writestr(item, src.read(item.filename))

    target_db = str(work / 'target.db')
    create_tables.create_all(target_db)
    with pytest.raises(backup_service.BackupValidationError):
        backup_service.restore_backup(broken, db_path=target_db,
                                      uploads_dir=str(work / 'target_uploads'),
                                      backup_dir=str(work / 'bk'))


# ── 1. 恢复失败必须回滚 ─────────────────────────────────────
def test_restore_failure_rolls_back(tmp_path, monkeypatch):
    work = tmp_path / 'w2'
    (work / 'uploads' / 'assessments').mkdir(parents=True)
    db = str(work / 'face_system.db')
    create_tables.create_all(db)
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO users (username, password) VALUES ('orig','p')")
    conn.commit()
    conn.close()
    (work / 'uploads' / 'assessments' / 'orig.jpg').write_bytes(b'ORIGINAL')

    zip_path = backup_service.create_backup(
        dest_dir=str(work / 'bk'), db_path=db, uploads_dir=str(work / 'uploads'))

    # 让"落新照片"这一步失败，模拟磁盘满
    def boom(*a, **k):
        raise OSError('模拟磁盘已满')

    monkeypatch.setattr(backup_service.shutil, 'copytree', boom)

    uploads = str(work / 'uploads')
    with pytest.raises(OSError):
        backup_service.restore_backup(zip_path, db_path=db, uploads_dir=uploads,
                                      backup_dir=str(work / 'bk'))

    # 回滚后：库与照片都必须是原来的
    conn = sqlite3.connect(db)
    users = [r[0] for r in conn.execute('SELECT username FROM users')]
    conn.close()
    assert users == ['orig'], f'回滚后数据库不是原状态: {users}'
    files = os.listdir(os.path.join(uploads, 'assessments'))
    assert files == ['orig.jpg'], f'回滚后照片目录不对: {files}'
    assert (work / 'uploads' / 'assessments' / 'orig.jpg').read_bytes() == b'ORIGINAL'


# ── 6 & 7. 桌面端：AI 失败也落库 + 原图尺寸 ─────────────────
def test_desktop_commits_cv_before_ai_and_uses_original_size(tmp_path, monkeypatch):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PyQt6.QtWidgets import QApplication

    from models import db as app_db
    from services import assessment_service as svc

    tmp_db = str(tmp_path / 'ui.db')
    create_tables.create_all(tmp_db)
    app_db.execute("INSERT INTO users (username, password) VALUES ('u','p')", path=tmp_db)
    monkeypatch.setattr(app_db, 'DB_PATH', tmp_db)
    monkeypatch.setattr(svc, 'DB_PATH', tmp_db)

    import Controllers.assessment_controller as ac
    monkeypatch.setattr(svc, 'UPLOAD_DIR', str(tmp_path / 'up'))

    # 造一张"大图"（超过归一化长边）用来验证原图尺寸落库
    import numpy as np
    import cv2
    from conftest import load
    import glob
    fx = sorted(glob.glob(os.path.join(BASE_DIR, 'tests', 'fixtures', 'same_person', '*.png')))[0]
    big = cv2.resize(load(fx), None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)
    img_path = str(tmp_path / 'big.png')
    cv2.imencode('.png', big)[1].tofile(img_path)
    orig_w, orig_h = big.shape[1], big.shape[0]
    assert max(orig_w, orig_h) > 1200, '测试图必须大于归一化长边'

    class FailingAgent:
        def analyze_stream(self, *_a, **_k):
            raise RuntimeError('模拟 AI 服务不可用')

    monkeypatch.setattr(ac.AssessmentController, '_agent', lambda self: FailingAgent())

    app = QApplication.instance() or QApplication(sys.argv)
    ctrl = ac.AssessmentController(1, 'sk-fake')
    errors, done = [], []
    ctrl.run_scoring(img_path, 'female',
                     on_cv_done=lambda *a: None,
                     on_ai_chunk=lambda *a: None,
                     on_ai_done=lambda r: done.append(r),
                     on_error=lambda m: errors.append(m))

    # QThread 在后台跑；轮询等它结束
    deadline = time.time() + 30
    while time.time() < deadline and not (errors or done):
        app.processEvents()
        time.sleep(0.05)

    rows = app_db.query('SELECT * FROM assessments ORDER BY id DESC', path=tmp_db)
    assert len(rows) == 1, f'CV 结果没有落库（Q3 #6 回归）；errors={errors}'
    row = rows[0]

    assert row['skin_score'] is not None
    assert row['image_width'] == orig_w, f'落库宽度应为原图 {orig_w}，实际 {row["image_width"]}'
    assert row['image_height'] == orig_h
    assert row['analysis_edge'] == 1200, '分析长边应单独记录'
    assert row['skin_type'], '规则建议应兜底写入'
    assert errors, 'AI 失败应有错误提示'
