from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from ..deps import auth_rate_limit, conn_dep, current_user, settings_dep
from ..schemas import LoginIn, RegisterIn, TokenOut, UserOut
from ..services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=201, response_model=UserOut, dependencies=[Depends(auth_rate_limit)])
def register(body: RegisterIn, conn=Depends(conn_dep), settings=Depends(settings_dep)):
    return auth_service.register(conn, settings, body.username, body.password, body.invite_code)


@router.post("/login", response_model=TokenOut, dependencies=[Depends(auth_rate_limit)])
def login(body: LoginIn, conn=Depends(conn_dep), settings=Depends(settings_dep)):
    return auth_service.login(conn, settings, body.username, body.password)


@router.get("/me", response_model=UserOut)
def me(user=Depends(current_user)):
    return {"id": user["id"], "username": user["username"]}


@router.post("/logout", status_code=204)
def logout(user=Depends(current_user), conn=Depends(conn_dep)):
    auth_service.logout(conn, user["jti"])
    return Response(status_code=204)
