"""连接二维码 — backend/qr.py

解决一个反复出现的麻烦：**电脑 DHCP 换 IP 后，手机上存的地址就失效了**，
用户还得回来查 IP、手输。

方案：
  · 二维码内容 = `http://<当前局域网IP>:<端口>`（每次请求实时计算，永远是最新 IP）
  · 三种呈现：终端 ASCII（启动时直接看）、PNG（网页/图片）、SVG（矢量，任意缩放）
  · 手机上用 App 内的扫码按钮，或直接用相机扫 → 拿到当前地址

只编码局域网地址，**不含任何令牌或密码**，所以接口不需要鉴权。
"""

from __future__ import annotations

import io
import sys
from typing import Optional

from backend.routers.system import _all_ipv4, _primary_lan_ip


def current_host() -> str:
    """当前对外可达的局域网 IP（与 /api/ping 的 server_ip 一致）。"""
    return _primary_lan_ip()


def connection_url(host: Optional[str] = None, port: int = 8000) -> str:
    return f'http://{host or current_host()}:{port}'


def payload() -> dict:
    """给客户端用的连接信息（也可以直接渲染成文字）。"""
    host = current_host()
    return {
        'server_ip': host,
        'all_ips': _all_ipv4(),
        'port': 8000,
        'url': connection_url(host),
        'hint': '手机与电脑需在同一 Wi-Fi；扫描二维码可自动填入地址。',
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
