"""FastAPI 应用装配 — backend/main.py

启动方式（必须绑 0.0.0.0，否则手机连不上）：

    python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000

当前阶段只提供连通性验证接口（P2 最小版）：
    手机打开 http://<电脑IP>:8000/docs   → 可见 Swagger 接口页
    手机打开 http://<电脑IP>:8000/api/ping → 返回 server_ip 等诊断信息
"""

import os
import sys
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

# 允许以 `python backend/main.py` 直接运行时也能 import 到项目包
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config                                   # noqa: E402
from backend.routers import ai, assessment, auth, export, system, trend  # noqa: E402

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')

app = FastAPI(
    title="FaceApp Backend — 皮肤检测局域网服务",
    version=config.ALGORITHM_VERSION,
    description=(
        "手机端（Flutter）通过局域网调用本服务完成皮肤检测。\n\n"
        "**1. 连通性**：`/api/ping` 返回 `server_ip`，核对与手机上填的一致。\n"
        "**2. 鉴权**：`/api/user/login` 拿令牌，之后的检测/历史/图片接口都在 "
        "`Authorization: Bearer <token>` 下。\n"
        "**3. 手机测试页**：手机浏览器打开 `/app`（内含登录 + 拍照 + 评分）。"
    ),
)

app.include_router(system.router)
app.include_router(auth.router)
app.include_router(assessment.router)
app.include_router(ai.router)
app.include_router(trend.router)
app.include_router(export.router)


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
    """扫码落地页：手机用系统相机扫终端/网页上的二维码后会打开这里。

    两个目的，按优先级：
      1. **「在 App 中打开」** —— 跳 `faceapp://connect?host=..&port=..`，
         App 收到后把地址直接预填好，用户不用手输（扫码直连）。
      2. 万一没装 App，页面上仍然大字写着「主机:端口」，可以照着手填。

    为什么不用 JS 自动跳转：自定义 scheme 无人响应时，部分浏览器/ROM 会弹
    「无法打开页面」之类的对话框，比"少点一下"更让人困惑。一次点击更可预期。
    """
    from backend import qr as qr_mod
    from fastapi.responses import HTMLResponse
    info = qr_mod.payload()
    others = info['all_ips'][1:]
    deep_link = info.get('deep_link')

    if deep_link:
        primary = (f'<a class="btn wide" href="{deep_link}">在 App 中打开（自动填入地址）</a>'
                   '<div class="muted" style="margin-top:10px;text-align:center">'
                   '没装 App？照下面的地址手动填写即可。</div>')
    else:
        primary = ('<div class="muted" style="margin-top:14px">当前地址不在内网范围，'
                   '无法扫码直连，请在 App 里手动填写下面的地址。</div>')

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
<li>手动填写时：电脑地址 <b>{info['server_ip']}</b>，端口 <b>{info['port']}</b></li>
<li>登录（演示账号 <b>demo / demo123456</b>）</li>
</ol>
<div class="row">
  <a class="btn ghost" href="/app">直接用网页版</a>
  <a class="btn ghost" href="/api/qr.png">二维码图片</a>
</div>
<div class="tag">其他网卡（不要填这些）：{', '.join(others) if others else '无'}</div>
</div></body></html>""")


@app.get("/app", include_in_schema=False)
def mobile_test_page():
    """手机端极简测试页：拍照 → 上传 → 展示分数（自包含，不依赖任何 CDN）。"""
    return FileResponse(os.path.join(STATIC_DIR, 'index.html'),
                        media_type='text/html')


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
    try:
        from services import assessment_service as svc
        svc.get_detector()
        print("[startup] FaceLandmarker 预热完成")
    except Exception as e:                       # noqa: BLE001
        print(f"[startup] ⚠️ 模型预热失败（不影响 /api/ping）: {e}")


# 注意：这里**不能**再定义一个 `@app.get("/")`。
# 之前有一份返回 JSON 的重复定义排在 HTML 落地页之后，FastAPI 按注册顺序匹配，
# 后注册的那个永远不可达 —— 死代码，已删除。机器可读的连接信息在 `/api/connection`。


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.HOST, port=config.PORT)
