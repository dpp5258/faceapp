"""检测接口 — backend/routers/assessment.py

**全部接口都需要令牌**，并且对"某一条记录"的访问必须做**归属校验**：
只校验令牌是不够的 —— 拿着自己的合法令牌去改 id 就能看别人的脸，是典型越权。

    POST   /api/assessments              上传图片检测（支持 Idempotency-Key 幂等）
    POST   /api/assessments/burst        连拍多帧（服务端逐项取中位数）
    GET    /api/assessments              我的历史列表（分页）
    GET    /api/assessments/{id}         单条详情（归属校验）
    GET    /api/assessments/{id}/image   原始图片（归属校验）
    DELETE /api/assessments/{id}         删除我的一条记录（归属校验）

Q4 复核后加固的四点：
  1. **幂等键原子登记**：先预留，同键的后续请求等待同一个结果；再加数据库唯一索引兜底
  2. **先读图片头再解码**：超尺寸图片在解码前就被拒，解码异常也有统一错误码
  3. **检测不阻塞事件循环**：同步 CV 放进线程池（否则心跳和其他请求全被卡住）
  4. 上传错误统一走 `{code, message}`
"""

import functools
import os
import threading
import time
from datetime import date as calendar_date
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from starlette.concurrency import run_in_threadpool

from backend import config
from backend.auth import current_user
from services import assessment_service as svc
from services import history_service, spatial_comparison

router = APIRouter(prefix="/api/assessments", tags=["assessment"])

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MAX_IMAGE_EDGE = 8000          # 解码/像素上限
MAX_IMAGE_PIXELS = 40_000_000
IDEMPOTENCY_TTL = 600          # 幂等结果缓存时长（秒）
IDEMPOTENCY_WAIT = 30          # 同键并发时后来者最多等待多久（秒）

_idem = {}                     # (user_id, key) -> {'exp', 'payload'}
_inflight = {}                 # (user_id, key) -> threading.Event
_lock = threading.Lock()


def _err(status: int, code: str, message: str):
    return HTTPException(status, detail={'code': code, 'message': message})


# ══════════════════════════════════════════════════════════
# 幂等：缓存 + 原子登记
# ══════════════════════════════════════════════════════════
def _idem_cached(user_id: int, key: Optional[str]):
    if not key:
        return None
    with _lock:
        rec = _idem.get((user_id, key))
        if rec and rec['exp'] > time.time():
            return rec['payload']
        if rec:
            _idem.pop((user_id, key), None)
    return None


def _idem_claim(user_id: int, key: Optional[str]):
    """原子登记：返回 (event, is_owner)。is_owner=False 表示别的请求正在处理同键。"""
    if not key:
        return None, True
    with _lock:
        ev = _inflight.get((user_id, key))
        if ev is not None:
            return ev, False
        ev = threading.Event()
        _inflight[(user_id, key)] = ev
        return ev, True


def _idem_finish(user_id: int, key: Optional[str], payload: Optional[dict]):
    if not key:
        return
    with _lock:
        ev = _inflight.pop((user_id, key), None)
        if payload is not None:
            _idem[(user_id, key)] = {'exp': time.time() + IDEMPOTENCY_TTL,
                                     'payload': payload}
    if ev is not None:
        ev.set()


