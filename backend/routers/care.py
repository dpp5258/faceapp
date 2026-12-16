"""Authenticated skin profile and diary endpoints."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from backend.auth import current_user
from services import care_service

router = APIRouter(prefix='/api/user/care', tags=['care'])
SkinType = Literal['', '不确定', '干性', '油性', '混合性', '中性']
Concern = Literal['干燥紧绷', '出油', '泛红', '痘痘印记', '毛孔纹理']
Feeling = Literal['无明显不适', '干燥', '紧绷', '出油', '泛红']


class SkinProfile(BaseModel):
    skin_type: SkinType = ''
    concerns: list[Concern] = Field(default_factory=list, max_length=5)


class CareEntry(BaseModel):
    feelings: list[Feeling] = Field(default_factory=list, max_length=5)
    note: str = Field(default='', max_length=500)


@router.get('')
def read(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100), user=Depends(current_user)):
    return care_service.read(user['id'], page, size)


@router.put('/profile')
def save_profile(body: SkinProfile, user=Depends(current_user)):
    profile = care_service.save_profile(user['id'], body.skin_type, body.concerns)
    return {'skin_type': profile['type'], 'concerns': profile['concerns']}


@router.post('/diary', status_code=201)
def add_entry(body: CareEntry, user=Depends(current_user)):
    note = body.note.strip()
    if not note and not body.feelings:
        raise HTTPException(422, detail={'code': 'EMPTY_DIARY', 'message': '请填写护理备注或选择感受。'})
    return care_service.add_entry(user['id'], body.feelings, note)
