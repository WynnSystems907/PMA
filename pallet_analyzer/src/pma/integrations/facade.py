from __future__ import annotations

from typing import Any, Dict, List, Optional

from pma.manifest.models import ManifestLine
from pma.manifest.parser import parse_manifest_csv_bytes
from pma.pricing.max_bid import compute_report
from pma.schemas.artifact import build_report_artifact_v1
from pma.schemas.assumptions import AssumptionsV1


class PMAIntegrationFacade:
    """
    Stable integration surface for Scout.

    Compute a PMA report artifact given:
    - manifest lines (with canonical_key already set to resolution key), OR
    - raw CSV bytes (PMA parses), plus
    - resolved_map (canonical_key -> chosen_variant_key/pricing_mode/custom_price), plus
    - variants_by_key (variant_key -> VariantCandidate)
    """

    def compute_report_artifact_from_lines(
        self,
        *,
        lines: List[ManifestLine],
        resolved_map: Dict[str, Dict[str, Any]],
        variants_by_key: Dict[str, Any],
        assumptions: AssumptionsV1,
        manifest_filename: Optional[str] = None,
    ) -> Dict[str, Any]:
        profit_cfg = assumptions.to_profit_config()
        bid_policy = assumptions.to_bid_policy()

        report = compute_report(
            lines,
            resolved=resolved_map,
            variants_by_key=variants_by_key,
            config=profit_cfg,
            policy=bid_policy,
        )

        used: Dict[str, Any] = {}
        for r in resolved_map.values():
            vk = r.get("chosen_variant_key")
            if vk and vk in variants_by_key and vk not in used:
                v = variants_by_key[vk]
                used[vk] = {
                    "variant_key": v.variant_key,
                    "label": v.label,
                    "confidence": v.confidence,
                    "stats": {
                        "median": v.stats.median,
                        "p25": v.stats.p25,
                        "p75": v.stats.p75,
                        "n": v.stats.n,
                    },
                }

        return build_report_artifact_v1(
            manifest_filename=manifest_filename,
            line_count=len(lines),
            assumptions=assumptions,
            report=report,
            resolved_map=resolved_map,
            variants_used=used,
        )

    def compute_report_artifact_from_manifest_csv_bytes(
        self,
        *,
        csv_bytes: bytes,
        filename: str,
        resolved_map: Dict[str, Dict[str, Any]],
        variants_by_key: Dict[str, Any],
        assumptions: AssumptionsV1,
    ) -> Dict[str, Any]:
        manifest = parse_manifest_csv_bytes(csv_bytes, filename=filename)
        lines = list(manifest.lines)
        return self.compute_report_artifact_from_lines(
            lines=lines,
            resolved_map=resolved_map,
            variants_by_key=variants_by_key,
            assumptions=assumptions,
            manifest_filename=filename,
        )