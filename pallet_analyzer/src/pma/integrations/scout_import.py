from __future__ import annotations

import importlib
from typing import Iterable, List


REQUIRED_SCOUT_MODULES: List[str] = [
    "app.scout_engine.collectors.ebay_comps",
    "app.domains.comps.ebay_provider",
    "app.domains.listings.models",
]


def require_scout_importable(modules: Iterable[str] | None = None) -> None:
    """
    Fail fast if Scout modules are not importable.

    MVP integration strategy assumes:
    - PMA is installed/editable as its own package
    - Scout repo root (containing `app/`) is on PYTHONPATH
    """
    mods = list(modules) if modules is not None else list(REQUIRED_SCOUT_MODULES)

    errors: List[str] = []
    for m in mods:
        try:
            importlib.import_module(m)
        except Exception as e:
            errors.append(f"- {m}: {type(e).__name__}: {e}")

    if errors:
        msg = (
            "Scout modules are not importable. PMA MVP requires importing Scout in-process.\n"
            "Fix by setting PYTHONPATH to Scout repo root (the folder containing `app/`).\n"
            "Import errors:\n" + "\n".join(errors)
        )
        raise RuntimeError(msg)
