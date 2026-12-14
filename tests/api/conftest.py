"""Fixtures for the API layer tests.

The API layer does not use Home Assistant, and these tests must also run
where Home Assistant is not installed (for example on Windows). Importing
custom_components.volvo_cars_cn.api runs the integration's __init__.py
first, which will import Home Assistant once the integration is wired up.
Without Home Assistant, register a bare package instead so that only the
api subpackage gets imported.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types

if importlib.util.find_spec("homeassistant") is None:
    _PACKAGE = "custom_components.volvo_cars_cn"
    _PATH = Path(__file__).resolve().parents[2] / "custom_components" / "volvo_cars_cn"
    if _PACKAGE not in sys.modules:
        module = types.ModuleType(_PACKAGE)
        module.__path__ = [str(_PATH)]
        sys.modules[_PACKAGE] = module
