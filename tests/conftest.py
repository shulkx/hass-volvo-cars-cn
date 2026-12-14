"""Shared test setup.

The API layer tests (tests/api) run anywhere. The integration tests
(tests/integration) need Home Assistant and pytest-homeassistant-custom-component;
they are skipped where those are not installed.
"""

from __future__ import annotations

import importlib.util

collect_ignore: list[str] = []
if importlib.util.find_spec("pytest_homeassistant_custom_component") is None:
    collect_ignore.append("integration")
