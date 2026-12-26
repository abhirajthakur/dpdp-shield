"""Dependency injection for the API.

Retrieves adapters from the registry.
"""

from dpdp_shield.core.config import Settings, settings
from dpdp_shield.registry import build_audit_log, build_detectors, build_llm, build_vault


def get_detectors(settings: Settings = settings):
    return build_detectors(settings)


def get_vault(settings: Settings = settings):
    return build_vault(settings)


def get_llm(settings: Settings = settings):
    return build_llm(settings)


def get_audit_log(settings: Settings = settings):
    return build_audit_log(settings)
