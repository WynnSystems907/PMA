"""Integration boundaries and stable PMA integration façade."""

from pma.integrations.facade import PMAIntegrationFacade
from pma.integrations.scout_import import require_scout_importable

__all__ = ["PMAIntegrationFacade", "require_scout_importable"]