"""User authentication schemas: signup, login, me."""

from __future__ import annotations

from dpdp_shield.api.schemas.base import BaseSchema


class SignupRequest(BaseSchema):
    email: str
    password: str


class SignupResponse(BaseSchema):
    userId: str
    email: str


class LoginRequest(BaseSchema):
    email: str
    password: str


class LoginResponse(BaseSchema):
    userId: str
    email: str


class UserResponse(BaseSchema):
    userId: str
    email: str
