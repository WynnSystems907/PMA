from pma.matching.attributes import extract_attributes
from pma.matching.query_expand import expand_queries


def test_extract_attributes_ipad_gen_storage_connectivity():
    attrs = extract_attributes(
        raw_title="Apple iPad 9th Gen",
        normalized_title="apple ipad 9th gen",
        canonical_key="apple ipad 9th gen",
    )
    assert attrs.family == "ipad"
    assert attrs.generation is not None
    assert attrs.storage_gb is None
    assert attrs.connectivity is None


def test_expand_queries_golden_ipad_9th_gen():
    qs = expand_queries(
        raw_title="Apple iPad 9th gen",
        normalized_title="apple ipad 9th gen",
        canonical_key="apple ipad 9th gen",
        max_queries=12,
    )
    joined = " | ".join(qs)
    assert any("wifi" in q for q in qs), joined
    assert any("cellular" in q for q in qs), joined
    assert any("64gb" in q for q in qs), joined
    assert any("256gb" in q for q in qs), joined
    assert all("gen" in q for q in qs), joined
    assert len(qs) <= 12


def test_expand_queries_specific_line_produces_few():
    qs = expand_queries(
        raw_title="Apple iPad 9th gen 64GB Wi-Fi",
        normalized_title="apple ipad 9th gen 64gb wi fi",
        canonical_key="apple ipad 9th gen 64gb wifi",
        max_queries=12,
    )
    assert len(qs) <= 2


def test_expand_queries_strong_condition_included():
    qs = expand_queries(
        raw_title="iPhone 13 for parts not working",
        normalized_title="iphone 13 for parts not working",
        canonical_key="iphone 13 for parts not working",
        max_queries=12,
    )
    assert any("for parts" in q or "broken" in q for q in qs)