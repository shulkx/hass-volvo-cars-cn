"""Convert the coordinates of the vehicle services to WGS-84.

Maps in mainland China use GCJ-02, which shifts WGS-84 by up to several
hundred metres, and so do the vehicle services. Home Assistant expects WGS-84.
"""

from __future__ import annotations

from math import cos, pi, radians, sin, sqrt
from typing import Final

# Krasovsky 1940 ellipsoid, which GCJ-02 is defined on.
_SEMI_MAJOR_AXIS: Final = 6378245.0
_ECCENTRICITY_SQUARED: Final = 0.00669342162296594323

# Below this the inverse has converged; about 1 cm.
_TOLERANCE_DEGREES: Final = 1e-7
_MAX_ITERATIONS: Final = 10


def _uses_gcj02(latitude: float, longitude: float) -> bool:
    """Whether the point lies in the box around China where GCJ-02 applies."""
    return 0.8293 <= latitude <= 55.8271 and 72.004 <= longitude <= 137.8347


def _offset(latitude: float, longitude: float) -> tuple[float, float]:
    """GCJ-02 minus WGS-84 at a WGS-84 point, in degrees."""
    x = longitude - 105.0
    y = latitude - 35.0
    ripple = 20.0 * sin(6.0 * x * pi) + 20.0 * sin(2.0 * x * pi)
    north = (
        -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * sqrt(abs(x))
        + ripple * 2.0 / 3.0
        + (20.0 * sin(y * pi) + 40.0 * sin(y / 3.0 * pi)) * 2.0 / 3.0
        + (160.0 * sin(y / 12.0 * pi) + 320.0 * sin(y / 30.0 * pi)) * 2.0 / 3.0
    )
    east = (
        300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * sqrt(abs(x))
        + ripple * 2.0 / 3.0
        + (20.0 * sin(x * pi) + 40.0 * sin(x / 3.0 * pi)) * 2.0 / 3.0
        + (150.0 * sin(x / 12.0 * pi) + 300.0 * sin(x / 30.0 * pi)) * 2.0 / 3.0
    )
    phi = radians(latitude)
    w = 1.0 - _ECCENTRICITY_SQUARED * sin(phi) ** 2
    meridional = _SEMI_MAJOR_AXIS * (1.0 - _ECCENTRICITY_SQUARED) / (w * sqrt(w))
    transverse = _SEMI_MAJOR_AXIS / sqrt(w) * cos(phi)
    return north * 180.0 / (meridional * pi), east * 180.0 / (transverse * pi)


def wgs84_to_gcj02(latitude: float, longitude: float) -> tuple[float, float]:
    """Convert (latitude, longitude) from WGS-84 to GCJ-02."""
    if not _uses_gcj02(latitude, longitude):
        return latitude, longitude
    north, east = _offset(latitude, longitude)
    return latitude + north, longitude + east


def gcj02_to_wgs84(latitude: float, longitude: float) -> tuple[float, float]:
    """Convert (latitude, longitude) from GCJ-02 to WGS-84.

    GCJ-02 has no closed inverse. The offset changes slowly, so repeating
    "subtract the offset at the current guess" converges in a few steps.
    """
    if not _uses_gcj02(latitude, longitude):
        return latitude, longitude
    guess = latitude, longitude
    for _ in range(_MAX_ITERATIONS):
        north, east = _offset(*guess)
        better = latitude - north, longitude - east
        moved = max(abs(better[0] - guess[0]), abs(better[1] - guess[1]))
        guess = better
        if moved < _TOLERANCE_DEGREES:
            break
    return guess
