"""Desktop privacy checks. Run python -m scripts.check_dual_guard with the local app.
Chrome uses a synthetic video device only. API writes are routed to a disposable database.
"""
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from backend.main import app
from models import db
from scripts import create_tables
from scripts.check_dual_mode import BASE, fixture
from services import auth_service


def check(browser):
    client = TestClient(app)
    auth_service.register('guard', 'demo-password')
    auth = client.post('/api/user/login', json={'username':'guard','password':'demo-password'}).json()
    errors = []

    def dispatch(route):
        request = route.request
        url = urlsplit(request.url)
        if url.path == '/api/assessments/spatial-compare':
            return route.fulfill(status=404,json={'detail':'No fixture images'})
        if not url.path.startswith(('/api/office', '/api/user/', '/api/lighthouse/')):
            return fixture(route)
        headers = {k:v for k,v in request.headers.items() if k in ('authorization','content-type')}
        result = client.request(request.method, url.path+'?'+url.query, content=request.post_data_buffer, headers=headers)
        route.fulfill(body=result.content, status=result.status_code, content_type='application/json')

    context = browser.new_context(viewport={'width':1440,'height':900}, service_workers='block')
    context.route('**/api/**',dispatch)
    context.add_init_script("""
        window.offset = 0;
        const clock = Date.now;
        Date.now = () => clock() + window.offset;
        window.people = 1;
        window.cameraTracks = [];
        window.collisions = 0;
        // Use a synthetic canvas stream. No camera permission or physical device is needed.
        navigator.mediaDevices.getUserMedia = async config => {
          if (cameraTracks.some(t => t.readyState === 'live')) collisions++;
          if (window.denyCamera) throw new DOMException('denied','NotAllowedError');
          const canvas = document.createElement('canvas');
          canvas.width = 640; canvas.height = 480;
          const ctx = canvas.getContext('2d');
          const stream = canvas.captureStream(12);
          const track = stream.getVideoTracks()[0];
          const timer = setInterval(() => {
            if (track.readyState !== 'live') { clearInterval(timer); return; }
            ctx.fillStyle = '#426e84';
            ctx.fillRect(0,0,640,480);
            ctx.fillStyle = '#fff';
            ctx.fillText('Synthetic frame ' + Date.now(), 10, 24);
          }, 85);
          cameraTracks.push(...stream.getVideoTracks());
          return stream;
        };
    """)
    page = context.new_page()
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.set_default_timeout(20000)
    at = page.locator

    def shot(name):
        print(name, page.url, errors, flush=True)
        if os.getenv('DUAL_SCREENSHOTS'):
            page.screenshot(path=Path(os.environ['DUAL_SCREENSHOTS'])/(name+'.png'), animations='disabled')

    def active():
        page.wait_for_function("() => !document.documentElement.dataset.guard && document.getElementById('guard-count')?.textContent.includes('人')")
        assert page.evaluate("cameraTracks.filter(t => t.readyState==='live').length") == 1
        assert page.evaluate('collisions') == 0

    def unlock(password='demo-password'):
        at('#guard-password').fill(password)
        at('#guard-unlock button[type=submit]').click()

    try:
        page.goto(BASE+'/web/')
        expect(at('[data-switch-mode=island]')).to_be_visible()
        expect(at('.nav-privacy')).to_have_count(0)
        assert page.evaluate('cameraTracks.length') == 0
        page.evaluate("""auth => {
            sessionStorage.setItem('faceapp.token',auth.token);
            sessionStorage.setItem('faceapp.user',JSON.stringify(auth.user));
        }""", auth)
        page.goto(BASE+'/web/island.html')
        at('.district-marker.lighthouse').click()
        at('#guard-panel [data-mode=strict]').click()
        expect(at('#guard-panel [data-mode=strict]')).to_have_attribute('aria-pressed','true')
        shot('privacy-panel')
        at('#guard-toggle').click()
        # Exercise the real local MediaPipe bundle, WASM and model with the synthetic camera.
        active()
        expect(at('#guard-count')).to_have_text('0 人')
        at('#guard-close').click()
        shot('privacy-live')
        # Feed deterministic counts through the real camera loop for timed risk transitions.
        context.route('**/vision_bundle.mjs*',lambda route: route.fulfill(content_type='text/javascript',body="""
          export const FilesetResolver = {forVisionTasks: async () => ({})};
          export const FaceLandmarker = {createFromOptions: async (_, config) => ({
            detectForVideo: () => ({faceBlendshapes:[],facialTransformationMatrixes:[],faceLandmarks:Array(config.numFaces===4 ? window.people : 0).fill([])}),
            close() {}
          })};
        """))
        page.goto(BASE+'/web/records/')
        active()
        page.evaluate("document.getElementById('confirm-delete').showModal()")
        page.evaluate('people = 2')
        expect(at('#guard-count')).to_have_text('2 人')
        page.evaluate('offset += 6000')
        expect(at('#guard-toast')).to_contain_text('多人')
        page.evaluate('offset += 5000')
        expect(at('#guard-warning')).to_be_visible()
        page.evaluate('offset += 5000')
        expect(at('html')).to_have_attribute('data-guard','blur')
        expect(at('#confirm-delete')).to_have_css('filter','blur(14px)')
        page.evaluate('offset += 16000')
        expect(at('#guard-lock')).to_be_visible()
        expect(at('#confirm-delete')).to_be_hidden()
        page.reload()
        expect(at('#guard-lock')).to_be_visible()
        expect(at('main')).to_be_hidden()
        assert page.evaluate('cameraTracks.length') == 0
        unlock('wrong')
        expect(at('#guard-unlock-error')).to_contain_text('密码不正确')
        shot('privacy-lock')
        unlock()
        active()
        page.evaluate('people = 0')
        expect(at('#guard-count')).to_have_text('0 人')
        page.evaluate('offset += 11000')
        expect(at('html')).to_have_attribute('data-guard','blur')
        page.evaluate('people = 1')
        expect(at('#guard-count')).to_have_text('1 人')
        page.evaluate('offset += 5500')
        active()
        print('notice, warning, blur, reload, password and recovery passed',flush=True)
        page.goto(BASE+'/web/detect/')
        active()
        at('#camera-mode').click()
        at('#open-camera').click()
        expect(at('#take-burst')).to_be_visible()
        expect(at('#guard-status')).to_contain_text('已暂停')
        expect(at('#guard-badge')).to_be_hidden()
        shot('privacy-handoff')
        at('#take-burst').click()
        expect(at('#photo-preview')).to_be_visible()
        active()
        at('#upload-mode').click()
        at('#camera-mode').click()
        at('#open-camera').click()
        expect(at('#take-burst')).to_be_visible()
        at('#upload-mode').click()
        active()
        at('[data-switch-mode=island]').click()
        active()
        at('.district-marker.lighthouse').click()
        expect(at('#guard-settings [data-mode=strict]')).to_have_attribute('aria-pressed','true')
        at('#guard-now').click()
        expect(at('#guard-lock')).to_be_visible()
        page.goto(BASE+'/web/island.html?care=diary')
        expect(at('#guard-lock')).to_be_visible()
        unlock()
        active()
        at('.district-dialog .district-close').click()
        at('.district-marker.hospital').click()
        page.get_by_role('button', name='皮肤检测台',exact=True).click()
        at('.clinic-sources [data-camera]').click()
        expect(at('.clinic-sources [data-shoot]')).to_be_visible()
        expect(at('#guard-status')).to_contain_text('已暂停')
        at('.clinic-sources [data-cancel]').click()
        active()
        for path, start, stop in [('studio/','#camera-button','#camera-button'),
                                  ('arcade/blink/','#use-camera','#stop-round')]:
            page.goto(BASE+'/web/'+path)
            active()
            at(start).click()
            expect(at('#guard-status')).to_contain_text('已暂停')
            expect(at('#camera-state')).to_contain_text('寻找人脸')
            at(stop).click()
            active()
            print(path,'handoff passed',flush=True)
        page.goto(BASE+'/web/compare/?first=7&second=8')
        active()
        page.goto(BASE+'/web/account/?view=security')
        active()
        other = context.new_page()
        other.goto(BASE+'/web/detect/')
        other.locator('#camera-mode').click()
        other.locator('#open-camera').click()
        expect(other.locator('#take-burst')).to_be_visible()
        expect(at('html')).to_have_attribute('data-guard','covered')
        other.locator('#upload-mode').click()
        active()
        other.close()
        page.evaluate("cameraTracks.at(-1).dispatchEvent(new Event('ended'))")
        expect(at('#guard-lock')).to_be_visible()
        unlock()
        expect(at('#guard-status')).to_have_text('已暂停')
        page.goto(BASE+'/web/island.html')
        at('.district-marker.lighthouse').click()
        at('#guard-toggle').click()
        active()
        at('#guard-toggle').click()
        expect(at('#guard-status')).to_have_text('已暂停')
        page.goto(BASE+'/web/report/?id=7')
        expect(at('#guard-status')).to_have_text('已暂停')
        assert page.evaluate('cameraTracks.length') == 0
        page.goto(BASE+'/web/island.html')
        at('.district-marker.lighthouse').click()
        page.evaluate('window.denyCamera = true')
        at('#guard-toggle').click()
        expect(at('#guard-message')).to_contain_text('没有摄像头权限')
        events = client.get('/api/office/activities?group=guard',
                            headers={'Authorization':'Bearer ' + auth['token']}).json()['items']
        assert len(events) >= 5
        at('#guard-close').click()
        page.goto(BASE+'/web/account/')
        at('#logout').click()
        expect(at('#auth')).to_be_visible()
        expect(at('#guard-status')).to_have_text('未开启')
        page.goto(BASE+'/web/island.html')
        at('.district-marker.lighthouse').click()
        expect(at('#guard-settings [data-mode=standard]')).to_have_attribute('aria-pressed','true')
        assert page.evaluate('cameraTracks.length') == 0
        assert not errors, errors
        print('PASS: guard on both surfaces, handoff, manual pause and denial',flush=True)
    except Exception:
        shot('privacy-failed')
        print(page.evaluate('cameraTracks.map(t=>t.readyState)'))
        print(at('#guard-message').all_text_contents(),at('#guard-status').all_text_contents(),flush=True)
        raise


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder, patch.object(db,'DB_PATH',str(Path(folder)/'guard.db')):
        create_tables.create_all(db.DB_PATH)
        with sync_playwright() as driver:
            browser = driver.chromium.launch(channel='chrome',args=[
                '--use-fake-device-for-media-stream','--enable-unsafe-swiftshader'])
            check(browser)
            browser.close()
