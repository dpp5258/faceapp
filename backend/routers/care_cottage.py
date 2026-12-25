"""The signed-in user's skin profile and care diary."""

from datetime import date
from typing import Literal, Optional

import cv2
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field, ValidationError

from backend.auth import current_user
from backend.routers.assessment import probe_dimensions
from services import assessment_service, care_service

MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_PHOTO_EDGE = 6000

def prevent_caching(response: Response) -> None:
    response.headers['Cache-Control'] = 'no-store'


router = APIRouter(prefix='/api/care', tags=['care'], dependencies=[Depends(prevent_caching)])


class ProfileInput(BaseModel):
    type: Literal['未填写', '不确定', '干性', '油性', '混合性', '中性']
    concerns: list[Literal['干燥紧绷', '出油', '泛红', '痘痘印记', '毛孔纹理']] = Field(default_factory=list, max_length=5)


class DiaryInput(BaseModel):
    feelings: list[Literal['无明显不适', '干燥', '紧绷', '出油', '泛红']] = Field(default_factory=list, max_length=5)
    note: str = Field(default='', max_length=300)
    request_id: str = Field(min_length=1, max_length=80)
    assessment_id: Optional[int] = Field(default=None, gt=0)


class PlanTaskInput(BaseModel):
    week_start: date
    text: str = Field(min_length=1, max_length=200)
    request_id: str = Field(min_length=1, max_length=80)
    assessment_id: Optional[int] = Field(default=None, gt=0)


class PlanTaskUpdate(BaseModel):
    completed: bool
    note: str = Field(default='', max_length=300)


class PlanTaskCopy(BaseModel):
    week_start: date


def _week_key(week_start: date) -> str:
    if week_start.weekday() != 0:
        raise HTTPException(422, detail={'code': 'INVALID_WEEK', 'message': '请选择周一作为计划起始日。'})
    return week_start.isoformat()


@router.get('/plan')
def weekly_plan(week_start: date, user: dict = Depends(current_user)):
    return care_service.weekly_plan(user['id'], _week_key(week_start))


@router.get('/plan/weeks')
def past_plan_weeks(before: date, user: dict = Depends(current_user)):
    return {'weeks': care_service.past_plan_weeks(user['id'], _week_key(before))}


@router.post('/plan')
def add_plan_task(payload: PlanTaskInput, user: dict = Depends(current_user)):
    text = payload.text.strip()
    if not text:
        raise HTTPException(422, detail={'code': 'EMPTY_TASK', 'message': '请输入护理事项。'})
    if payload.request_id.startswith('copy:'):
        raise HTTPException(422, detail={'code': 'VALIDATION_ERROR', 'message': '请重新添加护理事项。'})
    try:
        return care_service.add_plan_task(
            user['id'], _week_key(payload.week_start), text, payload.request_id, payload.assessment_id,
        )
    except care_service.PlanReportUnavailable as exc:
        raise HTTPException(404, detail={'code': 'NOT_FOUND', 'message': '这条检测报告的建议不可用。'}) from exc
    except care_service.PlanRequestConflict as exc:
        raise HTTPException(409, detail={'code': 'PLAN_CONFLICT', 'message': '事项已变化，请重新保存。'}) from exc


@router.put('/plan/{task_id}')
def update_plan_task(task_id: int, payload: PlanTaskUpdate, user: dict = Depends(current_user)):
    task = care_service.update_plan_task(user['id'], task_id, payload.completed, payload.note.strip())
    if task is None:
        raise HTTPException(404, detail={'code': 'NOT_FOUND', 'message': '护理事项不存在。'})
    return task


@router.post('/plan/{task_id}/copy')
def copy_plan_task(task_id: int, payload: PlanTaskCopy, user: dict = Depends(current_user)):
    try:
        result = care_service.copy_plan_task(user['id'], task_id, _week_key(payload.week_start))
    except care_service.PlanCopyWeekError as exc:
        raise HTTPException(422, detail={'code': 'INVALID_COPY_WEEK', 'message': '请选择往周事项复制。'}) from exc
    if result is None:
        raise HTTPException(404, detail={'code': 'NOT_FOUND', 'message': '护理事项不存在。'})
    return result


