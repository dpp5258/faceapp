"""连接二维码 — backend/qr.py

解决一个反复出现的麻烦：**电脑 DHCP 换 IP 后，手机上存的地址就失效了**，
用户还得回来查 IP、手输。

方案：
  · 二维码内容 = `http://<当前局域网IP>:<端口>/`（每次请求实时计算，永远是最新 IP）
  · 三种呈现：终端 ASCII（启动时直接看）、PNG（网页/图片）、SVG（矢量，任意缩放）
  · 手机用**系统相机**扫 → 直接进网页版，一步到位

## 2026-12：删掉了手机端遗留的深链

原来这里还有一套 `faceapp://connect?host=..&port=..` 深链，配「在 App 中打开」按钮，
让 Flutter App 自动填地址。手机端已归档（tag `mobile-v0.5.0`），没有任何东西会响应
这个 scheme —— 手机上点那个按钮**毫无反应**，扫码的人只会困惑。

二维码直接指向 `/`，设备地址和扫码提示由 `/connect` 提供。

只编码局域网地址，**不含任何令牌或密码**，所以接口不需要鉴权。
"""

from __future__ import annotations

import io
import re
import socket
import sys
from typing import Optional

from backend.routers.system import _all_ipv4, _primary_lan_ip

# 根地址直接展示小岛，兼容入口仍可通过 /web/ 访问。
WEB_PATH = '/'


def current_host() -> str:
    """当前对外可达的局域网 IP（与 /api/ping 的 server_ip 一致）。"""
    return _primary_lan_ip()


def connection_url(host: Optional[str] = None, port: int = 8000) -> str:
    """服务根地址，例如 `http://192.168.1.5:8000`。"""
    return f'http://{host or current_host()}:{port}'


def web_url(host: Optional[str] = None, port: int = 8000) -> str:
    """网页版地址 —— 二维码与落地页都用它，扫码即可直接进应用。"""
    return connection_url(host, port).rstrip('/') + WEB_PATH


# --------------------------- 内网判定 ---------------------------
# 用途：判断探测到的地址手机是否真的够得着。如果只有公网地址或虚拟网卡地址，
# 落地页要如实提示"可能连不上"，而不是给一个点了没反应的按钮。
#
# 用例表在 `tests/fixtures/private_ip_cases.json`，由 `tests/test_connect_link.py` 读取。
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


def lan_listening(host: str, port: int) -> bool:
    """Only check the local interface selected by this server, never a user-supplied URL."""
    if not is_private_ipv4(host) or host != current_host():
        return False
    try:
        with socket.create_connection((host, port), timeout=.45):
            return True
    except OSError:
        return False


def payload() -> dict:
    """给客户端用的连接信息（也可以直接渲染成文字）。"""
    host = current_host()
    reachable = is_private_ipv4(host)
    return {
        'server_ip': host,
        'all_ips': _all_ipv4(),
        'port': 8000,
        'url': connection_url(host),
        'web_url': web_url(host),
        'reachable': reachable,
        'hint': ('手机与电脑连同一个 Wi-Fi；扫二维码会直接打开网页版。'
                 if reachable else
                 '手机与电脑连同一个 Wi-Fi；当前地址不在内网范围，手机可能连不上。'),
    }


def _qr(text: str):
    import segno
    return segno.make(text, error='m')


def png_bytes(text: Optional[str] = None, scale: int = 8) -> bytes:
    """生成 PNG 字节（白底黑码，便于任何背景上都能扫）。"""
    qr = _qr(text or web_url())
    buf = io.BytesIO()
    qr.save(buf, kind='png', scale=scale, border=2, dark='black', light='white')
    return buf.getvalue()


def svg_text(text: Optional[str] = None) -> str:
    """SVG 文本。注意 segno 的 svg writer 写出的是 **bytes**，
    必须用 BytesIO 接收再解码（用 StringIO 会抛 TypeError）。"""
    qr = _qr(text or web_url())
    buf = io.BytesIO()
    qr.save(buf, kind='svg', scale=8, border=2, dark='#000000', light='#ffffff')
    return buf.getvalue().decode('utf-8')


def print_terminal_qr(port: int = 8000) -> None:
    """在控制台打印二维码 —— 电脑上跑起来后直接拿手机扫。

    注意：部分 Windows 终端（GBK 代码页）显示方块字符可能错位，
    所以同时把 URL 用纯文本打印一遍，二维码只是"省得手输"的便利。
    """
    url = web_url(port=port)
    try:
        print('')
        print('  ┌─ 手机访问：用系统相机扫码，直接打开网页版 ───────────')
        print(f'  │  {url}')
        print(f'  │  其他网卡地址：{", ".join(_all_ipv4())}')
        print('  └────────────────────────────────────────────────────')
        _qr(url).terminal(compact=True)
        print('')
    except Exception as e:                       # noqa: BLE001
        # 终端不支持也不要影响启动
        print(f'[qr] 终端二维码显示失败（不影响使用）: {e}', file=sys.stderr)
        print(f'[qr] 请手动输入地址: {url}', file=sys.stderr)
