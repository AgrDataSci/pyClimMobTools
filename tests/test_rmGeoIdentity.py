"""Mirrors tests/testthat/test-rmGeoIdentity.R, and checks the points
against R for the same seed."""
import numpy as np

import pyclimmobtools as cm
from pyclimmobtools.geo import _buffer

XY = np.array([[11.097799, 60.801090],
               [np.nan, np.nan],
               [11.161298, 60.804199],
               [11.254428, 60.822457]])


def test_points_move_but_stay_within_the_buffer_distance():
    r = cm.rmGeoIdentity(XY, dist=0.015)
    ok = ~np.isnan(XY[:, 0])
    d = np.sqrt((r["long"][ok] - XY[ok, 0]) ** 2 + (r["lat"][ok] - XY[ok, 1]) ** 2)
    assert (d <= 0.015 + 1e-9).all()
    assert (d > 0).all()
    assert r[~ok].isna().all().all()


def test_a_seed_does_not_change_numpy_random_state():
    state = np.random.get_state()[1].copy()
    cm.rmGeoIdentity(XY, seed=99)
    assert np.array_equal(state, np.random.get_state()[1])


def test_points_match_r_for_the_same_seed(ref):
    g = ref["rmGeoIdentity"]
    xy = np.array([[np.nan if v is None else v for v in row] for row in g["xy"]])
    for run in g["runs"]:
        a = run["args"]
        r = cm.rmGeoIdentity(xy, dist=a["dist"], nQuadSegs=a["nQuadSegs"], seed=a["seed"])
        exp_lon = np.array([np.nan if v is None else v for v in run["long"]])
        exp_lat = np.array([np.nan if v is None else v for v in run["lat"]])
        np.testing.assert_allclose(r["long"], exp_lon, rtol=0, atol=1e-12)
        np.testing.assert_allclose(r["lat"], exp_lat, rtol=0, atol=1e-12)


def test_the_buffer_has_the_vertices_of_geos(ref):
    for b in ref["rmGeoIdentity"]["buffer"]:
        ring = _buffer(11.097799, 60.801090, 0.015, b["nQuadSegs"])
        np.testing.assert_allclose([p[0] for p in ring], b["x"], rtol=0, atol=1e-12)
        np.testing.assert_allclose([p[1] for p in ring], b["y"], rtol=0, atol=1e-12)
