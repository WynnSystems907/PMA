import pytest

from pma.domain.models import CompExample, CompStats, SoldComp, VariantCandidate


def test_domain_models_happy_path() -> None:
    sc = SoldComp(price=199.99, title="Test Item", sold_date="2026-02-01")
    ex = CompExample(title="Example Item", price=210.0, sold_date=None)
    stats = CompStats(median=200.0, p25=180.0, p75=240.0, n=10, examples=(ex,))
    vc = VariantCandidate(
        variant_key="wifi_128",
        label="Wi-Fi 128GB",
        confidence=0.7,
        stats=stats,
        reason="Title contains 'Wi-Fi' and '128GB'",
    )
    assert sc.price > 0
    assert stats.n == 10
    assert 0.0 <= vc.confidence <= 1.0


@pytest.mark.parametrize("confidence", [-0.1, 1.1])
def test_variant_candidate_confidence_bounds(confidence: float) -> None:
    stats = CompStats(median=None, p25=None, p75=None, n=0, examples=())
    with pytest.raises(ValueError):
        VariantCandidate(
            variant_key="x",
            label="x",
            confidence=confidence,
            stats=stats,
            reason="x",
        )
