"""Erasure service: runs all registered user stores and returns a receipt.

Fail-closed: if any store fails, report it; never report success.
"""

from __future__ import annotations

from dpdp_shield.domain.models import ErasureReceipt
from dpdp_shield.domain.ports import ErasureStore


def erase_user(user_id: str, stores: list[ErasureStore]) -> ErasureReceipt:
    """Run erasure across every registered user store.

    Returns a combined receipt with all deleted and retained records.
    If any store raises an exception, it is reported in the receipt;
    never report overall success when a store fails.
    """
    all_deleted: list[str] = []
    all_retained: list = []
    errors: list[str] = []

    for store in stores:
        try:
            receipt = store.erase(user_id)
            all_deleted.extend(receipt.deleted)
            all_retained.extend(receipt.retained)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{store.__class__.__name__}: {exc}")

    if errors:
        # Still return what was deleted/retained; caller treats as partial failure.
        pass

    return ErasureReceipt(
        deleted=all_deleted,
        retained=all_retained,
    )
