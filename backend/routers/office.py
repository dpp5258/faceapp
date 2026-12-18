"""Signed-in self-service only. Never accept an account id from the client."""
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from pydantic import BaseModel, Field

from backend.auth import current_user, _bearer
from services import office_service as office


def _private(response: Response):
    response.headers['Cache-Control'] = 'no-store'


router = APIRouter(prefix='/api/office', tags=['office'], dependencies=[Depends(_private)])


class Card(BaseModel):
    nickname: str = Field(max_length=20)
    signature: str = Field(max_length=80)
    avatar: Literal['raccoon', 'fox', 'bear', 'rabbit']


class Event(BaseModel):
    kind: str


class Confirmation(BaseModel):
    password: str = Field(min_length=1, max_length=64)
    confirm: Literal['注销我的账号']


@router.get('')
def overview(user: dict = Depends(current_user), authorization: str = Header()):
    return office.summary(user['id'], _bearer(authorization))


@router.put('/card')
def update_card(body: Card, user: dict = Depends(current_user)):
    office.save_card(user['id'], body.nickname, body.avatar, body.signature)
    return {'ok': True}


@router.post('/logout-others')
def logout_others(user: dict = Depends(current_user), authorization: str = Header()):
    return {'count': office.revoke_others(user['id'], _bearer(authorization))}


@router.get('/activities')
def activities(group: Literal['login', 'action', 'guard'], offset: int = Query(0, ge=0),
               user: dict = Depends(current_user), include_care: bool = True):
    return office.activities(user['id'], group, offset, include_care)


@router.post('/events')
def event(body: Event, user: dict = Depends(current_user)):
    if body.kind not in office.GUARD and body.kind not in office.GAMES:
        raise HTTPException(422, '活动类型无效')
    office.log(user['id'], body.kind)
    return {'ok': True}


@router.get('/export/{kind}')
def export(kind: Literal['diary', 'reports'], user: dict = Depends(current_user)):
    return office.export(user['id'], kind)


@router.get('/photos')
def photos(offset: int = Query(0, ge=0), user: dict = Depends(current_user)):
    return office.photos(user['id'], offset)


@router.delete('/photos/{source}/{record_id}')
def remove_photo(source: Literal['diary', 'report'], record_id: int,
                 confirm: Literal['删除照片'], user: dict = Depends(current_user)):
    if not office.delete_photo(user['id'], source, record_id):
        raise HTTPException(404, '照片不可用')
    return {'ok': True}


@router.post('/close')
def close(body: Confirmation, user: dict = Depends(current_user)):
    if not office.close_account(user['id'], body.password):
        raise HTTPException(400, '密码不正确，账号已保留')
    return {'ok': True}
