"""User authentication schemas: signup, signin, me."""

from __future__ import annotations

from dpdp_shield.api.schemas.base import BaseSchema


class SignupRequest(BaseSchema):
    email: str
    password: str


class SignupResponse(BaseSchema):
    userId: str
    email: str


class SigninRequest(BaseSchema):
    email: str
    password: str


class SigninResponse(BaseSchema):
    userId: str
    email: str


class UserResponse(BaseSchema):
    userId: str
    email: str
