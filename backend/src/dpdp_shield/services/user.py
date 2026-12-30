"""User service: signup and signin logic."""

from __future__ import annotations

import uuid

from dpdp_shield.domain.ports import ApiKeyStore, UserStore


def _hash_password(password: str) -> str:
    """Return the SHA-256 hex digest of a password."""
    import hashlib

    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def signup_user(
    key_store: ApiKeyStore,
    user_store: UserStore,
    email: str,
    password: str,
) -> uuid.UUID:
    """Create a new user and API key, returning ``user_id``."""
    clean_email = email.lower().strip()
    if not clean_email:
        raise ValueError("email is required")
    if not password:
        raise ValueError("password is required")

    existing = user_store.get_user_by_email(clean_email)
    if existing is not None:
        raise ValueError("user already exists")

    user = user_store.create_user(clean_email, _hash_password(password))
    return user.id


def signin_user(
    user_store: UserStore,
    email: str,
    password: str,
) -> uuid.UUID:
    """Look up user by email and verify password.

    Returns ``user_id``.
    """
    clean_email = email.lower().strip()
    if not clean_email:
        raise ValueError("email is required")

    user_id = user_store.verify_password(clean_email, password)
    if user_id is None:
        raise ValueError("user not found or wrong password")
    return user_id
