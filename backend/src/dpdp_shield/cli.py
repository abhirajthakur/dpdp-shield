"""Management CLI for DPDP Shield API keys.

Usage:
    python -m dpdp_shield.cli create-key --user-id <user-uuid> support-app
    python -m dpdp_shield.cli revoke-key <api-key-id>
"""

from __future__ import annotations

import argparse
import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

from dpdp_shield.adapters.stores.models.api_key import ApiKey
from dpdp_shield.adapters.stores.models.users import User
from dpdp_shield.core.config import get_settings
from dpdp_shield.core.database import SessionLocal
from dpdp_shield.registry import build_api_key_store
from dpdp_shield.services.auth import create_api_key


def _parse_uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid UUID: {value}") from exc


def _create_key(user_id: uuid.UUID, name: str) -> str:
    session = SessionLocal()
    try:
        # Ensure the user exists; create if not.
        user = session.get(User, user_id)
        if user is None:
            user = User(id=user_id, email=f"{user_id}@example.com")
            session.add(user)
            session.commit()

        key_store = build_api_key_store(get_settings(), session)
        api_key_id, raw_key = create_api_key(key_store, user_id, name)
        session.commit()
        return f"apiKeyId={api_key_id}\napiKey={raw_key}"
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _revoke_key(api_key_id: uuid.UUID) -> str:
    session = SessionLocal()
    try:
        row = session.get(ApiKey, api_key_id)
        if row is None:
            return f"apiKeyId={api_key_id} not found"
        row.revoked_at = datetime.now(timezone.utc)
        session.commit()
        return f"apiKeyId={api_key_id} revoked"
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m dpdp_shield.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create = subparsers.add_parser("create-key", help="Create an API key and print it once")
    create.add_argument(
        "--user-id", type=_parse_uuid, required=True, help="UUID of the user who owns this key"
    )
    create.add_argument("name", help="Label for the API key (non-unique)")

    revoke = subparsers.add_parser("revoke-key", help="Revoke an API key by ID")
    revoke.add_argument("api_key_id", type=_parse_uuid, help="UUID of the API key to revoke")

    args = parser.parse_args(argv)
    if args.command == "create-key":
        print(_create_key(args.user_id, args.name))
    elif args.command == "revoke-key":
        print(_revoke_key(args.api_key_id))


if __name__ == "__main__":
    main()
