"""Fixtures for the oki tests."""

import pytest

# Vor den Tests laden, sonst findet Home Assistant das leere Paket des Test-Plugins.
import custom_components.oki  # noqa: F401


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from this repository."""
