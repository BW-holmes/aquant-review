from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, SecretStr

from . import auth

router = APIRouter(tags=["账号与权限"])
bearer = HTTPBearer(auto_error=False)


class LoginForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str
    password: SecretStr


class RegisterForm(LoginForm):
    confirm_password: SecretStr


class RoleForm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str


def token(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not credentials:
        raise auth.AuthError(401, "请先登录。")
    return credentials.credentials


def current_user(value: str = Depends(token)):
    return auth.session_user(value)


def researcher(user: dict = Depends(current_user)):
    auth.require_research(auth.can_research(user))
    return user


def administrator(user: dict = Depends(current_user)):
    if user["role"] != "admin":
        raise auth.AuthError(403, "账号管理需要管理员权限。")
    return user


@router.post("/auth/register", status_code=201)
def register(form: RegisterForm):
    return auth.register(form.username, form.password.get_secret_value(), form.confirm_password.get_secret_value())


@router.post("/auth/login")
def login(form: LoginForm):
    return auth.login(form.username, form.password.get_secret_value())


@router.get("/auth/me")
def me(user: dict = Depends(current_user)):
    return user


@router.post("/auth/logout", status_code=204)
def logout(value: str = Depends(token)):
    auth.logout(value)


@router.get("/admin/users", dependencies=[Depends(administrator)])
def users():
    return auth.users()


@router.patch("/admin/users/{user_id}/role")
def update_role(user_id: int, form: RoleForm, actor: dict = Depends(administrator)):
    return auth.change_role(actor["id"], user_id, form.role)
