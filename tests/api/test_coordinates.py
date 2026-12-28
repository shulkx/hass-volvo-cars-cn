"""Tests for the GCJ-02 to WGS-84 conversion. All points are public landmarks."""

from __future__ import annotations

from math import cos, hypot, radians

import pytest

from custom_components.volvo_cars_cn.api.coordinates import gcj02_to_wgs84, wgs84_to_gcj02


def meters(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distance of two nearby points."""
    return hypot(
        (a[0] - b[0]) * 111_320, (a[1] - b[1]) * 111_320 * cos(radians(a[0]))
    )


# The conversion example that is widely used to check implementations, in WGS-84
# and GCJ-02 (Tiananmen, Beijing).
TIANANMEN_WGS84 = (39.907333, 116.391083)  # public-check: allow
TIANANMEN_GCJ02 = (39.908736, 116.397324)  # public-check: allow


def test_known_point() -> None:
    assert meters(wgs84_to_gcj02(*TIANANMEN_WGS84), TIANANMEN_GCJ02) < 2
    assert meters(gcj02_to_wgs84(*TIANANMEN_GCJ02), TIANANMEN_WGS84) < 2


@pytest.mark.parametrize(
    "point", [(39.9, 116.4), (31.2, 121.5), (22.5, 114.1), (43.8, 87.6), (29.6, 91.1), (45.8, 126.5)]
)
def test_round_trip(point: tuple[float, float]) -> None:
    """The inverse is exact to a few centimetres, and the shift is real."""
    shifted = wgs84_to_gcj02(*point)
    assert 50 < meters(point, shifted) < 1000
    assert meters(gcj02_to_wgs84(*shifted), point) < 0.05


@pytest.mark.parametrize("point", [(51.5, -0.1), (-33.9, 151.2), (0.0, 0.0)])
def test_outside_china_is_unchanged(point: tuple[float, float]) -> None:
    assert gcj02_to_wgs84(*point) == point
    assert wgs84_to_gcj02(*point) == point
