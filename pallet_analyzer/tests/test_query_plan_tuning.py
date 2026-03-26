from pma.manifest.models import ManifestLine
from pma.matching.query_expand import expand_queries_for_line


def _line(title: str, canonical: str) -> ManifestLine:
    return ManifestLine(
        row_index=1,
        raw_title=title,
        normalized_title=title.lower(),
        canonical_key=canonical,
        qty=1,
        unit_cost=None,
        line_total=None,
        is_bundle=False,
        is_non_product=False,
        flags=(),
    )


def test_query_plan_caps_by_family_and_order_stable():
    ipad = _line("Apple iPad 9th Gen", "apple ipad 9th gen")
    plan1 = expand_queries_for_line(ipad, max_queries=99)
    plan2 = expand_queries_for_line(ipad, max_queries=99)
    assert len(plan1.queries) <= 10
    assert list(plan1.queries) == list(plan2.queries)
    assert plan1.cap_reason == "top_family_cap"

    unknown = _line("Random assorted gadget", "random assorted gadget")
    plan_u = expand_queries_for_line(unknown, max_queries=99)
    assert len(plan_u.queries) <= 6


def test_ipad_plan_still_includes_required_variants():
    ipad = _line("Apple iPad 9th Gen", "apple ipad 9th gen")
    plan = expand_queries_for_line(ipad, max_queries=20)
    qs = list(plan.queries)
    joined = " | ".join(qs)
    assert any("wifi" in q for q in qs), joined
    assert any("cellular" in q for q in qs), joined
    assert any("64gb" in q for q in qs), joined
    assert any("256gb" in q for q in qs), joined

