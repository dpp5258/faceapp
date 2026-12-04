"""采集口径落库契约 — tests/test_capture_protocol.py

（原文件名 test_mobile_contract.py：手机端已归档到 tag mobile-v0.5.0，
 但这条契约与客户端是谁无关 —— 多帧摘要必须记 frame_count，不能冒充单帧。）
"""
from models import db
from scripts import create_tables
from services import history_service


def test_history_summary_includes_capture_protocol(tmp_path, monkeypatch):
    path = str(tmp_path / 'mobile.db')
    create_tables.create_all(path)
    monkeypatch.setattr(db, 'DB_PATH', path)
    db.execute("INSERT INTO users (id, username, password, status) VALUES (1, 'test', 'hash', 'approved')")
    db.execute("""INSERT INTO assessments (user_id, skin_score, frame_count,
        capture_source, analysis_edge, algorithm_version, is_demo)
        VALUES (1, 67, 3, 'mobile', 1200, 'cv-1.3.0', 0)""")
    item = history_service.list_assessments(1)['items'][0]
    assert item['frame_count'] == 3
    assert item['capture_source'] == 'mobile'
    assert item['analysis_edge'] == 1200
