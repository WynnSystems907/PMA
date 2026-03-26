from pma.domain.models import CompStats, VariantCandidate
from pma.runs.autopick import memory_safe_to_apply


def _card(vk: str, conf: float) -> VariantCandidate:
    return VariantCandidate(
        variant_key=vk,
        label=vk,
        confidence=conf,
        stats=CompStats(median=100.0, p25=90.0, p75=110.0, n=10, examples=()),
        reason="r",
    )


def test_memory_safe_when_matching_variant_and_high_confidence():
    safe, reason = memory_safe_to_apply(
        saved_variant_key="wifi_64gb_used_single",
        variant_cards=[_card("wifi_64gb_used_single", 0.90)],
        confidence_threshold=0.85,
        variant_fetch_error=False,
    )
    assert safe is True
    assert "safe_confidence" in reason


def test_memory_not_safe_when_confidence_below_threshold():
    safe, reason = memory_safe_to_apply(
        saved_variant_key="wifi_64gb_used_single",
        variant_cards=[_card("wifi_64gb_used_single", 0.80)],
        confidence_threshold=0.85,
        variant_fetch_error=False,
    )
    assert safe is False
    assert "confidence" in reason


def test_memory_not_safe_when_variant_missing():
    safe, reason = memory_safe_to_apply(
        saved_variant_key="wifi_64gb_used_single",
        variant_cards=[_card("cellular_64gb_used_single", 0.95)],
        confidence_threshold=0.85,
        variant_fetch_error=False,
    )
    assert safe is False
    assert reason == "variant_not_found"


def test_memory_not_safe_when_variant_fetch_errors():
    safe, reason = memory_safe_to_apply(
        saved_variant_key="wifi_64gb_used_single",
        variant_cards=[_card("wifi_64gb_used_single", 0.95)],
        confidence_threshold=0.85,
        variant_fetch_error=True,
    )
    assert safe is False
    assert reason == "variant_fetch_error"
