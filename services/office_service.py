"""Personal windmill office. All reads and writes are scoped to the authenticated user."""
import time
from pathlib import Path

from models import db, paths
from services import auth_service, care_service, user_service


LOGIN = {'login': '登录成功', 'login_failed': '登录失败', 'register': '加入小岛',
         'logout': '退出登录', 'logout_others': '退出其他会话'}
GUARD = {'guard_notice': '多人入镜提醒', 'guard_warn': '多人入镜警告',
         'guard_away': '离席保护已遮罩', 'guard_blur': '多人入镜已遮罩',
         'guard_locked': '页面已锁定', 'guard_unlock': '已解除锁定'}
GAMES = {'play_apple': '完成了吃苹果', 'play_blink': '完成了眨眼接豆',
         'play_dodge': '完成了摇头赛车', 'play_exercise': '完成了面部操'}
ACTIONS = {'change_password': '修改了密码', 'update_phone': '更新了手机号',
           'update_username': '修改了登录名', 'office_profile': '更新了岛民身份卡',
           'skin_profile': '更新了肌肤档案', 'plan_add': '添加了护理计划',
           'plan_edit': '更新了护理事项', 'plan_copy': '复制了往周计划',
           'export': '导出了个人数据', 'export_diary': '导出了护理日记',
           'export_reports': '导出了检测报告', 'delete_photo': '删除了照片',
           'assessment': '完成了皮肤检测', 'diary': '写下了护理日记', **GAMES}
CARE_ACTIONS = {'diary', 'export_diary', 'plan_add', 'plan_edit', 'plan_copy'}


def log(uid, kind):
    auth_service._log(kind, uid, '')


def summary(uid, token):
    db.ensure_care_tables()
    db.execute(db.OFFICE_DDL)
    profile = user_service.get_profile(uid)
    card = db.query_one('SELECT nickname, avatar, signature FROM office_cards WHERE user_id=?', (uid,))
    profile.update(card or {'nickname': '', 'avatar': 'raccoon', 'signature': ''})
    profile['create_time'] = profile['create_time'].replace(' ', 'T') + 'Z'
    sessions = db.query('''SELECT token_hash, ua, create_time FROM sessions
        WHERE user_id=? AND expires_at>? AND token_version=?
        ORDER BY create_time DESC''', (uid, time.time(), auth_service.token_version_of(uid)))
    active = auth_service._token_hash(token)
    devices = [{'current': row['token_hash'] == active, 'device': auth_service.device_label(row['ua']),
                'since': row['create_time'].replace(' ', 'T') + 'Z'} for row in sessions]
    counts = db.query_one(f"""SELECT
        (SELECT COUNT(*) FROM assessments WHERE user_id=? AND is_demo=0) reports,
        (SELECT COUNT(DISTINCT date({care_service.DIARY_UTC},'localtime')) FROM care_diary d WHERE user_id=?) days,
        (SELECT COUNT(*) FROM care_diary WHERE user_id=?) entries,
        (SELECT COUNT(*) FROM security_logs WHERE user_id=? AND log_type IN
          ('play_apple','play_blink','play_dodge','play_exercise')) games,
        (SELECT MAX(create_time) FROM security_logs WHERE user_id=? AND log_type='login') last_login""",
        (uid,)*5)
    if counts['last_login']:
        counts['last_login'] = counts['last_login'].replace(' ', 'T') + 'Z'
    return {'user': profile, 'devices': devices, 'stats': counts}


def save_card(uid, nickname, avatar, signature):
    with db.tx() as cur:
        cur.execute(db.OFFICE_DDL)
        cur.execute('''INSERT INTO office_cards (user_id,nickname,avatar,signature) VALUES(?,?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET nickname=excluded.nickname,
            avatar=excluded.avatar,signature=excluded.signature''',
            (uid, nickname.strip(), avatar, signature.strip()))
    log(uid, 'office_profile')


def revoke_others(uid, token):
    with db.tx() as cur:
        cur.execute('DELETE FROM sessions WHERE user_id=? AND token_hash<>?',
                    (uid, auth_service._token_hash(token)))
        count = cur.rowcount
    log(uid, 'logout_others')
    return count


