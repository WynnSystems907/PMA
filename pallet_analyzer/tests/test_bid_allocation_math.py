from pma.pricing.allocation import AllocationInput, allocate_all_in_cost


def test_resale_weighted_allocation_sums_to_all_in_cost():
    lines = [
        AllocationInput(line_id="a", qty=1, unit_cost=None, expected_sale_price=100.0, is_product=True),
        AllocationInput(line_id="b", qty=1, unit_cost=None, expected_sale_price=300.0, is_product=True),
    ]
    out = allocate_all_in_cost(lines=lines, all_in_cost=200.0, method="resale_weighted")
    assert out.allocated_lines == 2
    total = out.per_line_unit_cost["a"] * 1 + out.per_line_unit_cost["b"] * 1
    assert abs(total - 200.0) <= 0.01
    assert out.per_line_unit_cost["b"] > out.per_line_unit_cost["a"]


def test_equal_per_unit_allocation_sums_to_all_in_cost():
    lines = [
        AllocationInput(line_id="a", qty=2, unit_cost=None, expected_sale_price=100.0, is_product=True),
        AllocationInput(line_id="b", qty=2, unit_cost=None, expected_sale_price=300.0, is_product=True),
    ]
    out = allocate_all_in_cost(lines=lines, all_in_cost=200.0, method="equal_per_unit")
    assert out.allocated_lines == 2
    total = out.per_line_unit_cost["a"] * 2 + out.per_line_unit_cost["b"] * 2
    assert abs(total - 200.0) <= 0.01
    assert abs(out.per_line_unit_cost["a"] - out.per_line_unit_cost["b"]) <= 0.01


def test_existing_manifest_unit_cost_not_overridden():
    lines = [
        AllocationInput(line_id="a", qty=1, unit_cost=40.0, expected_sale_price=100.0, is_product=True),
        AllocationInput(line_id="b", qty=1, unit_cost=None, expected_sale_price=300.0, is_product=True),
    ]
    out = allocate_all_in_cost(lines=lines, all_in_cost=200.0, method="resale_weighted")
    assert out.allocated_lines == 1
    assert "a" not in out.per_line_unit_cost
    assert abs(out.per_line_unit_cost["b"] - 160.0) <= 0.01
