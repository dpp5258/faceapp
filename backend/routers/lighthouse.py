"""Account settings and password confirmation for the in-page privacy screen."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, SecretStr, Field, ValidationError

from backend.auth import current_user
from services import lighthouse_service

router = APIRouter(prefix='/api/lighthouse', tags=['lighthouse'])


class Preferences(BaseModel):
    model_config = ConfigDict(extra='forbid')
    sensitivity: Literal['relaxed', 'standard', 'strict'] = 'standard'
    multiple: bool = True
    away: bool = True
    blur: bool = True
    lock: bool = True


class Confirmation(BaseModel):
    password: SecretStr = Field(min_length=1, max_length=64)


@router.get('/settings')
def settings(user: dict = Depends(current_user)) -> Preferences:
    saved = lighthouse_service.preferences(user['id'])
    known = {key: saved[key] for key in Preferences.model_fields if key in saved}
    try:
        prefs = Preferences(**known)
    except ValidationError:
        return Preferences()
    return prefs if _usable(prefs) else Preferences()


def _usable(prefs: Preferences) -> bool:
    return (prefs.multiple or prefs.away) and (not prefs.away or prefs.blur or prefs.lock)


@router.put('/settings')
def save_settings(body: Preferences, user: dict = Depends(current_user)):
    if not _usable(body):
        raise HTTPException(400, detail='请保留一种检测方式，离席保护需要模糊或锁定。')
    lighthouse_service.save_preferences(user['id'], body.model_dump())
    return body


@router.post('/unlock')
def unlock(body: Confirmation, user: dict = Depends(current_user)):
    if not lighthouse_service.verify_owner(user['id'], body.password.get_secret_value()):
        # A wrong password does not invalidate the authenticated session.
        raise HTTPException(403, detail={'code': 'WRONG_PASSWORD', 'message': '密码不正确，请重试。'})
    return {'ok': True}
