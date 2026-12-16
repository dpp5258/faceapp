"""FastAPI 应用装配 — backend/main.py

启动方式（必须绑 0.0.0.0，否则手机连不上）：

    python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000

当前阶段只提供连通性验证接口（P2 最小版）：
    手机打开 http://<电脑IP>:8000/docs   → 可见 Swagger 接口页
    手机打开 http://<电脑IP>:8000/api/ping → 返回 server_ip 等诊断信息
"""

import mimetypes
import os
import sys
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.types import Scope

# 允许以 `python backend/main.py` 直接运行时也能 import 到项目包
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config                                   # noqa: E402
from backend.routers import ai, assessment, auth, care, care_cottage, chat, export, lighthouse, system, trend  # noqa: E402
from models.paths import FACE_LANDMARKER_PATH                  # noqa: E402

app = FastAPI(
    title="FaceApp Backend — 皮肤检测局域网服务",
    version=config.ALGORITHM_VERSION,
    description=(
        "任意远程客户端（浏览器 / App）通过局域网调用本服务完成皮肤检测。\n\n"
        "**1. 连通性**：`/api/ping` 返回 `server_ip`，核对与手机上填的一致。\n"
        "**2. 鉴权**：`/api/user/login` 拿令牌，之后的检测/历史/图片接口都在 "
        "`Authorization: Bearer <token>` 下。\n"
        "**3. 账号自助**：`PATCH /api/user/profile`、`POST /api/user/password`、"
        "`DELETE /api/assessments/{id}`。"
    ),
)

app.include_router(system.router)
app.include_router(auth.router)
app.include_router(care.router)
app.include_router(care_cottage.router)
app.include_router(chat.router)
app.include_router(lighthouse.router)
app.include_router(assessment.router)
app.include_router(ai.router)
app.include_router(trend.router)
app.include_router(export.router)

# ── 静态前端 ──────────────────────────────────────────────────────────
# 把 web/ 挂到 /web，手机/电脑打开 http://<电脑IP>:8000/web/ 即可用。
#
# 为什么由后端托管而不是另起一个 http.server：
#   页面里的 fetch('/api/...') 必须是**同源**请求，否则浏览器要 CORS 预检，
#   而本服务没有 CORS 中间件。同源托管把这个问题从源头消掉，也顺带让手机只记一个地址。
#
# 目录不存在时静默跳过：仓库里没有 web/ 的部署形态（例如只部署后端）不应启动失败。
_WEB_DIR = os.path.join(str(Path(__file__).resolve().parent.parent), 'web')
if os.path.isdir(_WEB_DIR):
    from fastapi.staticfiles import StaticFiles                  # noqa: E402

    class PlatformStaticFiles(StaticFiles):
        def file_response(self, full_path: os.PathLike, stat_result: os.stat_result,
                          scope: Scope, status_code: int = 200) -> Response:
            response = super().file_response(full_path, stat_result, scope, status_code)
            relative = Path(os.path.relpath(full_path, _WEB_DIR))
            if (relative.parts[0] in {'platform', 'account', 'detect', 'records', 'report', 'care', 'compare', 'arcade', 'lighthouse'}
                    or relative.as_posix() in {'index.html', 'landing.html', 'analysis.html', 'island.html'}):
                # HTML、主题和图表脚本需要同次更新，重用前先校验文件版本。
                response.headers['Cache-Control'] = 'no-cache'
            return response

    # ⚠️ 必须补这一行，否则岛民动画工作室在**后端托管**下一开摄像头就报
    # 「动作捕捉模型加载失败」——模型文件其实都在（实测 200 + 正确字节数）。
    #
    # 原因链：Python 3.9 的 mimetypes 不认 `.mjs`（guess_type 返回 text/plain），
    # Starlette 的 StaticFiles 直接照发 `Content-Type: text/plain`；而浏览器对
    # **ES module** 做严格 MIME 校验，类型不是 JS 就拒绝执行。于是
    #   import('./vendor/mediapipe/vision_bundle.mjs')   ← 摄像头/表情识别
    #   import('./vendor/gifenc/gifenc.mjs')            ← GIF 导出（Web Worker 里）
    # 两处都会被拦下。实测 Chrome 报：
    #   Failed to fetch dynamically imported module: /web/studio/vendor/mediapipe/vision_bundle.mjs
    #
    # 用 VSCode Live Server / npx serve 之类预览时它们自己会发 text/javascript，
    # 所以这个问题只在「按 web/README 推荐的方式，由后端托管打开」时才暴露。
    mimetypes.add_type('text/javascript', '.mjs')

    @app.get('/web/studio/face_landmarker.task', include_in_schema=False)
    def studio_face_landmarker():
        return FileResponse(FACE_LANDMARKER_PATH, media_type='application/octet-stream')

    @app.get('/web/scene.html', include_in_schema=False)
    def legacy_island(request: Request):
        query = '?' + request.url.query if request.url.query else ''
        return RedirectResponse('/web/island.html' + query, headers={'Cache-Control': 'no-cache'})

    app.mount('/web', PlatformStaticFiles(directory=_WEB_DIR, html=True), name='web')


