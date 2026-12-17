"""Optional local UI smoke test. Start the app on localhost:8000, install Playwright and Chrome.
All account and assessment requests are intercepted in an isolated browser context.
"""
import os
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

BASE = "http://127.0.0.1:8000"
record = dict(id=7, create_time="2026-12-10 10:30:00", skin_score=76.0, acne_score=75.0,
              pore_score=72.1, redness_score=88.0, uniform_score=78.0, valid_regions=5,
              algorithm_version="cv-1.7.0", image_path=None, visuals={}, frame_count=1, quality_flag="ok")

def fixture(route):
    path = urlparse(route.request.url).path
    responses = {
        '/api/assessments': dict(items=[record], total=1, page=1),
        '/api/assessments/7': record,
        '/api/assessments/8': dict(record, id=8, acne_score=None, pore_score=None, quality_flag='partial',
                                   data_status='legacy_bad', suggestion='旧建议' * 600, image_path='missing.jpg',
                                   visuals={'native': {'image_size': [640, 480]}}),
        '/api/assessments/9': dict(record, id=9, visuals={'native': {
            'image_size': [640, 480], 'quality': {'texture': {'ok': True}},
            'acne': {'method': 'acne-yolo-v2:test', 'candidates': []},
            'regions': {'all': {'effective_pixels': 6000, 'acne': {'count': 3, 'per_megapixel': 500},
                                'pore': {'count': 2}}}}}),
        '/api/care': dict(entries=[], count=0, profile=dict(type="中性", concerns=[])),
        '/api/care/plan': dict(items=[]),
        '/api/trend': dict(points=[]),
        '/api/user/profile': dict(user=dict(id=7,username='demo')),
        '/api/user/login': dict(token='test',user=dict(id=7,username='demo')),
    }
    if path.startswith('/api/assessments/8/'):
        route.fulfill(status=404, json={'detail': '图片不存在'})
        return
    route.fulfill(json=responses.get(path, {}))

