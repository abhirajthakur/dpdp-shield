"""Argon2id password hashing adapter."""

from __future__ import annotations

from argon2 import PasswordHasher as Argon2Hasher
from argon2.exceptions import Argon2Error

from dpdp_shield.domain.ports import PasswordHasher

# A valid Argon2id hash of a non-secret dummy value. Verifying against this
# when an email is unknown keeps login timing closer to a wrong-password check.
_DUMMY_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$oPgo1YniKJz0uIQOa5+anw$"
    "hj7uHnupz9/lGhl2U05/Id6LEhba2gUyMF4wsDsf6nQ"
)


class Argon2PasswordHasher(PasswordHasher):
    """Hash and verify passwords with Argon2id."""

    def __init__(self) -> None:
        self._hasher = Argon2Hasher()

    def hash(self, password: str) -> str:
        """Return an Argon2id hash for ``password``."""
        return self._hasher.hash(password)

    def verify(self, password: str, password_hash: str | None) -> bool:
        """Verify ``password``, doing dummy Argon2 work when the hash is absent."""
        target = password_hash if password_hash is not None else _DUMMY_HASH
        try:
            matched = self._hasher.verify(target, password)
        except (Argon2Error, ValueError):
            return False
        return matched and password_hash is not None
