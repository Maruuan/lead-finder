"""Data-class guard for AI calls (docs/MENES_LAB_PLAN.md §2, rule 2).

Class P (personal: named people, direct contact details, visit notes, permissions) may only go to a
LOCAL provider (Ollama). Class B (public business content) may use a cloud provider only while the
founder-controlled flag `cloud_ai_for_public_data` is on. Every provider call must pass through here.
"""

from __future__ import annotations

from collections.abc import Iterable

LOCAL_PROVIDERS = frozenset({"ollama"})
DATA_CLASSES = frozenset({"P", "B"})


class DataClassViolation(Exception):
    pass


def assert_allowed(provider: str, data_classes: Iterable[str], *, cloud_ai_for_public_data: bool) -> None:
    classes = set(data_classes)
    if not classes:
        raise DataClassViolation("AI call without a declared data class is refused")
    unknown = classes - DATA_CLASSES
    if unknown:
        raise DataClassViolation(f"unknown data class(es): {sorted(unknown)}")
    if provider in LOCAL_PROVIDERS:
        return
    if "P" in classes:
        raise DataClassViolation(f"personal data (class P) may not be sent to non-local provider '{provider}'")
    if not cloud_ai_for_public_data:
        raise DataClassViolation(
            f"cloud AI provider '{provider}' is disabled (system flag cloud_ai_for_public_data=false)"
        )