# ══════════════════════════════════════════════════════════
# 图片尺寸：先读头部，再解码
# ══════════════════════════════════════════════════════════
_JPEG_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
             0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def probe_dimensions(raw: bytes):
    """从文件头解析 (宽, 高)，不依赖完整解码；无法判断时返回 None。

    这样"声明 20000×20000 的恶意 PNG"在读像素之前就被拒，
    不会出现解码阶段抛错变成 500 的情况。
    """
    try:
        if raw[:8] == b'\x89PNG\r\n\x1a\n' and len(raw) >= 24:
            return (int.from_bytes(raw[16:20], 'big'), int.from_bytes(raw[20:24], 'big'))
        if raw[:2] == b'BM' and len(raw) >= 26:
            if int.from_bytes(raw[14:18], 'little') == 12:
                return (int.from_bytes(raw[18:20], 'little'), int.from_bytes(raw[20:22], 'little'))
            return (int.from_bytes(raw[18:22], 'little', signed=True),
                    abs(int.from_bytes(raw[22:26], 'little', signed=True)))
        if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP' and len(raw) >= 30:
            kind = raw[12:16]
            if kind == b'VP8X':
                return (int.from_bytes(raw[24:27], 'little') + 1, int.from_bytes(raw[27:30], 'little') + 1)
            if kind == b'VP8L' and raw[20] == 0x2f:
                size = int.from_bytes(raw[21:25], 'little')
                return ((size & 0x3fff) + 1, ((size >> 14) & 0x3fff) + 1)
            if kind == b'VP8 ' and raw[23:26] == b'\x9d\x01\x2a':
                return (int.from_bytes(raw[26:28], 'little') & 0x3fff,
                        int.from_bytes(raw[28:30], 'little') & 0x3fff)
        if raw[:2] == b'\xff\xd8':                      # JPEG
            i = 2
            while i + 9 < len(raw):
                if raw[i] != 0xFF:
                    i += 1
                    continue
                marker = raw[i + 1]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                seg_len = int.from_bytes(raw[i + 2:i + 4], 'big')
                if seg_len <= 0:
                    return None
                if marker in _JPEG_SOF:
                    h = int.from_bytes(raw[i + 5:i + 7], 'big')
                    w = int.from_bytes(raw[i + 7:i + 9], 'big')
                    return (w, h)
                i += 2 + seg_len
    except (IndexError, ValueError):
        return None
    return None


def validate_dimensions(raw):
    dims = probe_dimensions(raw)
    if not dims or min(dims) <= 0:
        raise _err(400, 'DECODE_FAILED', '无法读取图片尺寸，请上传 JPEG、PNG、WebP 或 BMP 原照')
    if max(dims) > MAX_IMAGE_EDGE or dims[0] * dims[1] > MAX_IMAGE_PIXELS:
        raise _err(413, 'IMAGE_TOO_LARGE_DIM',
                   f'图片像素过大（{dims[0]}×{dims[1]}，长边最多 {MAX_IMAGE_EDGE}，总像素最多 4000 万）')


