from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PlanEntitlements:
    plan: str
    max_lines: int
    can_save_resolutions: bool
    can_export_csv: bool
    can_export_pdf: bool
    can_share_full: bool
    can_share_preview: bool
    watermark: bool
    max_history: int
    share_ttl_days: int

    @property
    def can_share(self) -> bool:
        return bool(self.can_share_full)


FREE = PlanEntitlements(
    plan="FREE",
    max_lines=25,
    can_save_resolutions=False,
    can_export_csv=False,
    can_export_pdf=False,
    can_share_full=False,
    can_share_preview=True,
    watermark=True,
    max_history=5,
    share_ttl_days=0,
)

PRO = PlanEntitlements(
    plan="PRO",
    max_lines=1_000_000,
    can_save_resolutions=True,
    can_export_csv=True,
    can_export_pdf=True,
    can_share_full=True,
    can_share_preview=True,
    watermark=False,
    max_history=200,
    share_ttl_days=30,
)


def get_entitlements(plan: str) -> PlanEntitlements:
    p = (plan or "FREE").strip().upper()
    return PRO if p == "PRO" else FREE
