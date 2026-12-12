"""Mirrors tests/testthat/test-randomise.R, and checks the designs against
R for the same seed."""
from collections import Counter

import pytest

import pyclimmobtools as cm
from conftest import assert_frame_matches


def counts(d):
    return Counter(d.to_numpy().ravel().tolist())


def test_designs_match_r_for_the_same_seed(ref):
    for case in ref["randomise"]:
        args = dict(case["args"])
        seed = args.pop("seed")
        d = cm.randomise(seed=seed, **args)
        assert_frame_matches(d.reset_index(drop=True), case["design"])


def test_every_package_holds_distinct_items_and_no_missing_values():
    d = cm.randomise(npackages=30, itemnames=[f"Var{i}" for i in range(1, 7)], ncomp=3, seed=1)
    assert d.shape == (30, 3)
    assert not d.isna().any().any()
    assert all(len(set(r)) == 3 for r in d.to_numpy())


def test_items_appear_equally_often_when_proportions_are_equal():
    d = cm.randomise(npackages=10, itemnames=[f"Var{i}" for i in range(1, 5)], ncomp=3, seed=2)
    assert set(counts(d).values()) <= {7, 8}


def test_each_item_is_spread_over_the_positions():
    items = [f"Var{i}" for i in range(1, 7)]
    d = cm.randomise(npackages=60, itemnames=items, ncomp=3, seed=3)
    for it in items:
        per_pos = [(d[c] == it).sum() for c in d.columns]
        assert max(per_pos) - min(per_pos) <= 2


def test_the_comparison_network_connects_all_items():
    items = [f"Var{i}" for i in range(1, 11)]
    d = cm.randomise(npackages=40, itemnames=items, ncomp=3, seed=4)
    parent = {i: i for i in items}

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x

    for row in d.to_numpy():
        r = [find(v) for v in row]
        for v in r:
            parent[v] = r[0]
    assert len({find(i) for i in items}) == 1


def test_more_than_three_items_per_package_works():
    d = cm.randomise(npackages=20, itemnames=[f"Var{i}" for i in range(1, 11)], ncomp=5, seed=5)
    assert d.shape[1] == 5
    assert not d.isna().any().any()


def test_availability_is_respected_and_checked():
    avail = dict(zip("abcde", [5, 8, 50, 50, 50]))
    d = cm.randomise(npackages=20, itemnames=list("abcde"), ncomp=3,
                     availability=list(avail.values()), seed=6)
    assert all(counts(d)[k] <= v for k, v in avail.items())
    with pytest.raises(ValueError):
        cm.randomise(npackages=20, itemnames=list("abc"), ncomp=3, availability=[5, 5, 5])


def test_the_same_seed_gives_the_same_design():
    a = cm.randomise(npackages=15, itemnames=[f"Var{i}" for i in range(1, 6)], seed=7)
    b = cm.randomise(npackages=15, itemnames=[f"Var{i}" for i in range(1, 6)], seed=7)
    assert a.equals(b)


def test_prefixes_of_the_design_stay_balanced():
    items = [f"V{i}" for i in range(1, 13)]
    d = cm.randomise(npackages=60, itemnames=items, seed=8)
    first = counts(d.iloc[:20])
    vals = [first.get(i, 0) for i in items]
    assert max(vals) - min(vals) <= 2


def test_proportions_set_unequal_replication():
    d = cm.randomise(npackages=30, itemnames=list("abcde"), props=[2, 1, 1, 1, 1], seed=9)
    c = counts(d)
    assert c["a"] == 30
    assert all(c[k] == 15 for k in "bcde")


def test_blocks_of_two_items_work_and_old_arguments_warn():
    d = cm.randomise(npackages=12, itemnames=[f"V{i}" for i in range(1, 5)], ncomp=2, seed=10)
    assert d.shape[1] == 2
    with pytest.warns(UserWarning, match="ignored"):
        cm.randomise(npackages=6, itemnames=[f"V{i}" for i in range(1, 5)], comp=10)


def test_randomize_and_randomise_are_the_same():
    a = cm.randomize(npackages=9, itemnames=list("abcd"), seed=3)
    b = cm.randomise(npackages=9, itemnames=list("abcd"), seed=3)
    assert a.equals(b)
