"""连接二维码 — backend/qr.py

解决一个反复出现的麻烦：**电脑 DHCP 换 IP 后，手机上存的地址就失效了**，
用户还得回来查 IP、手输。

方案：
  · 二维码内容 = `http://<当前局域网IP>:<端口>`（每次请求实时计算，永远是最新 IP）
  · 三种呈现：终端 ASCII（启动时直接看）、PNG（网页/图片）、SVG（矢量，任意缩放）
  · 手机用**系统相机**扫 → 打开落地页（`/`）→ 点「在 App 中打开」→ App 自动填好地址

**App 内没有扫码入口**：`mobile_scanner` 会带来 +6.6MB 的 Google 依赖，
且默认走 Google Play 服务识别，国内多数机型没有 GMS（见 `22` 号文档）。
扫码交给系统相机，App 只用深链接收结果 —— 不引依赖、不要相机权限。

只编码局域网地址，**不含任何令牌或密码**，所以接口不需要鉴权。
"""

from __future__ import annotations

import io
import re
import sys
from typing import Optional

from backend.routers.system import _all_ipv4, _primary_lan_ip


def current_host() -> str:
    """当前对外可达的局域网 IP（与 /api/ping 的 server_ip 一致）。"""
    return _primary_lan_ip()


def connection_url(host: Optional[str] = None, port: int = 8000) -> str:
    return f'http://{host or current_host()}:{port}'


# --------------------------- 扫码直连（深链） ---------------------------
# 落地页上的「在 App 中打开」按钮跳这个 scheme，App 收到后只**预填**地址。
#
# 自定义 scheme 没有归属验证，任何网页都能唤起，所以 App 侧
# （`mobile/lib/core/connect_link.dart`）只接受**内网 IPv4**，
# 免得恶意页面把用户引到公网服务器上骗密码。
#
# 这里的白名单必须与 Dart 侧完全一致 —— 由
# `tests/fixtures/private_ip_cases.json` 这一份用例表同时约束两边，
# 改任何一边而没改另一边，两边的测试都会红。
DEEP_LINK_SCHEME = 'faceapp'
DEEP_LINK_HOST = 'connect'

_IPV4_RE = re.compile(r'^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$')


def is_private_ipv4(host: str) -> bool:
    """内网 / 非路由 IPv4：10/8、172.16/12、192.168/16、100.64/10、169.254/16。"""
    m = _IPV4_RE.match(host or '')
    if not m:
        return False
    octets = [int(g) for g in m.groups()]
    if any(o > 255 for o in octets):
        return False
    a, b = octets[0], octets[1]
    return (
        a == 10
        or (a == 172 and 16 <= b <= 31)
        or (a == 192 and b == 168)
        or (a == 100 and 64 <= b <= 127)
        or (a == 169 and b == 254)
    )


def deep_link(host: Optional[str] = None, port: int = 8000) -> str:
    """`faceapp://connect?host=<内网IP>&port=<端口>`（不含任何凭据）。"""
    return (f'{DEEP_LINK_SCHEME}://{DEEP_LINK_HOST}'
            f'?host={host or current_host()}&port={port}')


def payload() -> dict:
    """给客户端用的连接信息（也可以直接渲染成文字）。"""
    host = current_host()
    linkable = is_private_ipv4(host)
    return {
        'server_ip': host,
        'all_ips': _all_ipv4(),
        'port': 8000,
        'url': connection_url(host),
        'deep_link': deep_link(host) if linkable else None,
        'deep_linkable': linkable,
        'hint': ('手机与电脑需在同一 Wi-Fi；扫二维码后点「在 App 中打开」可自动填好地址。'
                 if linkable else
                 '手机与电脑需在同一 Wi-Fi；当前地址不在内网范围，请在 App 中手动填写。'),
    }


def _qr(text: str):
    import segno
    return segno.make(text, error='m')


def png_bytes(text: Optional[str] = None, scale: int = 8) -> bytes:
    """生成 PNG 字节（白底黑码，便于任何背景上都能扫）。"""
    qr = _qr(text or connection_url())
    buf = io.BytesIO()
    qr.save(buf, kind='png', scale=scale, border=2, dark='black', light='white')
    return buf.getvalue()


def svg_text(text: Optional[str] = None) -> str:
    """SVG 文本。注意 segno 的 svg writer 写出的是 **bytes**，
    必须用 BytesIO 接收再解码（用 StringIO 会抛 TypeError）。"""
    qr = _qr(text or connection_url())
    buf = io.BytesIO()
    qr.save(buf, kind='svg', scale=8, border=2, dark='#000000', light='#ffffff')
    return buf.getvalue().decode('utf-8')


def print_terminal_qr(port: int = 8000) -> None:
    """在控制台打印二维码 —— 电脑上跑起来后直接拿手机扫。

    注意：部分 Windows 终端（GBK 代码页）显示方块字符可能错位，
    所以同时把 URL 用纯文本打印一遍，二维码只是"省得手输"的便利。
    """
    url = connection_url(port=port)
    try:
        print('')
        print('  ┌─ 手机连接：用相机或 App 内扫码 ─────────────────────')
        print(f'  │  {url}')
        print(f'  │  其他网卡地址：{", ".join(_all_ipv4())}')
        print('  └────────────────────────────────────────────────────')
        _qr(url).terminal(compact=True)
        print('')
    except Exception as e:                       # noqa: BLE001
        # 终端不支持也不要影响启动
        print(f'[qr] 终端二维码显示失败（不影响使用）: {e}', file=sys.stderr)
        print(f'[qr] 请手动输入地址: {url}', file=sys.stderr)
