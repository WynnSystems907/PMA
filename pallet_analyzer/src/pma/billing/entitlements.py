from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Entitlements:
    plan: str
    max_lines: int
    can_save_resolutions: bool
    can_export_csv: bool
    can_share: bool
    watermark: bool


FREE = Entitlements(
    plan="FREE",
    max_lines=25,
    can_save_resolutions=False,
    can_export_csv=False,
    can_share=False,
    watermark=True,
)

PRO = Entitlements(
    plan="PRO",
    max_lines=1_000_000,
    can_save_resolutions=True,
    can_export_csv=True,
    can_share=True,
    watermark=False,
)


def get_entitlements(plan: str) -> Entitlements:
    p = (plan or "FREE").strip().upper()
    return PRO if p == "PRO" else FREE


def is_pro(plan: str) -> bool:
    return get_entitlements(plan).plan == "PRO"
