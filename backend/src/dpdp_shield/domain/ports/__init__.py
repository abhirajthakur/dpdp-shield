"""Domain ports (interfaces).

The domain layer imports no other project module and no FastAPI, Groq or
database library. Ports are split per capability and re-exported here for
convenience.
"""

from __future__ import annotations

from dpdp_shield.domain.ports.audit import AuditLog
from dpdp_shield.domain.ports.auth import ApiKeyStore
from dpdp_shield.domain.ports.detector import Detector
from dpdp_shield.domain.ports.erasure import ErasureStore
from dpdp_shield.domain.ports.llm import LLM
from dpdp_shield.domain.ports.user import UserStore

__all__ = ["LLM", "ApiKeyStore", "AuditLog", "Detector", "ErasureStore", "UserStore"]
