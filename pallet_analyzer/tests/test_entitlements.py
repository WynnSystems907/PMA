from pma.billing.entitlements import get_entitlements


def test_free_vs_pro_entitlements():
    free = get_entitlements("FREE")
    pro = get_entitlements("PRO")

    assert free.max_lines == 25
    assert free.can_share is False
    assert free.can_export_csv is False
    assert free.can_save_resolutions is False
    assert free.watermark is True

    assert pro.max_lines > 1000
    assert pro.can_share is True
    assert pro.can_export_csv is True
    assert pro.can_save_resolutions is True
    assert pro.watermark is False