# ══════════════════════════════════════════════════════════
# 检测
# ══════════════════════════════════════════════════════════
@router.post("", summary="上传图片并执行皮肤检测（需登录）")
async def create_assessment(
    image: UploadFile = File(..., description="手机拍摄的高清原照（JPEG、PNG 或 WebP）"),
    gender: str = Form("female", description="male | female"),
    source: str = Form("mobile", description="pc | mobile"),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    user: dict = Depends(current_user),
):
    uid = user['id']

    # ── 1) 幂等命中：直接回放 ──
    cached = _idem_cached(uid, idempotency_key)
    if cached is not None:
        payload = dict(cached)
        payload['idempotent_replay'] = True
        return payload

    # ── 2) 原子登记（同键并发时，后来者等第一个完成）──
    event, is_owner = _idem_claim(uid, idempotency_key)
    if not is_owner:
        await run_in_threadpool(event.wait, IDEMPOTENCY_WAIT)
        replay = _idem_cached(uid, idempotency_key)
        if replay is not None:
            payload = dict(replay)
            payload['idempotent_replay'] = True
            return payload
        raise _err(409, 'IDEMPOTENCY_CONFLICT', '同一幂等键的处理尚未完成，请稍后重试')

    try:
        # ── 3) 上传校验：扩展名 / 体积 / 头部尺寸 ──
        ext = os.path.splitext(image.filename or '')[1].lower()
        if ext and ext not in config.ALLOWED_EXT:
            raise _err(400, 'BAD_EXT', f'不支持的图片格式: {ext}')

        raw = await image.read(config.MAX_UPLOAD_BYTES + 1)
        if not raw:
            raise _err(400, 'EMPTY_FILE', '文件为空')
        if len(raw) > config.MAX_UPLOAD_BYTES:
            raise _err(413, 'IMAGE_TOO_LARGE',
                       f'图片超过 {config.MAX_UPLOAD_BYTES // 1024 // 1024} MB')

        validate_dimensions(raw)

        # ── 5) 检测放进线程池：同步 CV 不能阻塞事件循环 ──
        func = functools.partial(svc.analyze, raw, user_id=uid, gender=gender,
                                 source=source, filename=image.filename,
                                 idempotency_key=idempotency_key)
        try:
            payload = await run_in_threadpool(func)
        except svc.NoFaceError as e:
            raise _err(422, e.code, str(e))
        except svc.MultipleFacesError as e:
            # 多脸必须是 422「你的输入有问题」（可重拍纠正），
            # 不能落进 AssessmentError 的 500「服务器出错」。
            raise _err(422, e.code, str(e))
        except svc.RegionTooSmallError as e:
            raise _err(422, e.code, str(e))
        except svc.DecodeError as e:
            raise _err(400, e.code, str(e))
        except svc.AssessmentError as e:
            raise _err(500, e.code, str(e))
        except Exception as e:                                # noqa: BLE001
            raise _err(500, 'INTERNAL', str(e))

        _idem_finish(uid, idempotency_key, payload)
        return payload
    except Exception:
        _idem_finish(uid, idempotency_key, None)              # 失败也要释放登记
        raise


@router.post("/burst", summary="连拍多帧检测（推荐：3~5 帧，服务端取中位数降噪）")
async def create_assessment_burst(
    images: List[UploadFile] = File(..., description="同一姿势的连拍帧（3~5 张）"),
    gender: str = Form("female", description="male | female"),
    source: str = Form("mobile", description="pc | mobile"),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    user: dict = Depends(current_user),
):
    """多帧中位数。

    依据 `18-视频重复性分析.md` 实测：同一段视频里单帧痘痘分数极差 98 分，
    5 帧中位数降到 46.6（−53%）；毛孔 −63%、泛红 −59%。
    所以**连拍多帧比"拍一张更准"有效得多**，这是手机端的推荐路径。
    """
    uid = user['id']

    cached = _idem_cached(uid, idempotency_key)
    if cached is not None:
        payload = dict(cached)
        payload['idempotent_replay'] = True
        return payload

    event, is_owner = _idem_claim(uid, idempotency_key)
    if not is_owner:
        await run_in_threadpool(event.wait, IDEMPOTENCY_WAIT)
        replay = _idem_cached(uid, idempotency_key)
        if replay is not None:
            payload = dict(replay)
            payload['idempotent_replay'] = True
            return payload
        raise _err(409, 'IDEMPOTENCY_CONFLICT', '同一幂等键的处理尚未完成，请稍后重试')

    try:
        if not images:
            raise _err(400, 'NO_IMAGES', '至少需要 1 张图片')
        if len(images) > 8:
            raise _err(400, 'TOO_MANY_IMAGES', '一次最多 8 帧')

        payloads, filenames = [], []
        total_bytes = 0
        for img in images:
            ext = os.path.splitext(img.filename or '')[1].lower()
            if ext and ext not in config.ALLOWED_EXT:
                raise _err(400, 'BAD_EXT', f'不支持的图片格式: {ext}')
            data = await img.read(config.MAX_BURST_FRAME_BYTES + 1)
            if not data:
                raise _err(400, 'EMPTY_FILE', f'{img.filename} 为空')
            total_bytes += len(data)
            if len(data) > config.MAX_BURST_FRAME_BYTES or total_bytes > config.MAX_BURST_FRAME_BYTES * 3:
                raise _err(413, 'IMAGE_TOO_LARGE', '多帧总大小超限')
            validate_dimensions(data)
            payloads.append(data)
            filenames.append(img.filename)

        func = functools.partial(svc.analyze_burst, payloads, user_id=uid, gender=gender,
                                 source=source, filenames=filenames,
                                 idempotency_key=idempotency_key)
        try:
            payload = await run_in_threadpool(func)
        except svc.NoFaceError as e:
            raise _err(422, e.code, str(e))
        except svc.MultipleFacesError as e:
            # 多脸必须是 422「你的输入有问题」（可重拍纠正），
            # 不能落进 AssessmentError 的 500「服务器出错」。
            raise _err(422, e.code, str(e))
        except svc.RegionTooSmallError as e:
            raise _err(422, e.code, str(e))
        except svc.DecodeError as e:
            raise _err(400, e.code, str(e))
        except svc.AssessmentError as e:
            raise _err(500, e.code, str(e))
        except Exception as e:                                # noqa: BLE001
            raise _err(500, 'INTERNAL', str(e))

        _idem_finish(uid, idempotency_key, payload)
        return payload
    except Exception:
        _idem_finish(uid, idempotency_key, None)
        raise


