"""User service: signup and login credential checks."""

from __future__ import annotations

from dpdp_shield.domain.models import User
from dpdp_shield.domain.ports import PasswordHasher, UserStore


def signup_user(
    user_store: UserStore,
    password_hasher: PasswordHasher,
    email: str,
    password: str,
) -> User:
    """Create a new user with an Argon2id password hash, returning the user."""
    clean_email = email.lower().strip()
    if not clean_email:
        raise ValueError("email is required")
    if not password:
        raise ValueError("password is required")

    existing = user_store.get_user_by_email(clean_email)
    if existing is not None:
        raise ValueError("user already exists")

    password_hash = password_hasher.hash(password)
    return user_store.create_user(clean_email, password_hash)


def authenticate_user(
    user_store: UserStore,
    password_hasher: PasswordHasher,
    email: str,
    password: str,
) -> User | None:
    """Return the user for valid credentials, otherwise ``None``.

    Unknown emails still perform a password-verification check to reduce
    timing differences.
    """
    clean_email = email.lower().strip()
    user = user_store.get_user_by_email(clean_email) if clean_email else None
    password_hash = user_store.get_password_hash(user.id) if user else None
    valid = password_hasher.verify(password, password_hash)
    if user is None or not valid:
        return None
    return user
