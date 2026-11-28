from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from app.core.security import create_access_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

DEMO_USERS = {
    "guest": {"password_hash": hash_password("guest123"), "role": "guest"},
    "dev": {"password_hash": hash_password("dev123"), "role": "dev"},
    "admin": {"password_hash": hash_password("admin123"), "role": "admin"},
}


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/login")
async def login(req: LoginRequest):
    user = DEMO_USERS.get(req.username)
    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    token = create_access_token(username=req.username, role=user["role"])
    return {"access_token": token, "token_type": "bearer", "role": user["role"]}


@router.get("/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    return current_user
