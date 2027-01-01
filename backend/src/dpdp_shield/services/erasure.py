"""Erasure service: runs all registered user stores and returns a receipt.

Fail-closed: if any store fails, report it in the receipt; never report
overall success when a store fails.
"""

from __future__ import annotations

from dpdp_shield.domain.models import ErasureReceipt, RetainedRecord
from dpdp_shield.domain.ports import ErasureStore


def erase_user(end_user_id: str, stores: list[ErasureStore]) -> ErasureReceipt:
    """Run erasure across every registered user store for one end user.

    Returns a combined receipt. Store failures are listed in ``failed``
    without raw exception text or PII.
    """
    all_deleted: list[str] = []
    all_retained: list[RetainedRecord] = []
    failed: list[str] = []

    for store in stores:
        try:
            receipt = store.erase(end_user_id)
            all_deleted.extend(receipt.deleted)
            all_retained.extend(receipt.retained)
            failed.extend(receipt.failed)
        except Exception:  # noqa: BLE001 - fail closed and report failure
            failed.append(f"{store.__class__.__name__}: erasure failed")

    return ErasureReceipt(
        deleted=all_deleted,
        retained=all_retained,
        failed=failed,
    )
