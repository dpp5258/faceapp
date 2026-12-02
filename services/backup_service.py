"""数据库备份 / 恢复 — services/backup_service.py

背景：手机端**不存业务数据库**，全部数据都在电脑上（`face_system.db` + `uploads/` 照片）。
因此"备份"必须包含照片 —— 只备份 SQLite 等于丢了档案的一半。

设计要点（Q3 复核后加固）：
  1. 用 SQLite 官方 `backup API` 复制数据库，运行中也安全（不要直接复制 .db 文件）
  2. 打包 zip：`face_system.db` + `uploads/**` + `manifest.json`（版本、行数、文件清单、DB 哈希）
  3. **恢复前先完整校验归档**：DB 哈希 + 照片清单逐项比对，不完整就**拒绝**，
     绝不出现"备份数据库 + 当前旧照片"这种半吊子状态
  4. **切换是原子的**：先把现有 db/uploads 移到 `.restore_old` 备份位，再落新的；
     中途任何失败都会把旧数据移回去
  5. 文件名带微秒 + 随机后缀，避免同一秒内互相覆盖；恢复前快照用独立前缀

CLI 见 `scripts/backup.py`。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import uuid
import zipfile
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(BASE_DIR, 'databases', 'face_system.db')
DEFAULT_UPLOADS = os.path.join(BASE_DIR, 'uploads')
DEFAULT_BACKUP_DIR = os.path.join(BASE_DIR, 'backups')

MANIFEST_NAME = 'manifest.json'
BACKUP_PREFIX = 'faceapp_backup'
PRE_RESTORE_PREFIX = 'faceapp_pre_restore'


class BackupValidationError(RuntimeError):
    """归档不完整 / 内容与清单不符 —— 恢复前就会被拒绝。"""


def _unique_name(prefix: str) -> str:
    """微秒时间戳 + 随机后缀：同一秒内多次备份也不会互相覆盖。"""
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    return f'{prefix}_{stamp}_{uuid.uuid4().hex[:6]}.zip'


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _db_stats(db_path: str) -> dict:
    conn = sqlite3.connect(db_path, timeout=5.0)
    try:
        stats = {}
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'")]
        for t in tables:
            stats[t] = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        return stats
    finally:
        conn.close()


def create_backup(dest_dir: str | None = None,
                  db_path: str | None = None,
                  uploads_dir: str | None = None,
                  keep: int | None = None,
                  prefix: str = BACKUP_PREFIX) -> str:
    """创建完整备份（数据库 + 上传图片），返回 zip 路径。"""
    db_path = db_path or DEFAULT_DB
    uploads_dir = uploads_dir or DEFAULT_UPLOADS
    dest_dir = dest_dir or DEFAULT_BACKUP_DIR

    if not os.path.exists(db_path):
        raise FileNotFoundError(f'数据库不存在: {db_path}')

    os.makedirs(dest_dir, exist_ok=True)
    zip_path = os.path.join(dest_dir, _unique_name(prefix))

    with tempfile.TemporaryDirectory() as tmp:
        snap = os.path.join(tmp, 'face_system.db')
        src = sqlite3.connect(db_path)
        dst = sqlite3.connect(snap)
        try:
            with dst:
                src.backup(dst)                    # 一致性快照（运行中也安全）
        finally:
            dst.close()
            src.close()

        chk = sqlite3.connect(snap)
        try:
            ok = chk.execute('PRAGMA integrity_check').fetchone()[0]
            if ok != 'ok':
                raise RuntimeError(f'备份快照完整性校验失败: {ok}')
            stats = _db_stats(snap)
        finally:
            chk.close()

        upload_files = []          # [(绝对路径, zip 内路径)]
        if os.path.isdir(uploads_dir):
            for root, _, names in os.walk(uploads_dir):
                for n in names:
                    p = os.path.join(root, n)
                    rel = os.path.relpath(p, uploads_dir).replace('\\', '/')
                    upload_files.append((p, f'uploads/{rel}'))

        manifest = {
            'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'db_rows': stats,
            'upload_files': len(upload_files),
            'upload_list': sorted(arc for _, arc in upload_files),
            'db_sha256': _sha256(snap),
            'source_db': os.path.relpath(db_path, BASE_DIR),
            'source_uploads': os.path.relpath(uploads_dir, BASE_DIR),
        }

        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as z:
            z.write(snap, 'face_system.db')
            z.writestr(MANIFEST_NAME, json.dumps(manifest, ensure_ascii=False, indent=2))
            for abs_path, arc in upload_files:
                z.write(abs_path, arc)

    if keep:
        _prune(dest_dir, keep)
    print(f'[backup] 已创建 {os.path.relpath(zip_path, BASE_DIR)}  '
          f'（{os.path.getsize(zip_path)//1024} KB，{manifest["upload_files"]} 张图）')
    return zip_path


def _prune(dest_dir: str, keep: int):
    cands = sorted(f for f in os.listdir(dest_dir)
                   if f.startswith(BACKUP_PREFIX) and f.endswith('.zip'))
    for old in cands[:-keep]:
        os.remove(os.path.join(dest_dir, old))
        print(f'[backup] 清理旧备份: {old}')


def list_backups(dest_dir: str | None = None) -> list:
    dest_dir = dest_dir or DEFAULT_BACKUP_DIR
    if not os.path.isdir(dest_dir):
        return []
    out = []
    for f in sorted(os.listdir(dest_dir), reverse=True):
        if f.startswith((BACKUP_PREFIX, PRE_RESTORE_PREFIX)) and f.endswith('.zip'):
            p = os.path.join(dest_dir, f)
            out.append({'name': f, 'path': p, 'size_kb': os.path.getsize(p) // 1024})
    return out


def _validate_archive(tmp: str, manifest: dict):
    """校验解压出来的归档是否完整（DB 哈希 + 照片清单）。不完整就抛错。"""
    if not manifest:
        raise BackupValidationError('归档缺少 manifest.json，无法确认完整性，拒绝恢复')

    staged_db = os.path.join(tmp, 'face_system.db')
    if not os.path.exists(staged_db):
        raise BackupValidationError('归档内缺少 face_system.db')

    expect_hash = manifest.get('db_sha256')
    if expect_hash:
        actual = _sha256(staged_db)
        if actual != expect_hash:
            raise BackupValidationError(
                f'数据库哈希不符（清单 {expect_hash[:12]}… / 实际 {actual[:12]}…）')

    expect_list = manifest.get('upload_list')
    if expect_list is not None:
        staged = []
        staged_root = os.path.join(tmp, 'uploads')
        if os.path.isdir(staged_root):
            for root, _, names in os.walk(staged_root):
                for n in names:
                    rel = os.path.relpath(os.path.join(root, n), staged_root)
                    staged.append('uploads/' + rel.replace('\\', '/'))
        missing = sorted(set(expect_list) - set(staged))
        if missing:
            raise BackupValidationError(
                f'归档缺少 {len(missing)} 个照片文件（例如 {missing[0]}），拒绝恢复')
    return staged_db


def restore_backup(zip_path: str,
                   db_path: str | None = None,
                   uploads_dir: str | None = None,
                   backup_dir: str | None = None) -> dict:
    """从 zip 恢复完整档案（校验通过才切换；切换失败自动回滚）。"""
    db_path = db_path or DEFAULT_DB
    uploads_dir = uploads_dir or DEFAULT_UPLOADS
    backup_dir = backup_dir or DEFAULT_BACKUP_DIR

    if not os.path.exists(zip_path):
        raise FileNotFoundError(f'备份文件不存在: {zip_path}')

    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp)

        manifest = {}
        mpath = os.path.join(tmp, MANIFEST_NAME)
        if os.path.exists(mpath):
            with open(mpath, encoding='utf-8') as f:
                manifest = json.load(f)

        staged_db = _validate_archive(tmp, manifest)

        conn = sqlite3.connect(staged_db)
        try:
            ok = conn.execute('PRAGMA integrity_check').fetchone()[0]
            if ok != 'ok':
                raise BackupValidationError(f'备份数据库损坏: {ok}')
            stats = _db_stats(staged_db)
        finally:
            conn.close()

        # 现状先另存（独立前缀，且名字唯一）
        pre = None
        if os.path.exists(db_path):
            pre = create_backup(dest_dir=backup_dir, db_path=db_path,
                                uploads_dir=uploads_dir, prefix=PRE_RESTORE_PREFIX)

        old_db = db_path + '.restore_old'
        old_uploads = uploads_dir + '.restore_old'
        for stale in (old_db, old_uploads):
            if os.path.exists(stale):
                shutil.rmtree(stale, ignore_errors=True) if os.path.isdir(stale) \
                    else os.remove(stale)

        moved_db = moved_uploads = False
        try:
            # 1) 把现有数据挪到"回滚位"
            if os.path.exists(db_path):
                os.replace(db_path, old_db)
                moved_db = True
            for ext in ('-wal', '-shm'):
                p = db_path + ext
                if os.path.exists(p):
                    os.remove(p)              # 旧 WAL 不能套到新库上
            if os.path.isdir(uploads_dir):
                shutil.move(uploads_dir, old_uploads)
                moved_uploads = True

            # 2) 落新数据
            os.makedirs(os.path.dirname(db_path) or '.', exist_ok=True)
            shutil.copy2(staged_db, db_path)
            staged_uploads = os.path.join(tmp, 'uploads')
            if os.path.isdir(staged_uploads):
                shutil.copytree(staged_uploads, uploads_dir)
        except Exception:
            # 3) 失败回滚：删除半成品，把旧数据挪回原位
            print('[backup] ⚠️ 恢复失败，正在回滚到原状态…')
            try:
                if os.path.exists(db_path) and moved_db:
                    os.remove(db_path)
                if moved_db and os.path.exists(old_db):
                    os.replace(old_db, db_path)
                if os.path.isdir(uploads_dir):
                    shutil.rmtree(uploads_dir, ignore_errors=True)
                if moved_uploads and os.path.exists(old_uploads):
                    shutil.move(old_uploads, uploads_dir)
            except Exception as rollback_err:         # noqa: BLE001
                print(f'[backup] ❌ 回滚也失败，请手工恢复: {rollback_err}')
            raise
        finally:
            # 4) 成功则清理回滚位
            for stale in (old_db, old_uploads):
                if os.path.exists(stale):
                    shutil.rmtree(stale, ignore_errors=True) if os.path.isdir(stale) \
                        else os.remove(stale)
            if os.path.exists(old_db):
                pass

    print(f'[backup] 已恢复 {os.path.basename(zip_path)}  '
          f'（{sum(stats.values())} 行 / {manifest.get("upload_files", "?")} 张图）'
          + (f'，恢复前快照: {os.path.basename(pre)}' if pre else ''))
    return {'restored_rows': stats, 'manifest': manifest, 'pre_restore': pre}