@router.post("/quality", summary="检查拍摄质量")
async def check_photo_quality(image: UploadFile = File(...), user: dict = Depends(current_user)):
    ext = os.path.splitext(image.filename or '')[1].lower()
    if ext and ext not in config.ALLOWED_EXT:
        raise _err(400, 'BAD_EXT', '不支持的图片格式')
    raw = await image.read(config.MAX_UPLOAD_BYTES + 1)
    if not raw:
        raise _err(400, 'EMPTY_FILE', '文件为空')
    if len(raw) > config.MAX_UPLOAD_BYTES:
        raise _err(413, 'IMAGE_TOO_LARGE', '图片体积过大')
    validate_dimensions(raw)
    try:
        return await run_in_threadpool(svc.preview_quality, raw)
    except svc.DecodeError as e:
        raise _err(400, 'DECODE_FAILED', str(e))


@router.get("", summary="我的历史记录（需登录）")
def list_assessments(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    include_demo: bool = Query(False),
    days: Optional[int] = Query(None, ge=1, le=3650),
    date: Optional[calendar_date] = Query(None),
    user: dict = Depends(current_user),
):
    return history_service.list_assessments(user['id'], page=page, size=size,
                                            include_demo=include_demo, days=days,
                                            date=date.isoformat() if date else None)


@router.get("/compare", summary="比较两条本人检测记录")
def compare_assessments(first: int = Query(ge=1), second: int = Query(ge=1), user: dict = Depends(current_user)):
    result = history_service.compare_assessments(user['id'], first, second)
    if result is None:
        raise _err(404, 'NOT_FOUND', '记录不存在')
    return result


@router.get("/spatial-compare", summary="配准两张本人历史影像并检查可比性")
def compare_spatial(first: int = Query(ge=1), second: int = Query(ge=1), user: dict = Depends(current_user)):
    if first == second:
        raise _err(400, 'SAME_RECORD', '请选择两条不同的历史记录')
    result = spatial_comparison.compare(user['id'], first, second)
    if result is None:
        raise _err(404, 'NOT_FOUND', '记录不存在')
    return result


@router.get("/{record_id}", summary="单条详情（归属校验）")
def get_assessment(record_id: int, user: dict = Depends(current_user)):
    data = history_service.get_assessment_owned(record_id, user['id'], include_visuals=True)
    if data is None:
        # 不区分"不存在"与"不是你的"，避免泄露记录是否存在
        raise _err(404, 'NOT_FOUND', '记录不存在')
    reanalysis = svc.saved_photo_reanalysis(data)
    if reanalysis is not None:
        data['reanalysis'] = reanalysis
    return data


