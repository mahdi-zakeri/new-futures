from fastapi import Depends, HTTPException, Request

from app.config import Settings, get_settings
from app.ourbit.rest import OurbitClient
from app.security.auth import COOKIE, read_token


def require_user(request: Request, settings: Settings = Depends(get_settings)) -> str:
    if not settings.dashboard_auth_required:
        return "anonymous"
    token = request.cookies.get(COOKIE)
    user = read_token(settings, token) if token else None
    if not user:
        raise HTTPException(status_code=401, detail="authentication required")
    return user


def get_client(request: Request) -> OurbitClient:
    return request.app.state.client