@app.middleware("http")
async def timing_middleware(request, call_next):
    """给每个响应加 `X-Process-Time` 头，并把检测请求的耗时写进日志。

    目的：Gate 4 要求「端到端 ≤5 秒」，必须能实测，而不是靠感觉。
    日志里会打印：`[timing] POST /api/assessments 200 1.42s`
    """
    import time as _time
    t0 = _time.perf_counter()
    response = await call_next(request)
    cost = _time.perf_counter() - t0
    response.headers['X-Process-Time'] = f'{cost:.3f}'
    path = request.url.path
    if path.startswith('/api/assessments') or path.startswith('/api/user/'):
        print(f'[timing] {request.method} {path} '
              f'{response.status_code} {cost:.2f}s', flush=True)
    return response


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):             # noqa: ARG001
    """把 FastAPI 默认的 `detail: [...]` 统一成项目约定的 `{code, message, fields}`。

    否则前端要写两套解析逻辑：业务错误是对象、参数错误是数组。
    """
    fields = []
    for err in exc.errors():
        loc = [str(x) for x in err.get('loc', []) if x not in ('body', 'query', 'header')]
        fields.append({'field': '.'.join(loc) or '-', 'message': err.get('msg', '')})
    first = fields[0] if fields else {'field': '-', 'message': '请求参数不合法'}
    return JSONResponse(status_code=422, content={
        'detail': {
            'code': 'VALIDATION_ERROR',
            'message': f"参数错误：{first['field']} {first['message']}".strip(),
            'fields': fields,
        }
    })


@app.get("/", include_in_schema=False)
def root():
    """Open the platform home, or show connection info in backend-only deployments."""
    destination = '/web/' if os.path.isdir(_WEB_DIR) else '/connect/'
    return RedirectResponse(destination, headers={'Cache-Control': 'no-cache'})


