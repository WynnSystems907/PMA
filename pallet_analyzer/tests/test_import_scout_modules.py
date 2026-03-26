import os

import pytest

from pma.integrations.scout_import import require_scout_importable


def test_import_scout_modules() -> None:
    if os.getenv("ALLOW_NO_SCOUT") == "1":
        pytest.skip("ALLOW_NO_SCOUT=1 set; skipping Scout import check")

    # Must not raise if integration is correctly configured (PYTHONPATH set to Scout repo root).
    require_scout_importable()
