"""连通性 / 系统信息接口 — backend/routers/system.py

本文件目前只包含 P2 阶段的「连通性验证」最小实现：
  GET /api/ping   手机用来检测电脑服务是否在线
  GET /api/info   返回服务版本、算法版本、数据库状态等诊断信息

设计要点：
  1. /api/ping 必须回报 server_ip —— 这台电脑有 4 个 IPv4（VirtualBox、以太网、WLAN），
     手机上填错网段就永远连不上，回报地址是最快的排查手段。
  2. 不依赖任何 CV 模型，保证服务刚启动时就能响应。
"""

from typing import Optional

import os
import socket
import sqlite3
from datetime import datetime

from fastapi import APIRouter

from backend import config

router = APIRouter(prefix="/api", tags=["system"])


def _primary_lan_ip() -> str:
    """取当前对外可达的局域网地址。

    用 UDP connect 让系统选路（不会真的发包），比 gethostbyname 准确，
    在网络切换（Wi-Fi / 热点）后也能立刻反映真实出口地址。
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def _all_ipv4() -> list:
    """列出本机所有非回环 IPv4，方便在手机上核对到底该填哪个。"""
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except socket.gaierror:
        pass
    ips.add(_primary_lan_ip())
    return sorted(ip for ip in ips if not ip.startswith("127."))


def _db_status() -> dict:
    """轻量检查数据库是否就绪（不建连接池、不写库）。"""
    if not os.path.exists(config.DB_PATH):
        return {"ok": False, "error": "数据库文件不存在", "path": config.DB_PATH}
    try:
        conn = sqlite3.connect(config.DB_PATH, timeout=3.0)
        try:
            tables = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            assessments = conn.execute("SELECT COUNT(*) FROM assessments").fetchone()[0]
            journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
        finally:
            conn.close()
        return {"ok": True, "tables": tables, "users": users,
                "assessments": assessments, "journal_mode": journal}
    except Exception as e:                                   # noqa: BLE001
        return {"ok": False, "error": str(e)}


@router.get("/ping", summary="连通性测试（手机心跳）")
def ping():
    """手机端每 5 秒调用一次，用于显示「服务器已连接」状态。"""
    return {
        "ok": True,
        "service": "faceapp-backend",
        "server_ip": _primary_lan_ip(),
        "all_ips": _all_ipv4(),
        "port": config.PORT,
        "algorithm_version": config.ALGORITHM_VERSION,
        "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


@router.get("/connection", summary="连接信息（扫码或手动填写用）")
def connection():
    """当前可用连接地址。DHCP 换 IP 后以这里返回的为准。"""
    from backend import qr as qr_mod
    return qr_mod.payload()


@router.get("/qr.png", summary="连接二维码（PNG）", include_in_schema=False)
def qr_png():
    """二维码内容 = 当前局域网地址，不含令牌，公开可用。"""
    from fastapi import Response
    from backend import qr as qr_mod
    return Response(content=qr_mod.png_bytes(), media_type='image/png',
                    headers={'Cache-Control': 'no-store'})


@router.get("/qr.svg", summary="连接二维码（SVG）", include_in_schema=False)
def qr_svg():
    from fastapi import Response
    from backend import qr as qr_mod
    return Response(content=qr_mod.svg_text(), media_type='image/svg+xml',
                    headers={'Cache-Control': 'no-store'})


@router.get("/info", summary="服务与数据状态诊断")
def info():
    """给开发者看的诊断信息：版本、评分锚点、数据库、上传限制。"""
    try:
        from features.skin_analysis import calibration
        calib = calibration.describe()
        anchors = calibration.load()
    except Exception as e:                                   # noqa: BLE001
        calib = {'error': str(e)}
        anchors = {}
    return {
        "service": "faceapp-backend",
        "algorithm_version": config.ALGORITHM_VERSION,
        "llm_model": config.ai_settings()['model'],
        # AI 是否真的可用只看"Key 是否配了"，不在这里打网络请求：
        # Key 配错/过期时仍然会显示 True，真正的失败会在
        # `POST /api/assessments/{id}/ai` 的 done 事件里带 ai_error。
        "ai_enabled": config.ai_enabled(),
        "ai_provider": config.ai_settings()['provider'],
        "scoring": {"calibration": calib, "anchors": anchors},
        "database": _db_status(),
        "upload": {"max_bytes": config.MAX_UPLOAD_BYTES,
                   "allowed_ext": sorted(config.ALLOWED_EXT)},
        "python": __import__("sys").version.split()[0],
    }
