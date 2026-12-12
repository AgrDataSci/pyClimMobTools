"""rankTricot() and getTraitList() against R."""
import numpy as np
import pytest

import pyclimmobtools as cm
from conftest import load_project

ITEMS = ["package_item_A", "package_item_B", "package_item_C"]


@pytest.fixture(scope="module")
def wide():
    return cm.as_data_frame(load_project("simulated-maize-edge"))


@pytest.mark.parametrize("name,key", [("simulated-maize", "simulated"),
                                      ("simulated-maize-edge", "edge")])
def test_trait_list_matches_r(ref, name, key):
    tl = cm.getTraitList(cm.as_data_frame(load_project(name)), ["_pos", "_neg"])
    assert len(tl) == len(ref[key]["trait_list"])
    for a, b in zip(tl, ref[key]["trait_list"]):
        assert a["keep"].tolist() == b["keep"]
        assert a["string"] == b["string"]
        assert a["trait"] == b["trait"]
        assert a["trait_label"] == b["trait_label"]


def test_rankings_match_r(ref, wide):
    with pytest.warns(UserWarning, match="Ties, NA's or letters"):
        R = cm.rankTricot(wide, ITEMS, ["vegetative_germination_pos",
                                        "vegetative_germination_neg"])
    assert R.items == ref["rankTricot"]["plain"]["items"]
    assert np.array_equal(R.matrix, np.array(ref["rankTricot"]["plain"]["matrix"]))


def test_validated_rankings_match_r(ref, wide):
    with pytest.warns(UserWarning):
        R = cm.rankTricot(wide, ITEMS, ["vegetative_germination_pos",
                                        "vegetative_germination_neg"],
                          validate_rankings=True)
    assert np.array_equal(R.matrix, np.array(ref["rankTricot"]["validated"]["matrix"]))


def test_grouped_rankings_with_the_local_item_match_r(ref, wide):
    keep = (wide["agronomicperformance_overall_pos"].notna()
            & wide["agronomicperformance_item_A_vs_local"].notna())
    wl = wide[keep]
    add = wl[[f"agronomicperformance_item_{L}_vs_local" for L in "ABC"]]
    with pytest.warns(UserWarning):
        G = cm.rankTricot(wl, ITEMS, ["agronomicperformance_overall_pos",
                                      "agronomicperformance_overall_neg"],
                          group=True, additional_rank=add)
    r = ref["rankTricot"]["grouped"]
    assert G.rankings.items == r["items"]
    assert np.array_equal(G.rankings.matrix, np.array(r["matrix"]))
    assert G.index.tolist() == r["index"]


def test_items_can_be_given_by_position(wide):
    cols = list(wide.columns)
    with pytest.warns(UserWarning):
        a = cm.rankTricot(wide, [cols.index(c) + 1 for c in ITEMS],
                          [cols.index("vegetative_germination_pos") + 1,
                           cols.index("vegetative_germination_neg") + 1],
                          validate_rankings=True)
    with pytest.warns(UserWarning):
        b = cm.rankTricot(wide, ITEMS, ["vegetative_germination_pos",
                                        "vegetative_germination_neg"], validate_rankings=True)
    assert np.array_equal(a.matrix, b.matrix)