def check(page):
    errors = []
    page.on('pageerror', lambda e:errors.append(str(e)))
    page.route('**/api/**', fixture)
    page.add_init_script("""sessionStorage.setItem('faceapp.token','test');
        sessionStorage.setItem('faceapp.user',JSON.stringify({id:7,username:'demo'}));""")
    page.set_default_timeout(30000)
    def shot(name):
        print(name,page.url,errors,flush=True)
        if os.getenv('DUAL_SCREENSHOTS'):
            page.screenshot(path=str(Path(os.environ['DUAL_SCREENSHOTS'])/(name+'.png')))
    def visible(css):
        element=page.locator(css)
        element.wait_for(state='visible')
        return element
    page.context.add_cookies([dict(name='skinscope_mode',value='island',url=BASE)])
    page.goto(BASE)
    expect(page.locator('nav a')).to_have_count(2)
    shot('entry')
    page.get_by_role('link', name='专业版').click()
    visible('[data-switch-mode=island]')
    assert page.url == BASE+'/web/'
    shot('platform')
    page.locator('[data-switch-mode=island]').click()
    visible('[data-skin-action=scan]')
    shot('island')
    page.locator('.shortcuts-toggle').click()
    expect(page.locator('#isle-shortcuts')).to_be_hidden()
    page.locator('.shortcuts-toggle').click()
    expect(page.locator('[data-skin-action=scan]')).to_be_visible()
    page.locator('.view-enter').click()
    expect(page.locator('[data-switch-mode=professional]')).to_be_hidden()
    page.locator('[data-return]').click()
    page.locator('.summary-toggle').click()
    expect(page.locator('#isle-summary')).to_be_hidden()
    page.locator('.summary-toggle').click()
    visible('.district-marker.hospital').click()
    page.get_by_role('button', name='皮肤检测台', exact=True).click()
    visible('.clinic-pro')
    shot('hospital')
    page.locator('.clinic-pro').click()
    visible('.scene-return')
    page.locator('.scene-return').click()
    page.get_by_role('button', name='接待与检测记录', exact=True).click()
    visible('[data-report-record]').click()
    visible('.report-score')
    boxes=page.locator('.report-score-metrics > div').evaluate_all('(nodes)=>nodes.map(x=>x.getBoundingClientRect().top)')
    assert len(boxes)==5 and max(boxes)-min(boxes)<1
    shot('summary')
    page.locator('.professional-link').click()
    visible('[data-report-content]')
    shot('professional')
    assert 'id=7' in page.url
    visible('.scene-return').click()
    visible('.report-score')
    page.locator('.report-back').click()
    visible('[data-report-record]')
    page.goto(BASE)
    page.get_by_role('link', name='小岛版').click()
    visible('[data-port=skip]').click()
    expect(page.locator('.harbor-panel')).to_be_hidden()
    assert page.url == BASE+'/web/island.html'
    page.reload()
    visible('[data-skin-action=scan]')
    expect(page.locator('.harbor-panel')).to_be_hidden()
    visible('[data-switch-mode=professional]').click()
    visible('[data-switch-mode=island]')
    assert page.url==BASE+'/web/'
    page.goto(BASE+'/web/report/?id=7')
    page.get_by_text('简明报告',exact=True).click()
    visible('.report-score')
    page.locator('.report-back').click()
    visible('[data-report-content]')
    page.set_viewport_size({'width':1280, 'height':720})
    for path, selector in [('/web/analysis.html?record=8', '.report-score'),
                           ('/web/report/?id=8', '[data-report-content]')]:
        page.goto(BASE + path)
        visible(selector)
        expect(page.locator('[data-advice-plan]')).to_be_hidden()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), path
        if 'analysis' in path:
            expect(page.locator('[data-score=acne]')).to_have_text('—')
            tops = page.locator('.report-score-metrics > div').evaluate_all(
                '(nodes)=>nodes.map(x=>x.getBoundingClientRect().top)')
            assert len(tops)==5 and max(tops)-min(tops)<1
        shot('legacy-' + ('summary' if 'analysis' in path else 'pro'))
    page.goto(BASE + '/web/report/?id=9')
    expect(visible('[data-candidate-note]')).to_contain_text('痘痘专用模型候选')
    for tab in ('pore','pigment','acne','redness','texture','quality','care','overview'):
        visible('[data-report-tab=' + tab + ']').click()
        expect(page.locator('[data-report-tab=' + tab + ']')).to_have_attribute('aria-current', 'page')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), tab
    assert not errors, errors
    print('PASS',flush=True)

if __name__=='__main__':
    with sync_playwright() as driver:
        browser=driver.chromium.launch(channel='chrome',args=['--enable-unsafe-swiftshader'])
        check(browser.new_page(viewport={'width':1440,'height':900}))
        guest = browser.new_page(viewport={'width':1280,'height':720})
        guest.route('**/api/**', fixture)
        guest.goto(BASE+'/web/analysis.html?record=7&from=records')
        guest.get_by_text('前往登录').click()
        assert 'return=summary' in guest.url
        guest.goto(BASE)
        guest.get_by_role('link', name='小岛版').click()
        expect(guest.locator('.voyage')).to_be_visible(timeout=30000)
        expect(guest.locator('.harbor-ticket')).to_be_visible(timeout=20000)
        guest.locator('[data-port=guest]').click()
        guest.locator('[data-skin-action=scan]').click(timeout=30000)
        expect(guest.locator('.detect-login')).to_be_visible()
        expect(guest.locator('.clinic-pro')).to_be_visible()
        if os.getenv('DUAL_SCREENSHOTS'):
            guest.screenshot(path=str(Path(os.environ['DUAL_SCREENSHOTS'])/'guest.png'))
        guest.goto(BASE)
        guest.get_by_role('link', name='小岛版').click()
        guest.locator('[data-port=skip]').click(timeout=30000)
        guest.locator('.harbor-ticket [name=username]').fill('demo')
        guest.locator('.harbor-ticket [name=password]').fill('example')
        guest.locator('.harbor-ticket button[type=submit]').click()
        expect(guest.locator('.harbor-panel')).to_be_hidden()
        expect(guest.locator('.harbor-welcome')).to_contain_text('demo')
        print('Guest and arrival login flows passed')
        browser.close()
