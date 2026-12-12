"""Port of ``rmGeoIdentity()``."""
from __future__ import annotations

import math
import secrets

import numpy as np
import pandas as pd

from ._rrng import RRNG

__all__ = ["rmGeoIdentity"]


def _buffer(x, y, dist, quadsegs):
    """Vertices of the buffer that GEOS draws around a point: a regular
    polygon of ``4 * quadsegs`` sides, starting east and going clockwise,
    as ``sf::st_buffer()`` returns it."""
    quantum = math.pi / 2.0 / quadsegs
    total = 2.0 * math.pi
    nsegs = int(total / quantum + 0.5)
    inc = total / nsegs
    pts = [(x + dist, y)]
    for i in range(nsegs):
        a = 0.0 - i * inc
        pts.append((x + dist * math.cos(a), y + dist * math.sin(a)))
    pts.append(pts[0])
    # GEOS starts with the point east of the centre twice; drop repeats
    out = [pts[0]]
    for p in pts[1:]:
        if p != out[-1]:
            out.append(p)
    return out


def _area(ring):
    s = 0.0
    for (x1, y1), (x2, y2) in zip(ring[:-1], ring[1:]):
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def _on_segment(px, py, x1, y1, x2, y2):
    cross = (x2 - x1) * (py - y1) - (y2 - y1) * (px - x1)
    if cross != 0:
        return False
    return min(x1, x2) <= px <= max(x1, x2) and min(y1, y2) <= py <= max(y1, y2)


def _intersects(px, py, ring):
    """Point in polygon, boundary included, as ``st_intersects()``."""
    inside = False
    for (x1, y1), (x2, y2) in zip(ring[:-1], ring[1:]):
        if _on_segment(px, py, x1, y1, x2, y2):
            return True
        if (y1 > py) != (y2 > py):
            xc = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < xc:
                inside = not inside
    return inside


def _runif(rng, n, a, b):
    """``runif(n, a, b)`` in R."""
    out = []
    for _ in range(n):
        if a == b:
            out.append(a)
            continue
        u = rng.unif_rand()
        while u <= 0 or u >= 1:  # pragma: no cover
            u = rng.unif_rand()
        out.append(a + (b - a) * u)
    return out


def _sample_one(ring, rng):
    """``sf::st_sample(polygon, size = 1, type = "random")`` with its
    default ``exact = TRUE``: draws over the bounding box, as many as the
    box is larger than the polygon, until one falls inside."""
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    a0 = (xmax - xmin) * (ymax - ymin)
    a1 = _area(ring)
    size = 1
    if math.isfinite(a0) and math.isfinite(a1) and a0 > 0 and a1 > 0:
        r = a0 / a1
        size = round(r)
        if size == 0:  # pragma: no cover, the box is never smaller
            size = 1 if rng.unif_rand() < r else 0
    size = max(1, size)
    while True:
        lon = _runif(rng, size, xmin, xmax)
        lat = _runif(rng, size, ymin, ymax)
        for px, py in zip(lon, lat):
            if _intersects(px, py, ring):
                return px, py


def rmGeoIdentity(longlat, dist=0.015, nQuadSegs=2, seed=None, **kwargs):
    """Move coordinates to a random point near them, to protect the
    location of participants (``rmGeoIdentity()`` in R).

    Each point gets a buffer of ``dist`` (in the units of the coordinates)
    drawn with ``nQuadSegs`` segments per quadrant, and a random point is
    taken inside it.

    Parameters
    ----------
    longlat : array-like or DataFrame
        Two columns, longitude and latitude. Rows with a missing value
        stay missing.
    dist : float
        Buffer distance.
    nQuadSegs : int
        Segments per quadrant of the buffer.
    seed : int, optional
        Leave it ``None`` for data that will be shared. The displacement
        does not depend on the original coordinates, so anyone who knows
        the seed can reproduce it and recover the exact locations. With a
        seed the draws are those of R after ``set.seed(seed)``, so the
        result equals that of the R function with the same seed.

    Returns
    -------
    DataFrame
        Columns ``long`` and ``lat``.
    """
    xy = np.asarray(longlat, dtype=float)
    if xy.ndim != 2 or xy.shape[1] < 2:
        raise ValueError("longlat must have two columns, longitude and latitude")
    n = xy.shape[0]
    any_na = np.isnan(xy[:, 0]) | np.isnan(xy[:, 1])
    rng = RRNG(seed if seed is not None else secrets.randbits(31))
    out = np.full((n, 2), np.nan)
    for i in range(n):
        if any_na[i]:
            continue
        ring = _buffer(float(xy[i, 0]), float(xy[i, 1]), dist, int(nQuadSegs))
        out[i] = _sample_one(ring, rng)
    return pd.DataFrame({"long": out[:, 0], "lat": out[:, 1]})