def activities(uid, group, offset, include_care=True):
    db.ensure_care_tables()
    labels = {'login': LOGIN, 'guard': GUARD, 'action': ACTIONS}[group]
    if not include_care and group == 'action':
        labels = {kind: label for kind, label in labels.items() if kind not in CARE_ACTIONS}
    marks = ','.join('?' for _ in labels)
    query = f"""SELECT log_type kind, strftime('%Y-%m-%dT%H:%M:%SZ',create_time) stamp,
        CASE WHEN log_type IN ('login','login_failed') AND details LIKE 'device:%'
        THEN substr(details,8) ELSE '' END device, id FROM security_logs
        WHERE user_id=? AND log_type IN ({marks})"""
    args = [uid, *labels]
    if group == 'action':
        query += """ UNION ALL SELECT 'assessment',strftime('%Y-%m-%dT%H:%M:%SZ',create_time,'utc'),'',id
          FROM assessments WHERE user_id=? AND is_demo=0"""
        args.append(uid)
        if include_care:
            query += f""" UNION ALL SELECT 'diary',{care_service.DIARY_UTC},'',id
              FROM care_diary d WHERE user_id=?"""
            args.append(uid)
    rows = db.query(query + ' ORDER BY stamp DESC, id DESC, kind LIMIT 31 OFFSET ?', (*args, offset))
    return {'items': [{'time': r['stamp'], 'label': labels[r['kind']], 'device': r['device']}
                      for r in rows[:30]], 'more': len(rows) > 30}


def export(uid, kind):
    db.ensure_care_tables()
    if kind == 'diary':
        items = db.query('''SELECT d.id, d.created_at, d.note, d.feelings,
            i.source AS photo_source, i.assessment_id FROM care_diary d
            LEFT JOIN care_diary_images i ON i.diary_id=d.id WHERE d.user_id=? ORDER BY d.id''', (uid,))
        for entry in items:
            entry['feelings'] = care_service.saved_tags(entry['feelings'])
    else:
        items = db.query('''SELECT id,create_time,skin_score,acne_score,pore_score,redness_score,
            uniform_score,skin_type,suggestion,algorithm_version,analysis_edge,capture_source,
            frame_count,quality_flag,region_metrics FROM assessments
            WHERE user_id=? AND is_demo=0 ORDER BY id''', (uid,))
    log(uid, 'export_' + kind)
    return {kind: items}


def photos(uid, offset):
    db.ensure_care_tables()
    rows = db.query("""SELECT 'report' source,id,strftime('%Y-%m-%dT%H:%M:%SZ',create_time,'utc') stamp
        FROM assessments WHERE user_id=? AND is_demo=0 AND COALESCE(image_path,'')<>''
        UNION ALL SELECT 'diary',d.id, d.created_at FROM care_diary d
        JOIN care_diary_images i ON i.diary_id=d.id WHERE d.user_id=? AND i.source='upload'
        ORDER BY stamp DESC,id DESC,source LIMIT 13 OFFSET ?""", (uid, uid, offset))
    return {'items': rows[:12], 'more': len(rows) > 12}


def _remove_files(cur, files):
    # Never follow a legacy path outside the upload directory or delete a shared original.
    folder = Path(paths.UPLOAD_DIR).resolve()
    for name in set(files):
        if not name or cur.execute('SELECT 1 FROM assessments WHERE image_path=?', (name,)).fetchone():
            continue
        target = Path(paths.BASE_DIR) / name
        if not target.is_symlink() and target.resolve().is_relative_to(folder) and target.is_file():
            target.unlink()


def delete_photo(uid, source, record_id):
    db.ensure_care_tables()
    with db.tx() as cur:
        cur.execute('BEGIN IMMEDIATE')
        if source == 'diary':
            cur.execute("""DELETE FROM care_diary_images WHERE diary_id=? AND source='upload'
                AND diary_id IN (SELECT id FROM care_diary WHERE user_id=?)""", (record_id, uid))
            if not cur.rowcount:
                return False
        else:
            row = cur.execute('''SELECT image_path FROM assessments WHERE id=? AND user_id=?
                AND is_demo=0''', (record_id, uid)).fetchone()
            if not row or not row['image_path']:
                return False
            cur.execute('UPDATE assessments SET image_path=NULL WHERE id=? AND user_id=?', (record_id, uid))
            cur.execute('DELETE FROM care_diary_images WHERE assessment_id=?', (record_id,))
            for table in ('assessment_visual_assets','assessment_visuals'):
                if cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                    cur.execute(f'DELETE FROM {table} WHERE assessment_id=?', (record_id,))
            _remove_files(cur, [row['image_path']])
    log(uid, 'delete_photo')
    return True


def close_account(uid, password):
    with db.tx() as cur:
        cur.execute('BEGIN IMMEDIATE')
        row = cur.execute('SELECT password FROM users WHERE id=?', (uid,)).fetchone()
        if not row or not auth_service.verify_password(password, row['password'])[0]:
            return False
        files = [r[0] for r in cur.execute('SELECT image_path FROM assessments WHERE user_id=?', (uid,))]
        cur.execute('DELETE FROM assessments WHERE user_id=?', (uid,))
        cur.execute('DELETE FROM security_logs WHERE user_id=?', (uid,))
        # Sessions, diary images, care plans, identity cards and preferences cascade.
        cur.execute('DELETE FROM users WHERE id=?', (uid,))
        _remove_files(cur, files)
    return True