@app.get("/connect/", include_in_schema=False)
def connection_page():
    """Show LAN connection diagnostics and the homepage link."""
    from backend import qr as qr_mod
    from fastapi.responses import HTMLResponse
    info = qr_mod.payload()
    others = info['all_ips'][1:]

    if info['reachable']:
        primary = ('<a class="btn wide" href="/web/">打开 SkinScope</a>'
                   '<div class="muted" style="margin-top:10px;text-align:center">'
                   '手机与电脑需连同一个 Wi-Fi。</div>')
    else:
        primary = ('<div class="muted" style="margin-top:14px">'
                   '当前探测到的地址不在内网范围，手机可能连不上。'
                   '请确认电脑连的是手机所在的那个 Wi-Fi，再照下面的地址手动输入。</div>')

    return HTMLResponse(f"""<!doctype html><html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FaceApp 连接信息</title>
<style>
 body{{margin:0;padding:24px;background:#f6f1e8;color:#3d3228;
      font-family:system-ui,-apple-system,"Noto Sans CJK SC",sans-serif;line-height:1.7}}
 .card{{background:#fffdf8;border:1px solid #e3d8c7;border-radius:16px;padding:20px;
        max-width:520px;margin:0 auto}}
 h1{{font-size:18px;margin:0 0 4px}} .muted{{color:#8a7a66;font-size:13px}}
 .addr{{font-size:23px;font-weight:700;color:#8a5a2b;margin:14px 0;word-break:break-all;
        font-family:ui-monospace,Consolas,monospace;background:#f3ead9;padding:12px;
        border-radius:10px;text-align:center}}
 .row{{display:flex;gap:10px;flex-wrap:wrap;margin-top:16px}}
 a.btn{{flex:1;min-width:140px;text-align:center;text-decoration:none;padding:12px;
        border-radius:12px;background:#8a5a2b;color:#fff;font-weight:600;font-size:14px}}
 a.wide{{display:block;flex:none;width:100%;font-size:16px;padding:16px;margin-top:18px}}
 a.ghost{{background:#f3ead9;color:#8a5a2b}}
 ol{{padding-left:20px;margin:10px 0;font-size:14px}} li{{margin:4px 0}}
 .tag{{font-size:12px;color:#8a7a66;margin-top:12px;word-break:break-all}}
</style></head><body><div class="card">
<h1>连接这台电脑</h1>
<div class="muted">电脑当前的局域网地址（DHCP 换过 IP 时，以这里为准）</div>
<div class="addr">{info['server_ip']}:{info['port']}</div>
{primary}
<ol>
<li>或在浏览器里直接打开 <b>{info['web_url']}</b></li>
<li>登录（演示账号 <b>demo / demo123456</b>；没有就用自己注册的）</li>
</ol>
<div class="row">
  <a class="btn ghost" href="/api/qr.png">二维码图片</a>
</div>
<div class="tag">其他网卡（不要填这些）：{', '.join(others) if others else '无'}</div>
</div></body></html>""")


@app.on_event("startup")
def warm_up_model():
    """启动时：预加载 FaceLandmarker + 打印连接二维码。

    加载失败不阻断启动——真正检测时会再懒加载一次并返回明确错误，
    这样连通性（/api/ping）始终可用，便于排查。
    """
    # 先打印二维码：这是用户最需要的信息，不该被模型加载阻塞或影响
    try:
        from backend import qr as qr_mod
        qr_mod.print_terminal_qr(port=config.PORT)
    except Exception as e:                                   # noqa: BLE001
        print(f'[startup] 二维码打印失败（不影响使用）: {e}')
    # 顺手清掉过期会话：sessions 只增不减的话，长期运行会积一堆死行。
    # 令牌已落库，所以这里清理**不会**影响任何正在登录的用户。
    try:
        from services import auth_service
        removed = auth_service.purge_expired_tokens()
        print(f'[startup] 清理过期会话 {removed} 条')
    except Exception as e:                                   # noqa: BLE001
        print(f'[startup] ⚠️ 清理过期会话失败（不影响启动）: {e}')
    try:
        from services import assessment_service as svc
        svc.get_detector()
        print("[startup] FaceLandmarker 预热完成")
    except Exception as e:                       # noqa: BLE001
        print(f"[startup] ⚠️ 模型预热失败（不影响 /api/ping）: {e}")
    try:
        from features.skin_analysis import native_skin
        config.load_env()
        print(f'[startup] 有效皮肤掩膜: {native_skin.warm_up_face_parser()}')
    except Exception as e:                       # noqa: BLE001
        print(f'[startup] 人脸语义分割不可用，检测保留关键点掩膜: {e}')


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.HOST, port=config.PORT)
