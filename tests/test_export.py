"""The export functions against R, on the simulated project and its copy
with edge cases."""
import math
import warnings

import pytest

import pyclimmobtools as cm
from conftest import assert_frame_matches, load_project
from pyclimmobtools.export import _get_trial_coordinates
from pyclimmobtools.get import _project_progress

CASES = [("simulated-maize", "simulated"), ("simulated-maize-edge", "edge")]


def ranks(x):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return cm.exportTricotRanks(x)


def test_block_data_match_r_with_the_same_seed(ref, simulated):
    # rmGeoIdentity() draws from R's generator, so the points match too
    assert_frame_matches(cm.exportBlockData(simulated, seed=123),
                         ref["simulated"]["block_data"])


def test_block_data_hold_no_personal_data_or_rankings(simulated):
    b = cm.exportBlockData(simulated)
    bad = [c for c in b.columns if any(s in c.lower() for s in (
        "participant_name", "telephone", "village", "district", "submitted_by",
        "geotrial", "pointofdelivery", "_pos", "_neg"))]
    assert not bad
    assert {"longitude", "latitude", "block_id"} <= set(b.columns)


def test_block_data_stop_when_packages_were_never_registered(ref, edge):
    # as in R: the points come from the data, the table from the packages
    with pytest.raises(ValueError, match=ref["edge"]["block_data"]["error"]):
        cm.exportBlockData(edge, seed=123)


@pytest.mark.parametrize("name,key", CASES)
def test_measured_traits_match_r(ref, name, key):
    assert_frame_matches(cm.exportMeasuredTraits(load_project(name)), ref[key]["measured_traits"])


@pytest.mark.parametrize("name,key", CASES)
def test_tricot_ranks_match_r(ref, name, key):
    assert_frame_matches(ranks(load_project(name)), ref[key]["tricot_ranks"])


def test_variables_description_matches_r(ref, simulated):
    v = cm.exportVariablesDescription(simulated, tricot_ranks=ranks(simulated),
                                      measured_traits=cm.exportMeasuredTraits(simulated),
                                      block_data=cm.exportBlockData(simulated, seed=123))
    assert_frame_matches(v, ref["simulated"]["variables"])


@pytest.mark.parametrize("name,key", CASES)
def test_trial_metadata_match_r(ref, name, key):
    m = cm.exportTrialMetadata(load_project(name))
    assert m["changelog"]["software"]["package"] == "pyClimMobTools"
    m.pop("changelog")
    m.pop("publication_year")
    assert m == ref[key]["metadata"]


@pytest.mark.parametrize("name,key", CASES)
def test_bounding_box_matches_r(ref, name, key):
    assert _get_trial_coordinates(load_project(name)) == ref[key]["bbox"]


@pytest.mark.parametrize("name,key", CASES)
def test_project_progress_matches_r(ref, name, key):
    p = _project_progress(load_project(name))
    assert_frame_matches(p["submissions"], ref[key]["progress"]["submissions"])
    assert_frame_matches(p["enumerators"], ref[key]["progress"]["enumerators"])


def test_no_trait_passes_a_strict_filter(simulated):
    with pytest.warns(UserWarning, match="No traits passed the nmin filter"):
        out = cm.exportTricotRanks(simulated, nmin=2)
    assert out.empty
    assert list(out.columns) == ["block_id", "plot", "genotype_name", "collection_moment",
                                 "trait", "value", "value_type"]


def test_three_item_columns_are_required(simulated):
    with pytest.raises(ValueError, match="three item columns"):
        cm.exportTricotRanks(simulated, items=["package_item_A", "package_item_B"])


def test_the_zero_point_is_dropped_as_in_r(edge):
    # R sets the longitude of (0, 0) to NA and keeps the latitude
    from pyclimmobtools.cmlist import _handle_geolocation_columns, _trial_frame
    coords = _handle_geolocation_columns(_trial_frame(edge))
    lon = coords["ASSaaaa00000001_geotrial_longitude"].values[1]
    assert lon == 0
    xy = _get_trial_coordinates(edge, return_="coordinates", seed=1)
    assert math.isnan(xy["longitude"].iloc[1]) and math.isnan(xy["latitude"].iloc[1])
