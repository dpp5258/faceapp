"""Run python -m scripts.check_dual_care with Chrome, Playwright and the local web app.
All API traffic is intercepted. User and care requests use FastAPI with a disposable DB.
"""
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import cv2
import numpy as np
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from backend.main import app
from models import db
from scripts import create_tables
from scripts.check_dual_mode import BASE, record
from services import auth_service


def check(browser):
    client = TestClient(app)
    for user in ('alice', 'bob'):
        auth_service.register(user, 'test-password')
    uid = db.query_one("SELECT id FROM users WHERE username='alice'")['id']
    db.execute("INSERT INTO assessments (id,user_id,image_path,suggestion) VALUES (7,?,?,?)",
               (uid, 'uploads/example.jpg', '- 晚间记录肌肤感受'))
    monday = date.today() - timedelta(days=date.today().weekday())
    db.execute("INSERT INTO care_plan_tasks (user_id,week_start,text,request_id) VALUES (?,?,?,?)",
               (uid, (monday - timedelta(days=7)).isoformat(), '记录本周感受', 'past'))
    report = dict(record, image_path='example.jpg', suggestion='- 晚间记录肌肤感受')
    png = cv2.imencode('.png', np.full((64, 64, 3), (86, 125, 190), dtype=np.uint8))[1].tobytes()

    def dispatch(route):
        request = route.request
        url = urlsplit(request.url)
        if url.path == '/api/assessments/spatial-compare':
            return route.fulfill(json=dict(records=[
                dict(id=n, size=[64,64], image=True, layers={}, date='2026-12-10') for n in (7,8)
            ], registration={}, reasons=['evidence_missing']))
        if url.path in ('/api/assessments/7/image', '/api/assessments/8/image'):
            return route.fulfill(body=png, content_type='image/png')
        if url.path == '/api/assessments/7':
            return route.fulfill(json=report)
        if url.path == '/api/assessments':
            return route.fulfill(json=dict(items=[report], page=1, size=20, total=1))
        if url.path == '/api/trend':
            return route.fulfill(json=dict(points=[]))
        if not url.path.startswith(('/api/user/', '/api/care', '/api/office')):
            return route.fulfill(json={})
        headers = {k:v for k,v in request.headers.items() if k in ('authorization','content-type','user-agent')}
        result = client.request(request.method, url.path+'?'+url.query, content=request.post_data_buffer, headers=headers)
        if result.is_error:
            print(url.path, result.status_code, result.text[:200], flush=True)
        route.fulfill(body=result.content, status=result.status_code,
                      content_type=result.headers.get('content-type', 'application/json'))

    page = browser.new_page(viewport={'width':1440,'height':900}, service_workers='block')
    page.route('**/api/**', dispatch)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.set_default_timeout(12000)
    at = page.locator

    def shot(name):
        print(name, page.url, errors, flush=True)
        if os.getenv('DUAL_SCREENSHOTS'):
            page.screenshot(path=Path(os.environ['DUAL_SCREENSHOTS']) / (name + '.png'), animations='disabled')

    def login(name):
        at('#username').fill(name)
        at('#password').fill('test-password')
        at('#auth-submit').click()

    try:
        page.goto(BASE + '/web/records/?view=plan&record=7')
        at('#records-status a').click()
        login('alice')
        at('[name=suggestion]').select_option('1')
        expect(at('[name=task]')).to_have_value('晚间记录肌肤感受')
        at('.care-plan-create button').click()
        expect(at('[data-plan-count]')).to_contain_text('0/1')
        at('[data-plan-history]').click()
        at('.care-history-actions button').click()
        expect(at('.care-history-actions button')).to_have_text('已复制到本周')
        at('[data-plan-back]').click()
        at('.care-plan-item input[type=checkbox]').first.check()
        expect(at('[data-plan-count]')).to_contain_text('1/2')
        at('.care-plan-item summary').first.click()
        at('.care-plan-item input[name=note]').first.fill('已记录')
        at('.care-plan-item button').first.click()
        expect(at('.care-plan-item summary').first).to_have_text('已记录')
        at('.care-plan-item a').click()
        at('[data-report-tab=care]').click()
        at('[data-advice-plan]').click()
        expect(at('[data-plan-count]')).to_contain_text('1/2')
        shot('care-plan')
        at('#show-diary').click()
        at('#open-diary').click()
        at('#diary-note').fill('本地照片')
        at('[name=photo]').set_input_files(dict(name='test.png', mimeType='image/png', buffer=png))
        expect(at('[data-photo-preview]')).to_be_visible()
        shot('care-compose')
        at('#save-diary').click()
        expect(at('.diary-photo img')).to_be_visible()
        at('#open-diary').click()
        expect(at('[data-photo-preview]')).to_be_hidden()
        at('[data-pick-record]').click()
        at('[name=assessment]').select_option('7')
        expect(at('[data-photo-preview]')).to_be_visible()
        at('#save-diary').click()
        expect(at('.diary-photo img')).to_have_count(2)
        at('.diary-photo button').first.click()
        expect(at('#diary-zoom img')).to_be_visible()
        at('#diary-zoom button').click()
        shot('care-diary')
        at('.diary-info a').click()
        at('.scene-return').click()
        expect(at('.diary-photo img')).to_have_count(2)
        at('#open-diary').click()
        long_note = '护理记录' * 125
        at('#diary-note').fill(long_note)
        at('[name=photo]').set_input_files(dict(name='test.png', mimeType='image/png', buffer=png))
        at('#save-diary').click()
        expect(at('#diary-message')).to_contain_text('300 字')
        at('[data-clear-photo]').click()
        at('#save-diary').click()
        expect(at('#diary-list')).to_contain_text(long_note)
        page.goto(BASE + '/web/account/?view=profile')
        at('#skin-type').select_option('混合性')
        at('#profile-concerns input[value=泛红]').check()
        at('#skin-profile button').click()
        expect(at('#profile-message')).to_contain_text('已保存')
        expect(at('#profile-diary')).to_contain_text('3 篇')
        shot('care-profile')
        at('#office-link').click()
        at('.care-identity').wait_for(state='visible', timeout=20000)
        expect(at('.care-identity')).to_contain_text('混合性')
        at('[data-pro-care]').click()
        expect(at('#skin-type')).to_have_value('混合性')
        page.goto(BASE + '/web/island.html?care=profile')
        at('.care-identity').wait_for(state='visible', timeout=20000)
        expect(at('.care-identity')).to_contain_text('混合性')
        expect(at('.care-identity')).to_contain_text('泛红')
        at('[data-care-tab=diary]').click()
        expect(at('.care-print img')).to_have_count(2)
        expect(at('[data-care-entries]')).to_contain_text(long_note)
        at('[data-write]').click()
        at('[name=note]').fill('来自木屋的日记')
        at('.care-diary-layout button[type=submit]').click()
        expect(at('[data-care-entries]')).to_contain_text('来自木屋的日记')
        at('[data-care-tab=plan]').click()
        expect(at('[data-plan-count]')).to_contain_text('1/2')
        expect(at('.care-plan-item summary').first).to_have_text('已记录')
        at('.care-plan-item input[type=checkbox]:not(:checked)').check()
        expect(at('[data-plan-count]')).to_contain_text('2/2')
        page.goto(BASE + '/web/')
        expect(at('#home-plan')).to_contain_text('2 / 2')
        shot('care-home')
        at('#home-diary').click()
        expect(at('#diary-list')).to_contain_text('来自木屋的日记')
        at('#cottage-link').click()
        at('[data-care-entries]').wait_for(state='visible', timeout=20000)
        expect(at('[data-care-entries]')).to_contain_text('来自木屋的日记')
        at('[data-pro-care]').click()
        expect(at('#diary-list')).to_contain_text('来自木屋的日记')

        page.goto(BASE + '/web/account/')
        at('[name=avatar][value=fox]').check()
        at('#nickname').fill('海风')
        at('#signature').fill('今天去海边散步')
        at('#card-form button').click()
        expect(at('#member-name')).to_have_text('海风')
        shot('member-card')
        at('skin-theme-toggle button').click()
        expect(at('html')).to_have_attribute('data-theme','dark')
        shot('member-dark')
        at('skin-theme-toggle button').click()
        at('#office-link').click()
        at('.mill-pass').wait_for(state='visible', timeout=20000)
        expect(at('.mill-pass')).to_contain_text('海风')
        expect(at('.mill-pass')).to_contain_text('今天去海边散步')
        at('.mill-account').click()
        expect(at('#nickname')).to_have_value('海风')
        at('[data-setting-panel=account] summary').click()
        at('#phone').fill('13800000000')
        at('#name-form button').click()
        expect(at('#name-message')).to_contain_text('已保存')
        page.reload()
        expect(at('#phone')).to_have_value('13800000000')
        at('[data-setting=activity]').click()
        expect(at('#activity-list')).to_contain_text('登录成功')
        at('[data-log=action]').click()
        expect(at('#activity-list')).to_contain_text('手机号')
        shot('member-activity')
        at('[data-log=guard]').click()
        expect(at('#activity-status')).to_contain_text('还没有')
        at('#office-link').click()
        at('.mill-paper header').wait_for(state='visible', timeout=20000)
        expect(at('.mill-paper header')).to_contain_text('活动纪事')
        expect(at('.mill-filters [data-do=guard]')).to_have_attribute('aria-pressed','true')
        at('.mill-account').click()
        expect(at('[data-setting=activity]')).to_have_attribute('aria-pressed','true')
        expect(at('[data-log=guard]')).to_have_attribute('aria-pressed','true')
        page.goto(BASE + '/web/island.html?office=1&section=security')
        at('.mill-account').click()
        expect(at('#session-list')).to_contain_text('当前会话')
        at('.scene-return').click()
        at('.mill-paper header').wait_for(state='visible', timeout=20000)
        expect(at('.mill-paper header')).to_contain_text('账号安全')
        assert not any(c['name'] == 'skinscope_mode' for c in page.context.cookies())
        extra = client.post('/api/user/login',json={'username':'alice','password':'test-password'}).json()['token']
        page.goto(BASE + '/web/account/?view=security')
        expect(at('#session-list .account-row')).to_have_count(2)
        shot('member-security')
        page.once('dialog', lambda dialog: dialog.accept())
        at('#logout-others').click()
        expect(at('#session-list .account-row')).to_have_count(1)
        assert client.get('/api/office',headers={'Authorization':'Bearer '+extra}).status_code == 401
        at('[data-setting-panel=security] summary').click()
        at('#old-password').fill('test-password')
        at('#new-password').fill('test-password-2')
        at('#new-confirm').fill('test-password-2')
        at('#password-form button').click()
        expect(at('#password-message')).to_have_attribute('data-ok', 'true')
        expect(at('#session-list .account-row')).to_have_count(1)
        page.once('dialog', lambda dialog: dialog.accept())
        at('#switch-account').click()
        login('bob')
        expect(at('#member-name')).to_have_text('bob')
        expect(at('#card-form fieldset')).to_be_enabled()
        expect(at('#nickname')).to_have_value('')
        expect(at('#phone')).to_have_value('')
        page.goto(BASE + '/web/records/?view=diary')
        expect(at('#diary-list')).to_contain_text('还没有护理日记')
        at('#show-plan').click()
        expect(at('[data-plan-items]')).to_contain_text('这周还没有')
        page.goto(BASE + '/web/account/')
        at('#logout').click()
        expect(at('#auth')).to_be_visible()
        pair = '/web/compare/?first=7&second=8&from=clinic-records'
        page.goto(BASE + pair)
        at('#compare-status a').click()
        login('bob')
        expect(at('#compare-report-links a')).to_have_count(2)
        assert page.url == BASE + pair
        at('#compare-report-links a').first.click()
        expect(at('.scene-return')).to_contain_text('返回影像对比')
        at('.scene-return').click()
        expect(at('#compare-report-links a')).to_have_count(2)
        assert page.url == BASE + pair
        expect(at('.scene-return')).to_contain_text('返回小岛医院记录')
        assert not errors, errors
        print('PASS: cross-mode care, identity, sessions, activities and return paths', flush=True)
    except Exception:
        shot('care-failed')
        raise


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder, patch.object(db, 'DB_PATH', str(Path(folder)/'care.db')):
        create_tables.create_all(db.DB_PATH)
        with sync_playwright() as driver:
            browser = driver.chromium.launch(channel='chrome', args=['--enable-unsafe-swiftshader'])
            check(browser)
            browser.close()
