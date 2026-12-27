"""User data routes: GET /users, GET /users/{userId}/data, DELETE /users/{userId}.

Provides one-call erasure of a user's data across all registered stores.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from dpdp_shield.api.deps import get_erasure_store_list
from dpdp_shield.api.schemas import ErasureReceiptResponse, UserDataResponse
from dpdp_shield.domain.models import ErasureReceipt
from dpdp_shield.domain.ports import ErasureStore
from dpdp_shield.services.erasure import erase_user as _erase_user

router = APIRouter(tags=["users"])


@router.get("/users", response_model=list[str])
def list_users(
    stores: Annotated[list[ErasureStore], Depends(get_erasure_store_list)],
) -> list[str]:
    """Return all user IDs that have data in any registered store."""
    users: set[str] = set()
    for store in stores:
        try:
            users.update(store.list_users())
        except Exception:  # noqa: BLE001, S110
            # If one store fails, continue with others
            pass
    return sorted(users)


@router.get("/users/{user_id}/data", response_model=UserDataResponse)
def get_user_data(
    user_id: str,
    stores: Annotated[list[ErasureStore], Depends(get_erasure_store_list)],
) -> UserDataResponse:
    """Return masked data for ``user_id`` (never raw PII)."""
    all_data: list[dict] = []
    for store in stores:
        try:
            data = store.get_user_data(user_id)
            all_data.extend(data)
        except Exception:  # noqa: BLE001, S110
            pass
    return UserDataResponse(userId=user_id, data=all_data)


@router.delete("/users/{user_id}", response_model=ErasureReceiptResponse)
def erase_user_data(
    user_id: str,
    stores: Annotated[list[ErasureStore], Depends(get_erasure_store_list)],
) -> ErasureReceiptResponse:
    """Erase ``user_id``'s data from all registered stores.

    Returns a receipt listing what was deleted and what must be retained.
    """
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
    return _erase_user(user_id, stores)
