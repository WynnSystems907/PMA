# PMA <-> Scout Integration Contract (MVP)

This document defines the stable integration hooks for Scout to invoke PMA now and after PMA moves into a larger suite.

## Artifact JSON (`pma_report_artifact_v1`)

Example shape:

```json
{
  "version": "pma_report_artifact_v1",
  "manifest_filename": "manifest.csv",
  "line_count": 42,
  "assumptions": { "version": "assumptions_v1", "fees_pct": 0.13 },
  "decision": "buy",
  "recommended_max_bid": 1234.56,
  "totals": {
    "total_expected_profit": 400.0,
    "total_expected_net_sale": 2500.0,
    "total_expected_cost": 2100.0,
    "avg_roi": 0.19,
    "pass_rate": 0.71,
    "known_cost_lines": 30,
    "unknown_cost_lines": 2,
    "reasons": []
  },
  "line_outcomes": [
    {
      "canonical_key": "v1:apple ipad gen9",
      "title": "Apple iPad 9th Gen",
      "qty": 1,
      "pricing_mode": "median",
      "variant_key": "wifi_64gb_locked_or_unknown_used_single",
      "confidence": 0.83,
      "expected_sale_price": 240.0,
      "profit_line": 55.0,
      "roi": 0.29,
      "warnings": [],
      "error": null
    }
  ],
  "resolved_map": {},
  "variants_used": {}
}
```

## Assumptions schema (`assumptions_v1`)

Use `pma.schemas.assumptions.AssumptionsV1` for round-trip conversions:
- `AssumptionsV1.from_configs(profit, policy)`
- `AssumptionsV1.to_profit_config()`
- `AssumptionsV1.to_bid_policy()`
- `AssumptionsV1.to_dict()`
- `AssumptionsV1.from_dict(d)`

## In-process integration (library)

```python
from pma.integrations.facade import PMAIntegrationFacade
from pma.schemas.assumptions import AssumptionsV1

facade = PMAIntegrationFacade()
artifact = facade.compute_report_artifact_from_lines(
    lines=lines,
    resolved_map=resolved_map,
    variants_by_key=variants_by_key,
    assumptions=AssumptionsV1(),
    manifest_filename="manifest.csv",
)
```

## HTTP integration

Endpoint: `POST /integrations/scout/compute_report`

Headers:
- `Authorization: Bearer <pma_token>`

Minimal curl example:

```bash
curl -X POST http://localhost:8000/integrations/scout/compute_report \
  -H "Authorization: Bearer $PMA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "manifest_filename":"manifest.csv",
    "assumptions":{"version":"assumptions_v1"},
    "lines":[{"row_index":1,"raw_title":"Item A","normalized_title":"item a","canonical_key":"ck:a","qty":1,"unit_cost":50.0,"line_total":null,"is_bundle":false,"is_non_product":false,"flags":[]}],
    "resolved_map":{"ck:a":{"chosen_variant_key":"vk1","pricing_mode":"median","custom_price":null}},
    "variants_used":{"vk1":{"variant_key":"vk1","label":"Variant 1","confidence":0.8,"stats":{"median":120.0,"p25":100.0,"p75":140.0,"n":10}}}
  }'
```

## Migration notes

- Keep artifact `version` stable and bump on breaking changes.
- Keep assumptions `version` independent to allow pricing-policy upgrades.
- Future boundary: move comps fetching into a service while preserving this artifact contract.
- Future auth: replace PMA-local token with Scout-issued JWT/OIDC without changing report contract.