@router.get('')
def overview(limit: int = Query(20, ge=1, le=50), before: Optional[int] = Query(None, gt=0),
             user: dict = Depends(current_user)):
    return care_service.overview(user['id'], limit, before)


@router.get('/profile')
def get_profile(user: dict = Depends(current_user)):
    return care_service.get_profile(user['id'])


@router.put('/profile')
def save_profile(payload: ProfileInput, user: dict = Depends(current_user)):
    return care_service.save_profile(user['id'], payload.type, payload.concerns)


def _save_diary(payload: DiaryInput, user_id: int, photo: Optional[bytes] = None):
    note = payload.note.strip()
    if payload.request_id.startswith(('local-entry:', 'platform:')):
        raise HTTPException(422, detail={'code': 'VALIDATION_ERROR', 'message': '请重新保存护理日记。'})
    if not note and not payload.feelings and payload.assessment_id is None and photo is None:
        raise HTTPException(422, detail={'code': 'EMPTY_DIARY', 'message': '请选择感受、填写备注或添加图片。'})
    if payload.assessment_id is not None and photo is not None:
        raise HTTPException(422, detail={'code': 'TWO_PHOTOS', 'message': '每条日记可选择一张图片。'})
    try:
        return care_service.add_diary(user_id, payload.feelings, note, payload.request_id,
                                      assessment_id=payload.assessment_id, photo=photo)
    except care_service.AssessmentPhotoUnavailable as exc:
        raise HTTPException(404, detail={'code': 'NOT_FOUND', 'message': '所选检测照片不可用。'}) from exc
    except care_service.DiaryRequestConflict as exc:
        raise HTTPException(409, detail={'code': 'DIARY_CONFLICT', 'message': '记录已变化，请重新保存。'}) from exc


@router.post('/diary')
def add_diary(payload: DiaryInput, user: dict = Depends(current_user)):
    return _save_diary(payload, user['id'])


@router.post('/diary/with-image')
def add_diary_with_image(payload: str = Form(..., max_length=3000), image: UploadFile = File(...),
                         user: dict = Depends(current_user)):
    try:
        data = DiaryInput.model_validate_json(payload)
    except ValidationError as exc:
        raise HTTPException(422, detail={'code': 'VALIDATION_ERROR', 'message': '日记内容格式有误。'}) from exc
    raw = image.file.read(MAX_PHOTO_BYTES + 1)
    if len(raw) > MAX_PHOTO_BYTES:
        raise HTTPException(413, detail={'code': 'IMAGE_TOO_LARGE', 'message': '请选择 8 MB 以内的图片。'})
    dimensions = probe_dimensions(raw)
    if not dimensions or min(dimensions) <= 0 or max(dimensions) > MAX_PHOTO_EDGE:
        raise HTTPException(422, detail={'code': 'BAD_DIARY_IMAGE', 'message': '请选择长边不超过 6000 像素的 JPG 或 PNG 图片。'})
    try:
        pixels = assessment_service.decode_image(raw)
        edge = max(pixels.shape[:2])
        if edge > 1600:
            pixels = cv2.resize(pixels, None, fx=1600 / edge, fy=1600 / edge, interpolation=cv2.INTER_AREA)
        ok, encoded = cv2.imencode('.jpg', pixels, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if not ok:
            raise ValueError('image encoding failed')
    except (ValueError, cv2.error, assessment_service.DecodeError) as exc:
        raise HTTPException(422, detail={'code': 'BAD_DIARY_IMAGE', 'message': '图片无法读取，请换一张。'}) from exc
    return _save_diary(data, user['id'], encoded.tobytes())


@router.get('/diary/{diary_id}/image')
def get_diary_image(diary_id: int, user: dict = Depends(current_user)):
    photo = care_service.diary_photo(user['id'], diary_id)
    if photo is None:
        raise HTTPException(404, detail={'code': 'NOT_FOUND', 'message': '图片不可用。'})
    return Response(photo, media_type='image/jpeg', headers={'Cache-Control': 'private, no-store'})
