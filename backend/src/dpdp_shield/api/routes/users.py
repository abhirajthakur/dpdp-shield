"""User data routes: GET /users, GET /users/{userId}/data, DELETE /users/{userId}.

Provides one-call erasure of a user's data across all registered stores.
"""

from __future__ import annotations

from fastapi import APIRouter

from dpdp_shield.api.schemas import ErasureReceiptResponse, UserDataResponse
from dpdp_shield.core.config import settings
from dpdp_shield.domain.models import ErasureReceipt
from dpdp_shield.domain.ports import ErasureStore
from dpdp_shield.registry import build_erasure_stores

router = APIRouter(tags=["users"])


@router.get("/users", response_model=list[str])
def list_users() -> list[str]:
    """Return all user IDs that have data in any registered store."""
    stores = build_erasure_stores(settings)
    users: set[str] = set()
    for store in stores:
        try:
            users.update(store.list_users())
        except Exception:  # noqa: BLE001, S110
            # If one store fails, continue with others
            pass
    return sorted(users)


@router.get("/users/{user_id}/data", response_model=UserDataResponse)
def get_user_data(user_id: str) -> UserDataResponse:
    """Return masked data for ``user_id`` (never raw PII)."""
    stores = build_erasure_stores(settings)
    all_data: list[dict] = []
    for store in stores:
        try:
            data = store.get_user_data(user_id)
            all_data.extend(data)
        except Exception:  # noqa: BLE001, S110
            pass
    return UserDataResponse(userId=user_id, data=all_data)


@router.delete("/users/{user_id}", response_model=ErasureReceiptResponse)
def erase_user_data(user_id: str) -> ErasureReceiptResponse:
    """Erase ``user_id``'s data from all registered stores.

    Returns a receipt listing what was deleted and what must be retained.
    """
    stores = build_erasure_stores(settings)
    receipt = erase_user_from_stores(user_id, stores)
    return ErasureReceiptResponse(
        deleted=receipt.deleted,
        retained=[
            {
                "what": r.what,
                "why": r.why,
                "untilWhen": r.until_when,
            }
            for r in receipt.retained
        ],
    )


def erase_user_from_stores(user_id: str, stores: list[ErasureStore]) -> ErasureReceipt:
    """Erase a user's data from the given stores (for testing)."""
    from dpdp_shield.services.erasure import erase_user as _erase_user

    return _erase_user(user_id, stores)