@router.post("/{record_id}/reanalyze", summary="用本人旧版单张报告的原图生成新版评分")
def reanalyze_assessment(record_id: int, user: dict = Depends(current_user)):
    try:
        result = svc.reanalyze_saved_photo(record_id, user['id'])
    except svc.SavedPhotoUnavailableError as error:
        raise _err(409, error.code, str(error)) from error
    except (svc.DecodeError, svc.NoFaceError, svc.MultipleFacesError, svc.RegionTooSmallError) as error:
        raise _err(422, error.code, str(error)) from error
    if result is None:
        raise _err(404, 'NOT_FOUND', '记录不存在')
    return result


@router.get("/{record_id}/image", summary="原始图片（归属校验）")
def get_image(record_id: int, user: dict = Depends(current_user)):
    data = history_service.get_assessment_owned(record_id, user['id'])
    if not data or not data.get('image_path'):
        raise _err(404, 'NOT_FOUND', '记录不存在')
    full = os.path.join(BASE_DIR, data['image_path'])
    if not os.path.exists(full):
        raise _err(404, 'FILE_MISSING', '图片文件已丢失')
    return FileResponse(full)


@router.get("/{record_id}/visuals/{kind}", summary="检测报告图（归属校验）")
def get_visual_asset(record_id: int, kind: str, user: dict = Depends(current_user)):
    if kind not in ('redness', 'redness_overlay', 'texture', 'brightness', 'brightness_full'):
        raise _err(404, 'NOT_FOUND', '该报告图不存在')
    image = history_service.visual_asset_owned(record_id, user['id'], kind)
    if image is None:
        raise _err(404, 'NOT_FOUND', '该报告图不存在')
    media_type = 'image/png' if kind == 'redness_overlay' else 'image/webp'
    return Response(content=image, media_type=media_type, headers={'Cache-Control': 'private, no-store'})


@router.delete("/{record_id}", summary="删除我的一条记录（归属校验）")
def delete_assessment(record_id: int, user: dict = Depends(current_user)):
    """删除自己的记录。删别的一律 404（不区分"不存在"与"不是你的"）。

    顺序刻意是「先取到归属记录 → 再删行 → 最后尽力删图片」：

      · 先取到记录，才知道 `image_path`；删完行就拿不到了
      · 行删除由 `history_service.delete_assessment()` 做（内含归属校验）
      · 图片**尽力**删除：删不掉不影响结果，只是留个孤儿文件
        （孤儿文件清理是独立的运维动作，不该让用户看到 500）

    为什么图省事不直接 `unlink`：`image_path` 是相对项目根的路径，
    必须确认解析后仍在 `uploads/` 之内才动手，避免被构造出越界删除。
    """
    data = history_service.get_assessment_owned(record_id, user['id'])
    if data is None:
        raise _err(404, 'NOT_FOUND', '记录不存在')

    image_path = data.get('image_path')
    if not history_service.delete_assessment(record_id, user['id']):
        # 并发下可能已被别人删掉；对调用方而言仍是"不存在"
        raise _err(404, 'NOT_FOUND', '记录不存在')

    image_removed = _unlink_uploaded(image_path)
    return {'ok': True, 'id': record_id, 'image_removed': image_removed}


def _unlink_uploaded(image_path: Optional[str]) -> bool:
    """删 uploads/ 下的原图。越界、缺失、异常一律返回 False，不抛。"""
    if not image_path:
        return False
    try:
        upload_root = os.path.realpath(os.path.join(BASE_DIR, 'uploads'))
        full = os.path.realpath(os.path.join(BASE_DIR, image_path))
        if not full.startswith(upload_root + os.sep):
            print(f'[WARN] 拒绝删除 uploads 之外的路径: {image_path}')
            return False
        if os.path.isfile(full):
            os.remove(full)
            return True
    except Exception as e:                                  # noqa: BLE001
        print(f'[WARN] 删除原图失败({image_path}): {e}')
    return False
