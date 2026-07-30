"""HTTP API поверх исправленного модуля пользователей."""

from __future__ import annotations

from typing import List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.users import add_user, get_user, init_db, list_users, store_password, verify_password

app = FastAPI(
    title="AiCodeAudit Users API",
    description="Домашка: аудит кода, исправления, Docker. Исходные баги — в legacy/buggy_users.py",
    version="1.0.0",
)


class CreateUserRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    tags: Optional[List[str]] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=200)


class PasswordRequest(BaseModel):
    password: str = Field(..., min_length=6, max_length=200)


class VerifyRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=200)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/users", status_code=201)
def create_user(body: CreateUserRequest) -> dict:
    try:
        user_id = add_user(body.name, body.tags)
        if body.password:
            store_password(user_id, body.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    user = get_user(user_id)
    if user is None:
        raise HTTPException(status_code=500, detail="user not found after create")
    return user


@app.get("/users")
def users(limit: int = 100) -> list:
    return list_users(limit=limit)


@app.get("/users/{user_id}")
def user_detail(user_id: int) -> dict:
    user = get_user(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="user not found")
    return user


@app.post("/users/{user_id}/password")
def set_password(user_id: int, body: PasswordRequest) -> dict:
    try:
        store_password(user_id, body.password)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "user_id": user_id}


@app.post("/users/{user_id}/verify")
def verify(user_id: int, body: VerifyRequest) -> dict:
    from app.users import connect

    with connect() as conn:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="user not found")
    stored = row["password_hash"]
    if not stored:
        raise HTTPException(status_code=400, detail="password not set")
    return {"valid": verify_password(body.password, stored)}
