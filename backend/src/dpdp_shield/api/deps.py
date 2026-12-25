"""Dependency injection for the API.

Retrieves adapters from the registry.
"""

from dpdp_shield.registry import build_audit_log, build_detectors, build_llm, build_vault


def get_detectors(settings=None):
    return build_detectors(settings)


def get_vault(settings=None):
    return build_vault(settings)


def get_llm(settings=None):
    return build_llm(settings)


def get_audit_log(settings=None):
    return build_audit_log(settings)
